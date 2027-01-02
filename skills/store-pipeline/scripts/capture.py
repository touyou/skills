"""UI テストで、言語ごと・端末ごとに同じ場面を撮り、元の大きさのまま決まった名前で置く。Mac 専用。

撮る場面はアプリの UI テストが決め、画像を XCTAttachment に名前を付けて残す。ここは走らせて取り出すだけ。
"""

from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import struct
import subprocess

import config

WORK = ".screenshot-runs"
PNG = b"\x89PNG\r\n\x1a\n"
# XCTest は添付の名前のうしろに "_<番号>_<UUID>" を付ける
SUFFIX = re.compile(r"_\d+_[0-9A-Fa-f-]{36}$")
# 閉じた Duo の内側の画面はまっ黒で、PNG にすると 100KB ほど。中身が映っていれば数 MB になる
DUO_INNER_BLANK_MAX_BYTES = 1_000_000
# 日付や時計の書き方に使う地域。言語のコードと国のコードが同じ言語は書かない
REGIONS = {
    "en": "US", "ja": "JP", "ko": "KR", "zh-Hans": "CN", "zh-Hant": "TW", "es": "MX", "ar": "SA", "cs": "CZ", "da": "DK",
    "el": "GR", "he": "IL", "hi": "IN", "ms": "MY", "sv": "SE", "uk": "UA", "vi": "VN",
}


def region(locale):
    return REGIONS.get(locale) or locale.split("-")[-1].upper()


def call(*command):
    try:
        return subprocess.run([str(part) for part in command], capture_output=True, text=True)
    except OSError:
        raise config.Stop("%s が無い。Xcode の入った Mac で動かす" % command[0])


def png_size(path):
    with open(path, "rb") as handle:
        head = handle.read(24)
    if not head.startswith(PNG):
        raise config.Stop("%s が PNG ではない。テストの添付を元の画質 (.original か pngRepresentation) で残す" % path)
    return struct.unpack(">II", head[16:24])


def newest_simulator(name, os_version=None):
    """同じ名前のシミュレータは OS の版ごとにあるので、指定が無ければいちばん新しい OS の物を使う。"""
    listed = json.loads(call("xcrun", "simctl", "list", "devices", "available", "-j").stdout or "{}").get("devices", {})
    found = []
    for runtime, devices in listed.items():
        version = ".".join(re.findall(r"\d+", runtime.rsplit(".", 1)[-1]))
        if os_version and version != os_version:
            continue
        found += [(config.version_key(version), device["udid"]) for device in devices if device["name"] == name]
    if not found:
        raise config.Stop("シミュレータ「%s」%sが無い" % (name, " (OS %s) " % os_version if os_version else ""))
    return max(found)[1]


def duo_state(udid, work):
    shot = work / "duo-inner.png"
    shot.unlink(missing_ok=True)
    call("xcrun", "simctl", "io", udid, "screenshot", "--display=primary-1", shot)
    size = shot.stat().st_size if shot.exists() else 0
    return "open" if size > DUO_INNER_BLANK_MAX_BYTES else "closed"


def prepare(udid):
    call("xcrun", "simctl", "boot", udid)
    call("xcrun", "simctl", "bootstatus", udid, "-b")
    call("xcrun", "simctl", "status_bar", udid, "override", "--time", "9:41", "--dataNetwork", "wifi", "--wifiMode", "active",
         "--wifiBars", "3", "--cellularMode", "active", "--cellularBars", "4", "--batteryState", "charged", "--batteryLevel", "100")


