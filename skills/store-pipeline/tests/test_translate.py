import json
import unittest

from helpers import RepositoryCase, unit


class Translate(RepositoryCase):
    def setUp(self):
        super().setUp()
        save = {"comment": "ボタン", "localizations": {"ja": unit("保存")}}
        self.catalog({"Save": save, "%lld items": {"localizations": {"ja": unit("%lld 件")}}})
        self.catalog({"Save": save}, path="Widget/Localizable.xcstrings")
        self.commit()

    def export(self, *extra, fresh=True):
        if fresh:
            (self.root / "ko.json").unlink(missing_ok=True)
        code, out = self.run_store("export", "ko", "--out", str(self.root / "ko.json"), *extra)
        self.assertEqual(code, 0, out)
        return self.read("ko.json")

    def merge(self, job, *words):
        by_key = dict(zip(("Save", "%lld items"), words))
        job["translations"].update({row["id"]: by_key[row["key"]] for row in job["entries"] if row["key"] in by_key})
        self.write("ko.json", job)
        return self.run_store("import", str(self.root / "ko.json"))

    def test_same_text_is_asked_once_and_written_everywhere(self):
        job = self.export()
        self.assertEqual([row["key"] for row in job["entries"]], ["Save", "%lld items"])
        self.assertEqual(job["entries"][0]["in"], ["App/Localizable.xcstrings", "Widget/Localizable.xcstrings"])
        self.assertEqual(self.merge(job, "저장", "%lld개")[0], 0)
        self.assertEqual(self.read("Widget/Localizable.xcstrings")["strings"]["Save"]["localizations"]["ko"], unit("저장", "machine_translated"))
        self.assertEqual(self.run_store("check")[0], 0)

    def test_nothing_is_written_when_one_translation_is_wrong(self):
        before = (self.root / "App/Localizable.xcstrings").read_text()
        for wrong in (("저장", "개"), ("", "%lld개"), ("저장",), (["저장"], "%lld개")):
            code, out = self.merge(self.export(), *wrong)
            self.assertEqual(code, 1, out)
            self.assertEqual((self.root / "App/Localizable.xcstrings").read_text(), before)

    def test_translated_text_is_not_asked_again_but_changed_source_is(self):
        self.merge(self.export(), "저장", "%lld개")
        self.commit()
        self.assertEqual(self.export()["entries"], [])
        data = self.read("App/Localizable.xcstrings")
        data["strings"]["Save"]["localizations"]["ja"] = unit("保存する")
        self.write("App/Localizable.xcstrings", data)
        self.assertEqual(self.export()["entries"], [])
        row, = self.export("--since", "HEAD")["entries"]
        self.assertEqual((row["ja"], row["current"]), ("保存する", "저장"))

    def test_a_new_catalog_reuses_the_existing_translation(self):
        self.merge(self.export(), "저장", "%lld개")
        self.catalog({"Save": {"localizations": {"ja": unit("保存")}}}, path="Watch/Localizable.xcstrings")
        job = self.export()
        self.assertEqual(job["entries"], [])
        self.assertEqual(list(job["translations"].values()), ["저장"])
        self.assertEqual(self.merge(job)[0], 0)
        self.assertEqual(self.run_store("check")[0], 0)

    def test_existing_translations_of_the_same_text_are_not_replaced(self):
        def save(ko=None):
            return {"Save": {"localizations": {"ja": unit("保存"), **({"ko": unit(ko)} if ko else {})}}}
        for path, ko in (("App/Localizable.xcstrings", "저장"), ("Widget/Localizable.xcstrings", "보관"), ("Watch/Localizable.xcstrings", None)):
            self.catalog(save(ko), path=path)
        self.assertEqual(self.merge(self.export())[0], 0)
        texts = [self.read(p + "/Localizable.xcstrings")["strings"]["Save"]["localizations"]["ko"]["stringUnit"]["value"]
                 for p in ("App", "Widget", "Watch")]
        self.assertEqual(texts[:2], ["저장", "보관"])
        self.assertIn(texts[2], texts[:2])

    def test_exporting_again_keeps_finished_work(self):
        job = self.export()
        job["translations"][job["entries"][0]["id"]] = "저장"
        self.write("ko.json", job)
        self.assertEqual(list(self.export(fresh=False)["translations"].values()), ["저장"])

    def test_unknown_revision_stops(self):
        self.assertEqual(self.run_store("export", "ko", "--since", "nope", "--out", str(self.root / "x.json"))[0], 1)

    def test_plural_needs_other(self):
        self.assertEqual(self.merge(self.export(), "저장", {"plural": {"one": "하나"}})[0], 1)
        self.assertEqual(self.merge(self.export(), "저장", {"plural": {"one": "하나", "other": "%lld개"}})[0], 0)
        self.assertEqual(self.run_store("check")[0], 0)

    def test_text_changed_while_translating(self):
        job = self.export()
        self.catalog({"Save all": {"localizations": {"ja": unit("全部保存")}}})
        code, out = self.merge(job, "저장", "%lld개")
        self.assertEqual(code, 1)
        self.assertIn("書き出したあとに原文が変わった", out)

    def test_glossary_goes_with_the_job(self):
        self.write("docs/localization/glossary.json", {"snooze": {"ko": "미루기", "es": "posponer"}, "pad": {"es": "pad"}})
        self.assertEqual(self.export()["glossary"], {"snooze": "미루기"})

    def test_import_changes_only_the_new_lines(self):
        before = (self.root / "App/Localizable.xcstrings").read_text().splitlines()
        self.merge(self.export(), "저장", "%lld개")
        after = (self.root / "App/Localizable.xcstrings").read_text().splitlines()
        self.assertEqual([line for line in before if line.rstrip(",") not in {x.rstrip(",") for x in after}], [])
        json.loads("\n".join(after))


class NextVersion(RepositoryCase):
    def test_copies_from_the_version_below(self):
        for version in ("1.0.0", "2.0.0"):
            self.write("metadata/ios/version/%s/ja.json" % version, {"description": version})
        self.run_store("next-version", "1.1.0")
        self.assertEqual(self.read("metadata/ios/version/1.1.0/ja.json"), {"description": "1.0.0"})

    def test_copies_everything_but_the_release_notes(self):
        for version in ("1.9.0", "1.10.0"):
            self.write("metadata/ios/version/%s/ja.json" % version, {"description": version, "whatsNew": "x"})
        self.assertEqual(self.run_store("next-version", "1.11.0")[0], 0)
        self.assertEqual(self.read("metadata/ios/version/1.11.0/ja.json"), {"description": "1.10.0"})

    def test_keeps_what_is_already_written(self):
        self.write("metadata/ios/version/1.0.0/ja.json", {"description": "old"})
        self.write("metadata/ios/version/1.1.0/ja.json", {"description": "mine", "whatsNew": "書いた"})
        self.run_store("next-version", "1.1.0")
        self.assertEqual(self.read("metadata/ios/version/1.1.0/ja.json")["whatsNew"], "書いた")


if __name__ == "__main__":
    unittest.main()
