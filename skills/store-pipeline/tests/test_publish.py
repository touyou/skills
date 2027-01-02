import json
import os
import re
import unittest

from helpers import RepositoryCase

# ストアの身代わり。state.json を読み書きし、呼ばれ方を calls に残す
ASC = r'''
import json, os, pathlib, sys
home = pathlib.Path(HOME)
args = sys.argv[1:]
value = lambda name: args[args.index(name) + 1]
dry = "--dry-run" in args
with open(home / "calls", "a") as log:
    log.write(json.dumps({"args": args, "readOnly": os.environ.get("ASC_READ_ONLY")}) + "\n")
state = json.loads((home / "state.json").read_text())
if args[:2] == ["metadata", "apply"]:
    plan = {"adds": [], "updates": [], "deletes": []}
    for scope, folder in (("app-info", "app-info"), ("version", "version/" + value("--version"))):
        for file in sorted(pathlib.Path(value("--dir"), folder).glob("*.json")):
            for field, text in json.loads(file.read_text()).items():
                key = "%s/%s/%s" % (scope, file.stem, field)
                if state["text"].get(key) != text:
                    kind = "updates" if key in state["text"] else "adds"
                    plan[kind].append({"scope": scope, "locale": file.stem, "field": field, "from": state["text"].get(key, ""), "to": text})
                    if not dry:
                        state["text"][key] = text
    print(json.dumps(plan))
elif args[:2] == ["screenshots", "upload"]:
    if not dry and "--confirm" not in args:
        sys.exit("needs --confirm")
    key = value("--device-type") + "/" + value("--locale")
    local = {p.name: p.read_bytes().hex() for p in sorted(pathlib.Path(value("--path")).iterdir())}
    remote = state["images"].get(key, {})
    order = [h for h in remote.values() if h in local.values()] == [h for h in local.values() if h in remote.values()]
    rows = [{"fileName": n, "skipped": True, "state": "skipped" if order else "would-reorder"} if h in remote.values()
            else {"fileName": n, "state": "would-upload"} for n, h in local.items()]
    if not dry:
        state["images"][key] = dict(list(local.items())[:int(os.environ.get("FAKE_UPLOADS", "99"))])
    print(json.dumps({"localizations": [{"locale": value("--locale"), "results": rows}]}))
elif args[:2] == ["screenshots", "download"]:
    pathlib.Path(value("--output-dir")).mkdir(parents=True)
    pathlib.Path(value("--output-dir"), "images.json").write_text(json.dumps(state["images"]))
    print("{}")
(home / "state.json").write_text(json.dumps(state))
'''