def extract(bundle, staging, names):
    """結果から添付を取り出す。names があれば、{添付の名前: ファイル名} にある物だけを残す。"""
    shutil.rmtree(staging, ignore_errors=True)
    done = call("xcrun", "xcresulttool", "export", "attachments", "--path", bundle, "--output-path", staging)
    manifest = staging / "manifest.json"
    if done.returncode != 0 or not manifest.exists():
        raise config.Stop("結果から画像を取り出せない: %s" % (done.stderr.strip()[-300:] or bundle))
    taken = {}
    for test in json.loads(manifest.read_text(encoding="utf-8")):
        for attachment in test.get("attachments", []):
            stem = SUFFIX.sub("", pathlib.Path(attachment.get("suggestedHumanReadableName") or "").stem)
            if names:
                stem = names.get(stem)
            if stem:
                taken[stem] = staging / attachment["exportedFileName"]
    lacking = sorted(set((names or {}).values()) - set(taken))
    if lacking or not taken:
        raise config.Stop("撮れていない場面がある: %s" % ("、".join(lacking) or "1 枚も無い"))
    ready = staging / "ready"
    ready.mkdir()
    for stem, source in taken.items():
        shutil.copyfile(source, ready / (stem + ".png"))
    return sorted(ready.glob("*.png"))


def drop_orientation(path):
    """向きの情報 (eXIf / XMP) を消す。画素を回したあとに残っていると、ストアがもう一度回す。"""
    data = path.read_bytes()
    kept, at = [data[:8]], 8
    while at < len(data):
        length, kind = struct.unpack(">I4s", data[at:at + 8])
        chunk = data[at:at + 12 + length]
        if kind != b"eXIf" and not (kind == b"iTXt" and data[at + 8:at + 25] == b"XML:com.adobe.xmp"):
            kept.append(chunk)
        at += 12 + length
    path.write_bytes(b"".join(kept))


def to_landscape(path, width, height):
    """開いた Duo の内側は縦長で返り、1px 足りないこともある。横に回して、ストアの大きさにそろえる。"""
    if png_size(path)[0] < png_size(path)[1]:
        call("sips", "-r", "90", path)
    if png_size(path) != (width, height):
        call("sips", "-z", height, width, path)
    drop_orientation(path)


def fit_window(path, width, height):
    """Mac のウィンドウは狙った大きさちょうどにならない。中に収まる大きさに縮めてから、余白を足す。"""
    now = png_size(path)
    scale = min(width / now[0], height / now[1])
    call("sips", "-z", round(now[1] * scale), round(now[0] * scale), path)
    call("sips", "--padToHeightWidth", height, width, "--padColor", "1C1C1E", path)


def shoot(root, settings, name, device, udid, locale, work):
    """1 つの端末と言語で撮る。失敗したら理由を Stop で返す。"""
    label = "%s-%s" % (name, locale)
    bundle, log = work / (label + ".xcresult"), work / (label + ".log")
    shutil.rmtree(bundle, ignore_errors=True)
    merged = {**settings, **device}
    if udid and merged.get("freshInstall"):
        call("xcrun", "simctl", "uninstall", udid, merged["freshInstall"])
    variables = {**settings.get("env", {}), **device.get("env", {}), **settings.get("localeEnv", {}).get(locale, {})}
    env = {**os.environ, **{"TEST_RUNNER_" + key: str(value).replace("{locale}", locale) for key, value in variables.items()}}
    tests = merged["test"] if isinstance(merged["test"], list) else [merged["test"]]
    command = [
        "xcodebuild", "test", "-project", merged["project"], "-scheme", merged["scheme"],
        "-destination", "id=%s" % udid if udid else merged["destination"],
        "-resultBundlePath", bundle, "-testLanguage", locale, "-testRegion", region(locale),
        # 並列にすると複製したシミュレータで走り、Duo の開閉の状態が失われる
        "-parallel-testing-enabled", "NO", "-collect-test-diagnostics", "never",
    ] + ["-only-testing:%s" % test for test in tests]
    with open(log, "w", encoding="utf-8") as handle:
        code = subprocess.run([str(c) for c in command], cwd=root, env=env, stdout=handle, stderr=subprocess.STDOUT).returncode
    if code != 0:
        raise config.Stop("テストが失敗した。ログ: %s" % log)

    dest = pathlib.Path(root, settings.get("output", "Screenshots/{device}/{locale}").format(device=name, locale=locale))
    shots = extract(bundle, work / (label + "-attachments"), merged.get("files"))
    sizes = [tuple(map(int, size.split("x"))) for size in str(device.get("size", "")).split(",") if size]
    for shot in shots:
        if device.get("landscape"):
            to_landscape(shot, *sizes[0])
        if device.get("fitWindow"):
            fit_window(shot, *sizes[0])
    wrong = ["%s %dx%d" % ((shot.name,) + png_size(shot)) for shot in shots if sizes and png_size(shot) not in sizes]
    if wrong:
        raise config.Stop("大きさが %s ではない: %s" % (device["size"], "、".join(wrong)))
    # 前の画像は、新しい物が大きさまで正しいと分かってから置き換える
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(shots[0].parent, dest)
    print("  %s: %d 枚 → %s" % (label, len(shots), dest))
    return sorted(dest.glob("*.png"))


