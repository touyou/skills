#!/usr/bin/env python3
"""ストアとローカライズの決まった作業。アプリのリポジトリの中で実行する。"""

from __future__ import annotations

import argparse
import sys

import capture
import check
import config
import publish
import translate


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="アプリのリポジトリ (既定は今の場所)")
    parser.add_argument("--app", help="1 リポジトリに複数のアプリがあるときの名前")
    commands = parser.add_subparsers(dest="command", required=True)

    sub = commands.add_parser("check", help="字数、訳し漏れ、差し込み記号、古くなった訳を見る")
    sub.add_argument("--base", help="この版と比べて、原文だけ変わった文言を探す (例: origin/main)")

    sub = commands.add_parser("export", help="訳す文言だけを JSON に書き出す")
    sub.add_argument("language")
    sub.add_argument("--since", help="この版のあとに原文だけ変わった文言も入れる (例: 前の版のコミット)")
    sub.add_argument("--out", required=True)

    sub = commands.add_parser("import", help="返ってきた訳を検査して、全部のカタログに入れる")
    sub.add_argument("file")

    sub = commands.add_parser("next-version", help="次の版の掲載文を、いまの版から写す")
    sub.add_argument("version")
    sub.add_argument("--platform", choices=["IOS", "MAC_OS", "VISION_OS", "TV_OS"])

    sub = commands.add_parser("capture", help="UI テストで、言語ごと・端末ごとに同じ場面を撮る (Mac)")
    sub.add_argument("devices", nargs="*", help="store.json の capture.devices の名前。省くと全部")
    sub.add_argument("--locale", action="append", help="アプリの中の言語 (くり返せる)。省くと store.json の全部")

    sub = commands.add_parser("push", help="掲載文と画像を App Store Connect の版と比べる。--write で入れる (Mac)")
    sub.add_argument("version")
    sub.add_argument("--platform", choices=["IOS", "MAC_OS", "VISION_OS", "TV_OS"], default="IOS")
    sub.add_argument("--only", choices=["text", "images"])
    sub.add_argument("--app-info", help="審査中の版があって、アプリ情報が 2 つあるときの ID")
    sub.add_argument("--write", metavar="確認番号", help="差分の最後に出た番号。見た差分と同じときだけ入れる")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse(argv)
    if args.command == "check":
        return check.run(args.root, args.base)
    if args.command == "export":
        return translate.export(args.root, args.app, args.language, args.since, args.out)
    if args.command == "import":
        return translate.merge(args.root, args.app, args.file)
    if args.command == "next-version":
        return translate.next_version(args.root, args.app, args.platform, args.version)
    if args.command == "capture":
        return capture.run(args.root, args.app, args.devices, args.locale)
    return publish.run(args.root, args.app, args.version, args.platform, args.only, args.app_info, args.write)


if __name__ == "__main__":
    sys.exit(config.main_guard(main))