class Push(RepositoryCase):
    def setUp(self):
        super().setUp()
        self.fake("asc", ASC.replace("HOME", repr(str(self.root)), 1))
        self.write("state.json", {"text": {"version/ja/description": "古い説明"}, "images": {}})
        self.write("scripts/store.json", {"apps": [{"name": "App", "appId": "42", "platforms": [{
            "platform": "IOS", "metadata": "metadata/ios", "screenshots": {"IPHONE_69": "Store/iphone/{locale}"},
        }]}]})
        self.write("metadata/ios/version/1.0.0/ja.json", {"description": "古い説明"})
        self.write("metadata/ios/version/1.1.0/ja.json", {"description": "新しい説明", "whatsNew": "直しました"})
        self.write("Store/iphone/ja/01.png", "a")
        self.write("Store/iphone/ja/_overview.png", "sheet")

    def push(self, *arguments):
        return self.run_store("push", "1.1.0", *arguments)

    def number(self, out):
        return re.search(r"--write (\w+)", out)[1]

    def writes(self):
        path = self.root / "calls"
        calls = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        return [call["args"][:2] for call in calls if not call["readOnly"]]

    def test_shows_the_difference_and_writes_nothing(self):
        before = self.read("state.json")
        code, out = self.push()
        self.assertEqual(code, 0, out)
        self.assertIn("変える ja description", out)
        self.assertIn("前 古い説明", out)
        self.assertIn("IPHONE_69 ja を 1 枚にそろえる: 01.png", out)
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.read("state.json"), before)

    def test_writes_what_was_shown_then_finds_nothing_left(self):
        number = self.number(self.push()[1])
        self.assertEqual(number, self.number(self.push()[1]))
        code, out = self.push("--write", number)
        self.assertEqual(code, 0, out)
        state = self.read("state.json")
        self.assertEqual(state["text"]["version/ja/description"], "新しい説明")
        self.assertEqual(list(state["images"]["IPHONE_69/ja"]), ["01.png"])
        self.assertIn("入れる物は無い", self.push()[1])
        for words in self.writes():
            self.assertNotIn("submit", words)

    def test_stops_when_anything_changed_after_the_preview(self):
        for change in (lambda: self.write("Store/iphone/ja/01.png", "b"),
                       lambda: self.write("metadata/ios/version/1.1.0/ja.json", {"description": "別", "whatsNew": "x"}),
                       lambda: self.write("state.json", {"text": {"version/ja/description": "手で直した"}, "images": {}})):
            number = self.number(self.push()[1])
            change()
            code, out = self.push("--write", number)
            self.assertEqual(code, 1)
            self.assertIn("確認番号が違う", out)
        self.assertEqual(self.writes(), [])

    def test_stops_before_the_store_on_bad_text(self):
        self.write("metadata/ios/version/1.1.0/ja.json", {"description": "x" * 4001})
        code, out = self.push()
        self.assertEqual(code, 1)
        self.assertIn("1 字減らす", out)
        self.assertIn("更新文 (whatsNew) が無い", out)
        self.assertFalse((self.root / "calls").exists())

    def test_new_language_gets_its_text_first(self):
        self.write("metadata/ios/version/1.1.0/es-MX.json", {"description": "Hola", "whatsNew": "x"})
        self.write("Store/iphone/es/01.png", "es")
        out = self.push()[1]
        self.assertIn("es-MX は新しい言語", out)
        self.assertEqual(self.push("--write", self.number(out))[0], 0)
        self.assertIn("IPHONE_69 es-MX を 1 枚にそろえる", self.push()[1])

    def test_language_without_images_is_named(self):
        self.write("metadata/ios/version/1.1.0/ko.json", {"description": "x", "whatsNew": "x"})
        state = self.read("state.json")
        state["text"]["version/ko/description"] = "y"
        self.write("state.json", state)
        self.assertIn("画像なし: IPHONE_69 ko", self.push()[1])

    def test_every_changed_line_is_shown(self):
        self.write("state.json", {"text": {"version/ja/description": "一行目\n同じ\n無料です。"}, "images": {}})
        self.write("metadata/ios/version/1.1.0/ja.json", {"description": "一行目!\n同じ\n有料です。", "whatsNew": "あ" * 200})
        out = self.push("--only", "text")[1]
        for line in ("前 一行目", "後 一行目!", "前 無料です。", "後 有料です。", "あ" * 200):
            self.assertIn(line, out)
        self.assertNotIn("同じ", out)

    def test_swapped_images_are_a_change(self):
        self.write("Store/iphone/ja/02.png", "b")
        self.push("--write", self.number(self.push()[1]))
        self.write("Store/iphone/ja/01.png", "b")
        self.write("Store/iphone/ja/02.png", "a")
        out = self.push()[1]
        self.assertIn("would-reorder 01.png", out)
        self.assertEqual(self.push("--write", self.number(out))[0], 0)
        self.assertIn("入れる物は無い", self.push()[1])

    def test_first_backup_survives_the_next_push(self):
        for content in ("b", "c"):
            self.write("Store/iphone/ja/01.png", content)
            self.push("--write", self.number(self.push("--only", "images")[1]), "--only", "images")
        self.assertEqual(len(list((self.root / ".asc/backup").iterdir())), 2)

    def test_clearing_a_field_is_refused(self):
        self.write("metadata/ios/version/1.1.0/ja.json", {"description": "", "whatsNew": "x"})
        code, out = self.push()
        self.assertEqual(code, 1)
        self.assertIn("消す変更", out)

    def test_upload_that_stopped_halfway_is_noticed(self):
        self.write("Store/iphone/ja/02.png", "b")
        number = self.number(self.push()[1])
        os.environ["FAKE_UPLOADS"] = "1"
        self.addCleanup(os.environ.pop, "FAKE_UPLOADS")
        code, out = self.push("--write", number)
        self.assertEqual(code, 1)
        self.assertIn("まだ 1 枚そろっていない", out)

    def test_failure_of_asc_is_shown(self):
        self.fake("asc", "import sys; sys.exit('no credentials')")
        code, out = self.push()
        self.assertEqual(code, 1)
        self.assertIn("no credentials", out)


if __name__ == "__main__":
    unittest.main()
