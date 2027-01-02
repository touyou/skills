import json
import os
import pathlib
import struct
import tempfile
import unittest

from helpers import RepositoryCase
import capture

# 呼ばれ方を calls に残し、テストの結果として決まった大きさの PNG を 2 枚返す
XCODEBUILD = r'''
import json, os, sys
open("calls", "a").write(json.dumps({"args": sys.argv[1:], "env": {k: v for k, v in os.environ.items() if k.startswith("TEST_RUNNER_")}}) + "\n")
sys.exit(int(os.environ.get("FAKE_TEST_EXIT", "0")))
'''
XCRUN = r'''
import json, os, pathlib, struct, sys, zlib
args = sys.argv[1:]
def png(path, size, padding=0):
    w, h = map(int, size.split("x"))
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    pathlib.Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">II5B", w, h, 8, 0, 0, 0, 0))
        + chunk(b"teXt", b"k\0" + b"x" * padding) + chunk(b"IDAT", zlib.compress(bytes((w + 1) * h))) + chunk(b"IEND", b""))
if args[:2] == ["simctl", "list"]:
    device = lambda udid: [{"name": "iPhone 18 Pro Max", "udid": udid}, {"name": "iPhone Duo", "udid": "duo-" + udid}]
    print(json.dumps({"devices": {"com.apple.CoreSimulator.SimRuntime.iOS-27-3": device("new"), "com.apple.CoreSimulator.SimRuntime.iOS-27-0": device("old")}}))
elif "screenshot" in args:
    png(args[-1], "10x10", 2_000_000 if os.environ.get("FAKE_FOLD") == "open" else 10)
elif args[0] == "xcresulttool":
    out = pathlib.Path(args[args.index("--output-path") + 1]); out.mkdir(parents=True)
    rows = []
    for name in ("01-list", "02-detail"):
        png(out / (name + ".bin"), os.environ.get("FAKE_SIZE", "1320x2868"))
        rows.append({"exportedFileName": name + ".bin", "suggestedHumanReadableName": name + "_0_01234567-89AB-CDEF-0123-456789ABCDEF.png"})
    (out / "manifest.json").write_text(json.dumps([{"attachments": rows}]))
'''


class Capture(RepositoryCase):
    def setUp(self):
        super().setUp()
        self.fake("xcodebuild", XCODEBUILD.replace('"calls"', repr(str(self.root / "calls"))))
        self.fake("xcrun", XCRUN)
        self.settings = {
            "project": "App.xcodeproj", "scheme": "App", "test": "UITests/ScreenshotTests", "locales": ["en", "ko"],
            "env": {"LANGUAGE": "{locale}"},
            "devices": {
                "iphone": {"simulator": "iPhone 18 Pro Max", "size": "1320x2868"},
                "duo-open": {"simulator": "iPhone Duo", "fold": "open", "size": "1320x2868", "env": {"DUO": "1"}},
            },
        }

    def capture(self, *arguments, **environment):
        self.write("scripts/store.json", {"apps": [{"name": "App", "capture": self.settings}]})
        self.addCleanup(lambda: [os.environ.pop(key, None) for key in environment])
        os.environ.update(environment)
        return self.run_store("capture", *arguments)

    def calls(self):
        return [json.loads(line) for line in (self.root / "calls").read_text().splitlines()]

    def test_same_scenes_for_every_language(self):
        code, out = self.capture("iphone")
        self.assertEqual(code, 0, out)
        for locale in ("en", "ko"):
            names = sorted(p.name for p in (self.root / "Screenshots/iphone" / locale).iterdir())
            self.assertEqual(names, ["01-list.png", "02-detail.png"])
        english, korean = self.calls()
        self.assertIn("id=new", korean["args"])
        self.assertEqual(korean["args"][korean["args"].index("-testRegion") + 1], "KR")
        self.assertEqual(korean["env"], {"TEST_RUNNER_LANGUAGE": "ko"})

    def test_chosen_scenes_get_their_store_names(self):
        self.settings["files"] = {"02-detail": "01-cover"}
        self.assertEqual(self.capture("iphone", "--locale", "en")[0], 0)
        self.assertEqual([p.name for p in (self.root / "Screenshots/iphone/en").iterdir()], ["01-cover.png"])
        self.settings["files"] = {"missing": "01-cover"}
        code, out = self.capture("iphone", "--locale", "en")
        self.assertEqual(code, 1)
        self.assertIn("撮れていない場面がある: 01-cover", out)

    def test_wrong_size_and_failed_test_are_reported(self):
        self.assertIn("大きさが 1320x2868 ではない", self.capture("iphone", FAKE_SIZE="1206x2622")[1])
        code, out = self.capture("iphone", FAKE_TEST_EXIT="65")
        self.assertEqual(code, 1)
        self.assertIn("テストが失敗した", out)

    def test_good_images_stay_when_the_new_ones_are_wrong(self):
        self.capture("iphone", "--locale", "en")
        before = (self.root / "Screenshots/iphone/en/01-list.png").read_bytes()
        self.capture("iphone", "--locale", "en", FAKE_SIZE="1206x2622")
        self.assertEqual((self.root / "Screenshots/iphone/en/01-list.png").read_bytes(), before)

    def test_output_has_to_keep_devices_apart(self):
        self.settings["output"] = "Screenshots/{locale}"
        self.assertEqual(self.capture("iphone")[0], 1)

    def test_region_of_a_new_language(self):
        self.assertEqual([capture.region(code) for code in ("pl", "pt-BR", "vi", "en")], ["PL", "BR", "VN", "US"])

    def test_duo_in_the_other_state_is_left_for_later(self):
        code, out = self.capture()
        self.assertEqual(code, 0, out)
        self.assertIn("capture duo-open", out)
        self.assertEqual(self.capture("duo-open")[0], 1)
        code, out = self.capture("duo-open", "--locale", "en", FAKE_FOLD="open")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.calls()[-1]["env"], {"TEST_RUNNER_LANGUAGE": "en", "TEST_RUNNER_DUO": "1"})

    def test_older_system_when_asked(self):
        self.settings["devices"]["iphone"]["os"] = "27.0"
        self.capture("iphone", "--locale", "en")
        self.assertIn("id=old", self.calls()[0]["args"])


class Orientation(unittest.TestCase):
    def test_orientation_marks_are_removed_and_the_rest_stays(self):
        def chunk(kind, data):
            return struct.pack(">I", len(data)) + kind + data + b"crc!"
        head, pixels = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", b"x" * 13), chunk(b"IDAT", b"y" * 20)
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder, "a.png")
            path.write_bytes(head + chunk(b"eXIf", b"6") + chunk(b"iTXt", b"XML:com.adobe.xmp\0..") + pixels)
            capture.drop_orientation(path)
            self.assertEqual(path.read_bytes(), head + pixels)


if __name__ == "__main__":
    unittest.main()
