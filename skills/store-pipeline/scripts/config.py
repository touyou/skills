"""アプリごとの設定 (scripts/store.json) と、リポジトリの中のファイルの探し方。"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys

CONFIG_PATH = os.path.join("scripts", "store.json")


class Stop(Exception):
    """利用者に見せて終わる失敗。"""


def read_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except ValueError as error:
        raise Stop("%s: JSON として読めない (%s)" % (path, error))


def write_json(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def check_revision(root, revision):
    done = subprocess.run(["git", "rev-parse", "--verify", "--quiet", revision + "^{commit}"], cwd=root, capture_output=True)
    if done.returncode != 0:
        raise Stop("比べる版 %s が見つからない" % revision)


def tracked_files(root):
    """Git が知っているファイル。無視しているビルド成果物や撮影結果は入らない。"""
    done = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=root, capture_output=True, encoding="utf-8",
    )
    if done.returncode != 0:
        raise Stop("%s は Git のリポジトリではない" % root)
    return sorted(path for path in set(done.stdout.split("\0")) if path and os.path.exists(os.path.join(root, path)))


def load(root, required=False):
    path = os.path.join(root, CONFIG_PATH)
    if os.path.exists(path):
        return read_json(path)["apps"]
    if required:
        raise Stop("%s が無い。書き方はスキルの references/config.md" % CONFIG_PATH)
    return [{"name": os.path.basename(os.path.abspath(root))}]


def pick(apps, name):
    found = [app for app in apps if name in (None, app["name"])]
    if len(found) != 1:
        raise Stop("--app で 1 つ選ぶ: %s" % "、".join(app["name"] for app in apps))
    return found[0]


def version_key(name):
    return [int(n) for n in re.findall(r"\d+", name)]


def versions(metadata_dir):
    """掲載文のある版を、古い順に。"""
    folder = os.path.join(metadata_dir, "version")
    names = os.listdir(folder) if os.path.isdir(folder) else []
    return sorted((name for name in names if os.path.isdir(os.path.join(folder, name))), key=version_key)


def listings(folder):
    """<言語>.json を {言語: 中身} にする。"""
    if not os.path.isdir(folder):
        return {}
    found = {
        name[:-5]: read_json(os.path.join(folder, name))
        for name in sorted(os.listdir(folder)) if name.endswith(".json")
    }
    for locale, fields in found.items():
        if not isinstance(fields, dict):
            raise Stop("%s/%s.json: {項目: 文} の形ではない" % (folder, locale))
    return found


def base_language(locale):
    return locale.split("-")[0]


def app_locale(app, store_locale):
    """ストアの言語 (es-MX) に当たる、アプリの中の言語 (es)。文字や地域で訳が分かれる中国語とポルトガル語はそのまま。"""
    override = app.get("appLocales", {}).get(store_locale)
    if override:
        return override
    return store_locale if store_locale.startswith(("zh-", "pt-")) else base_language(store_locale)


def main_guard(function, *args):
    try:
        return function(*args)
    except Stop as error:
        print("止めた: %s" % error, file=sys.stderr)
        return 1