def overview(rows, out):
    """言語を縦、場面を横に並べた 1 枚。切れや訳し残しを、となりの言語と見比べるため。"""
    try:
        from PIL import Image
    except ImportError:
        print("  並べた画像は作らない (python3 -m pip install pillow で作れる)")
        return
    height, gap = 700, 24
    strips = []
    for shots in rows:
        images = [Image.open(shot).convert("RGB") for shot in shots]
        images = [im.resize((round(im.width * height / im.height), height)) for im in images]
        strip = Image.new("RGB", (sum(im.width + gap for im in images) + gap, height + gap), "#808080")
        left = gap
        for image in images:
            strip.paste(image, (left, gap))
            left += image.width + gap
        strips.append(strip)
    sheet = Image.new("RGB", (max(s.width for s in strips), sum(s.height for s in strips) + gap), "#808080")
    top = 0
    for strip in strips:
        sheet.paste(strip, (0, top))
        top += strip.height
    sheet.save(out)
    print("  並べた画像: %s" % out)


def run(root, app_name, wanted, locales):
    app = config.pick(config.load(root, required=True), app_name)
    settings = app.get("capture")
    if not settings:
        raise config.Stop("%s の store.json に capture が無い" % app["name"])
    devices = settings["devices"]
    unknown = sorted(set(wanted) - set(devices))
    if unknown:
        raise config.Stop("store.json に無い端末: %s。あるのは %s" % ("、".join(unknown), "、".join(devices)))
    output = settings.get("output", "Screenshots/{device}/{locale}")
    if "{device}" not in output or "{locale}" not in output:
        raise config.Stop("capture.output に {device} と {locale} の両方を入れる。無いと、撮った画像がほかの端末や言語の画像を消す")
    work = pathlib.Path(root, WORK)
    work.mkdir(exist_ok=True)
    failed, later = [], []
    for name in wanted or devices:
        device = devices[name]
        print(name)
        try:
            udid = None
            if "destination" not in device:
                udid = os.environ.get("STORE_UDID_" + re.sub(r"\W", "_", name).upper()) or newest_simulator(device["simulator"], device.get("os"))
                prepare(udid)
            fold = device.get("fold")
            if fold and duo_state(udid, work) != fold:
                # 開閉はコマンドから変えられない。全部撮るときは、いまの状態の分だけ撮って、残りを最後に知らせる
                later.append(name)
                print("  Duo が%sいない。あとで撮る" % ("開いて" if fold == "open" else "閉じて"))
                continue
        except config.Stop as error:
            failed.append("%s: %s" % (name, error))
            continue
        rows = []
        for locale in locales or settings["locales"]:
            try:
                rows.append(shoot(root, settings, name, device, udid, locale, work))
            except config.Stop as error:
                failed.append("%s / %s: %s" % (name, locale, error))
        if rows:
            overview(rows, work / ("overview-%s.png" % name))
    if later:
        print("\n残り: DeviceHub で Duo の開閉を切り替えてから capture %s" % " ".join(later))
    if failed:
        print("\n撮れなかったもの (%d)" % len(failed))
        for line in failed:
            print("  " + line)
    return 1 if failed or (wanted and later) else 0
