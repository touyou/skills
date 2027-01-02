"""リポジトリの掲載文と画像を正本として、App Store Connect の版と比べ、見た差分どおりのときだけ入れる。

書き込みはすべて asc に任せる。審査への提出、ビルドの選択、言語や画像セットの一括削除はここではしない。
"""

from __future__ import annotations

import datetime
import difflib
import hashlib
import json
import os
import shutil
import subprocess
import sys

import check
import config

READ, WRITE = True, False


def asc(arguments, root, read_only):
    env = {**os.environ}
    if read_only:
        env["ASC_READ_ONLY"] = "1"
    command = [os.environ.get("ASC_BIN") or shutil.which("asc") or "/opt/homebrew/bin/asc"] + arguments + ["--output", "json"]
    try:
        done = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True)
    except OSError:
        raise config.Stop("asc が見つからない")
    if done.returncode != 0:
        raise config.Stop("asc %s が失敗した\n%s" % (" ".join(arguments[:2]), (done.stderr or done.stdout).strip()[-1500:]))
    if done.stderr.strip():
        print(done.stderr.strip(), file=sys.stderr)
    try:
        return json.loads(done.stdout)
    except ValueError:
        raise config.Stop("asc %s の答えを読めない: %s" % (" ".join(arguments[:2]), done.stdout[:300]))


def text_arguments(app, target, version, app_info):
    arguments = ["metadata", "apply", "--app", app["appId"], "--version", version, "--platform", target["platform"],
                 "--dir", target["metadata"]]
    return arguments + (["--app-info", app_info] if app_info else [])


def text_changes(plan):
    return [(kind, item) for kind in ("adds", "updates", "deletes") for item in plan.get(kind) or []]


def show_text(plan):
    """変わる行を全部見せる。ここに出ない変更が入ると、見て決めたことにならない。"""
    rows = text_changes(plan)
    print("掲載文: %s" % ("違いなし" if not rows else "%d か所" % len(rows)))
    for kind, item in rows:
        old, new = (item.get("from") or "").splitlines(), (item.get("to") or "").splitlines()
        print("  %s %s %s" % ({"adds": "足す", "updates": "変える", "deletes": "消す"}[kind], item.get("locale"), item.get("field")))
        lines = [line for line in list(difflib.unified_diff(old, new, n=0, lineterm=""))[2:] if not line.startswith("@@")]
        for line in lines:
            print("    %s %s" % ({"-": "前", "+": "後"}[line[0]], line[1:]))
        if not lines:
            print("    文の終わりの改行だけ")


def removes_text(plan):
    """項目を空にする変更も、asc は updates に「後」の無い形で入れる。"""
    return any(kind == "deletes" or (kind == "updates" and not item.get("to")) for kind, item in text_changes(plan))


def image_jobs(root, app, target, locales):
    """(端末の種類, ストアの言語, 置き場所, 枚数)。画像の無い言語は飛ばして知らせる。"""
    jobs, without = [], []
    for device, pattern in target.get("screenshots", {}).items():
        for locale in locales:
            folder = pattern.format(locale=config.app_locale(app, locale), store_locale=locale)
            full = os.path.join(root, folder)
            files = sorted(f for f in os.listdir(full) if f.endswith(".png") and not f.startswith("_")) if os.path.isdir(full) else []
            if files:
                jobs.append((device, locale, folder, files))
            else:
                without.append("%s %s (%s)" % (device, locale, folder))
    return jobs, without


def results_in(answer):
    """asc の答えの中の、ファイルごとの結果。言語でまとめた形でも、1 言語の形でも拾う。"""
    if isinstance(answer, dict):
        for key, value in answer.items():
            if key == "results" and isinstance(value, list):
                yield from value
            else:
                yield from results_in(value)
    elif isinstance(answer, list):
        for value in answer:
            yield from results_in(value)


def moving(preview):
    """まだストアと違う画像。並べ替えだけの画像は、asc では skipped のまま state に出る。"""
    return [row for row in results_in(preview) if not row.get("skipped") or row.get("state") == "would-reorder"]


def show_images(job, preview):
    """変わる画像があるか。"""
    device, locale, _, files = job
    rows, changed = list(results_in(preview)), moving(preview)
    if rows and not changed:
        print("画像: %s %s 違いなし (%d 枚)" % (device, locale, len(files)))
        return False
    print("画像: %s %s を %d 枚にそろえる: %s" % (device, locale, len(files), "、".join(files)))
    for row in changed:
        print("    %s %s" % (row.get("state") or "変わる", row.get("fileName")))
    return True


def image_arguments(app, target, version, job, work):
    device, locale, folder, files = job
    return ["screenshots", "upload", "--app", app["appId"], "--version", version, "--platform", target["platform"],
            "--locale", locale, "--device-type", device, "--path", staged(work, folder, device, locale, files), "--replace"]


def staged(work, folder, device, locale, files):
    """並べた確認用の画像 (_overview.png) がまざらないよう、上げる物だけを別の場所に写す。"""
    root, relative = work
    out = os.path.join(relative, device, locale)
    shutil.rmtree(os.path.join(root, out), ignore_errors=True)
    os.makedirs(os.path.join(root, out))
    for name in files:
        shutil.copyfile(os.path.join(root, folder, name), os.path.join(root, out, name))
    return out


def fingerprint(root, folders, plans):
    digest = hashlib.sha256(json.dumps(plans, ensure_ascii=False, sort_keys=True).encode())
    for folder in folders:
        for name in sorted(os.listdir(os.path.join(root, folder))):
            path = os.path.join(root, folder, name)
            if os.path.isfile(path):
                with open(path, "rb") as handle:
                    digest.update(name.encode() + hashlib.sha256(handle.read()).digest())
    return digest.hexdigest()[:8]


def require_ready(root, app, target, version):
    """入れる版の文に、機械で分かる間違いが残っていないか。足りない言語などは、差分と一緒に見せる。"""
    names = config.versions(os.path.join(root, target["metadata"]))
    if version not in names:
        raise config.Stop("%s/version/%s が無い。next-version %s で作る" % (target["metadata"], version, version))
    report = check.Report()
    check.check_metadata(report, root, target["metadata"], app.get("authorLocales", ["ja", "en"]), version)
    current = config.listings(os.path.join(root, target["metadata"], "version", version))
    if names[0] != version:
        for locale, fields in current.items():
            if not fields.get("whatsNew"):
                report.error("version/%s/%s.json" % (version, locale), "更新文 (whatsNew) が無い")
    if report.errors:
        raise config.Stop("先に直す\n" + "\n".join("  %s: %s" % row for row in report.errors))
    for path, message in report.warnings:
        print("見ておく: %s: %s" % (path, message))
    return sorted(current)


def run(root, app_name, version, platform, only, app_info, write):
    app = config.pick(config.load(root, required=True), app_name)
    target = next((t for t in app.get("platforms", []) if t["platform"] == platform), None)
    if not target:
        raise config.Stop("%s の store.json に %s が無い" % (app["name"], platform))
    locales = require_ready(root, app, target, version)
    work = (root, os.path.join(".asc", "store-pipeline"))
    print("%s %s %s" % (app["name"], platform, version))

    # 新しい言語が混じっていないかを知るため、画像だけのときも掲載文の差分は読む
    text = text_arguments(app, target, version, app_info)
    plan = asc(text + ["--dry-run"], root, READ)
    with_text = only != "images" and bool(text_changes(plan))
    if only != "images":
        show_text(plan)
        if removes_text(plan):
            raise config.Stop("消す変更が入っている。この入口では消さない")

    jobs, previews = [], []
    if only != "text":
        # 画像は、その言語の掲載文がストアにできてからでないと受け付けられない
        newcomers = {item["locale"] for kind, item in text_changes(plan)
                     if kind == "adds" and item.get("scope") == "version" and item.get("field") == "description"}
        candidates, without = image_jobs(root, app, target, [locale for locale in locales if locale not in newcomers])
        for job in candidates:
            preview = asc(image_arguments(app, target, version, job, work) + ["--dry-run"], root, READ)
            if show_images(job, preview):
                jobs.append(job)
                previews.append(preview)
        for locale in sorted(newcomers):
            print("画像: %s は新しい言語なので、掲載文を入れたあとにもう一度 push する" % locale)
        for line in without:
            print("画像なし: %s。ストアでは主言語の画像が出る" % line)

    folders = [os.path.join(target["metadata"], "app-info"), os.path.join(target["metadata"], "version", version)]
    if not with_text and not jobs:
        print("\nストアはリポジトリと同じ。入れる物は無い")
        return 0
    seen = fingerprint(root, [f for f in folders if os.path.isdir(os.path.join(root, f))] + [job[2] for job in jobs],
                       [app["appId"], plan.get("appInfoId"), version, platform, only, with_text and text_changes(plan), previews])
    if not write:
        print("\n見せただけで、何も入れていない。この差分でよければ --write %s を付ける" % seen)
        return 0
    if write != seen:
        raise config.Stop("確認番号が違う (いまは %s)。見たあとに、文か画像かストアの中身が変わった。差分を見直す" % seen)

    if with_text:
        asc(text, root, WRITE)
    if jobs:
        backup = os.path.join(".asc", "backup", "%s-%s-%s" % (platform, version, datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")))
        asc(["screenshots", "download", "--app", app["appId"], "--version", version, "--platform", platform,
             "--output-dir", backup], root, READ)
        print("いまの画像を %s に残した" % backup)
    for job in jobs:
        arguments = image_arguments(app, target, version, job, work)
        asc(arguments + ["--confirm"], root, WRITE)
        # asc は途中の枚数で止まっても成功で終わったことがあるので、読み直して確かめる
        left = moving(asc(arguments + ["--dry-run"], root, READ))
        if left:
            raise config.Stop("%s %s がまだ %d 枚そろっていない。もう一度 push する" % (job[0], job[1], len(left)))
        print("入れた: %s %s" % (job[0], job[1]))

    if with_text:
        left = text_changes(asc(text + ["--dry-run"], root, READ))
        if left:
            raise config.Stop("読み直すと、まだ %d か所違う" % len(left))
    print("\n入れて、読み直した。審査には出していない")
    return 0
