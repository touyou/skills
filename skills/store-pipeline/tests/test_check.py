import unittest

from helpers import RepositoryCase, unit


class Listing(RepositoryCase):
    def listing(self, version="1.0.0", locale="en-US", **fields):
        self.write("metadata/ios/app-info/%s.json" % locale, {"name": "App", "subtitle": "Sub"})
        self.write("metadata/ios/version/%s/%s.json" % (version, locale), {"description": "x", **fields})

    def test_exact_limit_passes_and_one_more_fails(self):
        self.listing(description="あ" * 4000, keywords="a" * 100, promotionalText="a" * 170)
        self.assertEqual(self.run_store("check")[0], 0)
        self.listing(description="あ" * 4001)
        code, out = self.run_store("check")
        self.assertEqual(code, 1)
        self.assertIn("description が 4001 字。上限は 4000 字なので、1 字減らす", out)

    def test_name_and_subtitle_limits(self):
        self.write("metadata/ios/app-info/ja.json", {"name": "n" * 31, "subtitle": "s" * 31})
        code, out = self.run_store("check")
        self.assertEqual(code, 1)
        self.assertIn("name が 31 字", out)
        self.assertIn("subtitle が 31 字", out)

    def test_only_the_newest_version_counts(self):
        self.listing("1.9.0", description="x" * 4001)
        self.listing("1.10.0", whatsNew="new")
        self.assertEqual(self.run_store("check")[0], 0)

    def test_missing_and_repeated_release_notes(self):
        self.listing("1.0.0", whatsNew="same")
        self.listing("1.0.0", "ja", whatsNew="同じ")
        self.listing("1.1.0", whatsNew="same")
        code, out = self.run_store("check")
        self.assertEqual(code, 0)
        self.assertIn("更新文が前の版 1.0.0 と同じまま", out)
        self.assertIn("ja の掲載文が無い", out)

    def test_language_with_fewer_fields_than_the_author(self):
        self.listing(keywords="a,b")
        self.listing(locale="ko")
        self.assertIn("ko.json: 無い項目: keywords", self.run_store("check")[1])

    def test_mistakes_in_the_call_are_not_a_pass(self):
        self.listing()
        self.commit()
        self.assertEqual(self.run_store("check", "--base", "nope")[0], 1)
        self.write("scripts/store.json", {"apps": [{"name": "A", "platforms": [{"platform": "IOS", "metadata": "metadta/ios"}]}]})
        self.assertIn("metadta/ios が無い", self.run_store("check")[1])

    def test_description_changed_only_in_the_author_languages(self):
        for version, text in (("1.0.0", "old"), ("1.1.0", "new")):
            self.listing(version, description=text, whatsNew=version)
            self.listing(version, "ko", description="그대로", whatsNew=version)
        self.assertIn("description は en-US だけ変わった。ko の訳が古い", self.run_store("check")[1])

    def test_html_tag_fails_but_plain_brackets_pass(self):
        self.listing(description="Press <Enter>, a < b > c")
        self.assertEqual(self.run_store("check")[0], 0)
        self.listing(description="<b>bold</b>")
        self.assertEqual(self.run_store("check")[0], 1)

    def test_google_play_limits(self):
        self.write("app/src/main/play/release-notes/ja-JP/production.txt", "あ" * 500 + "\n")
        self.assertEqual(self.run_store("check")[0], 0)
        self.write("app/src/main/play/listings/ja-JP/short-description.txt", "あ" * 81)
        self.assertEqual(self.run_store("check")[0], 1)


class Catalogs(RepositoryCase):
    def errors(self, entry, key="%lld sounds", language="es"):
        self.catalog({key: {"localizations": {language: entry}}})
        return self.run_store("check")

    def test_missing_translation_in_another_catalog(self):
        self.catalog({"Save": {"localizations": {"ja": unit("保存")}}})
        self.catalog({"Open": {}, "%lld / 500": {}, "": {}}, path="Widget/Localizable.xcstrings")
        code, out = self.run_store("check")
        self.assertEqual(code, 1)
        self.assertIn("ja の訳が 1 件無い: 「Open」", out)

    def test_untouched_entries_are_not_missing(self):
        self.catalog({
            "Save": {"localizations": {"ja": unit("保存")}},
            "Brand": {"shouldTranslate": False},
            "Gone": {"extractionState": "stale"},
        })
        code, out = self.run_store("check")
        self.assertEqual(code, 0)
        self.assertIn("コードから消えた文言が 1 件", out)

    def test_english_keys_of_a_japanese_app_need_no_english(self):
        self.catalog({"保存": {"localizations": {"en": unit("Save")}}, "URL (https://…)": {}, "削除": {}}, source="ja")
        self.assertIn("en の訳が 1 件無い: 「削除」", self.run_store("check")[1])

    def test_japanese_keys_of_an_english_app_need_english(self):
        self.catalog({"枚数": {"localizations": {"ja": unit("枚数")}}, "Save": {"localizations": {"ja": unit("保存")}}})
        code, out = self.run_store("check")
        self.assertEqual(code, 1)
        self.assertIn("en の訳が 1 件無い: 「枚数」", out)

    def test_new_state_is_untranslated(self):
        self.assertEqual(self.errors(unit("%lld sonidos", "new"))[0], 1)

    def test_lost_wrong_and_extra_placeholders(self):
        self.assertEqual(self.errors(unit("%lld sonidos"))[0], 0)
        for wrong in ("sonidos", "%@ sonidos", "%d sonidos", "%lld sonidos %@"):
            self.assertEqual(self.errors(unit(wrong))[0], 1, wrong)

    def test_reordered_placeholders_need_positions(self):
        key = "%@ of %lld"
        self.assertEqual(self.errors(unit("%2$lld de %1$@"), key)[0], 0)
        self.assertEqual(self.errors(unit("%lld de %@"), key)[0], 1)

    def test_plural_may_drop_the_number_only_for_one(self):
        def plural(one, other):
            return {"variations": {"plural": {"one": unit(one), "other": unit(other)}}}
        self.assertEqual(self.errors(plural("un sonido", "%lld sonidos"))[0], 0)
        self.assertEqual(self.errors(plural("un sonido", "sonidos"))[0], 1)
        self.assertEqual(self.errors(plural("%@ sonido", "%lld sonidos"))[0], 1)

    def test_polish_needs_its_own_plural_forms(self):
        def plural(**forms):
            return {"variations": {"plural": {name: unit(text) for name, text in forms.items()}}}
        full = {"one": "%lld plik", "few": "%lld pliki", "many": "%lld plików", "other": "%lld pliku"}
        self.assertNotIn("複数形", self.errors(plural(**full), language="pl")[1])
        self.assertIn("pl の複数形に few が無い", self.errors(plural(one="%lld plik", many="%lld", other="%lld"), language="pl")[1])
        self.assertEqual(self.errors(plural(**{**full, "few": "pliki"}), language="pl")[0], 1)

    def test_broken_substitutions(self):
        def entry(name, text):
            rule = {"argNum": 1, "formatSpecifier": "lld", "variations": {"plural": {"other": unit(text)}}}
            return {"stringUnit": {"state": "translated", "value": "%#@count@"}, "substitutions": {name: rule}}
        self.assertEqual(self.errors(entry("count", "%arg cosas"))[0], 0)
        self.assertEqual(self.errors(entry("other", "%arg cosas"))[0], 1)
        self.assertEqual(self.errors(entry("count", "cosas"))[0], 1)

    def test_precision_has_to_match(self):
        self.assertEqual(self.errors(unit("%f s"), "%.1f s")[0], 1)
        self.assertEqual(self.errors(unit("%.1f s"), "%.1f s")[0], 0)

    def test_substitutions_compare_by_argument(self):
        rule = {"argNum": 2, "formatSpecifier": "lld", "variations": {"plural": {"other": unit("%arg cosas")}}}
        entry = {"stringUnit": {"state": "translated", "value": "%1$@: %#@count@"}, "substitutions": {"count": rule}}
        self.assertEqual(self.errors(entry, "%@: %lld")[0], 0)

    def test_percent_sign_is_not_a_placeholder(self):
        self.assertEqual(self.errors(unit("50% de descuento, 100%"), "50% off, 100%")[0], 0)
        self.assertEqual(self.errors(unit("100%der Zeit"), "100%free")[0], 0)

    def test_siri_phrases(self):
        def phrases(*texts):
            return {"stringSet": {"state": "translated", "values": list(texts)}}
        key = "Play ${sound} in ${applicationName}"
        source = phrases(key, "Play in ${applicationName}")

        def code(*texts):
            self.catalog({key: {"localizations": {"en": source, "ko": phrases(*texts)}}}, path="App/AppShortcuts.xcstrings")
            return self.run_store("check")[0]
        self.assertEqual(code("${applicationName}에서 ${sound} 재생", "${applicationName} 재생"), 0)
        self.assertEqual(code("${sound} 재생"), 1)
        self.assertEqual(code("${applicationName}에서 ${name} 재생"), 1)

    def test_source_changed_after_translation(self):
        def strings(ja, ko):
            return {"greeting": {"localizations": {"en": unit("Hi"), "ja": unit(ja), "ko": unit(ko)}}}
        self.catalog(strings("やあ", "안녕"))
        self.commit()
        self.assertNotIn("古い", self.run_store("check", "--base", "HEAD")[1])
        self.catalog(strings("こんにちは", "안녕"))
        self.assertIn("ko の訳が古いかもしれない 1 件", self.run_store("check", "--base", "HEAD")[1])
        self.catalog(strings("こんにちは", "안녕하세요"))
        self.assertNotIn("古い", self.run_store("check", "--base", "HEAD")[1])

    def test_two_apps_may_speak_different_languages(self):
        self.write("scripts/store.json", {"apps": [{"name": "A", "paths": ["a"]}, {"name": "B", "paths": ["b"]}]})
        self.catalog({"Save": {"localizations": {"ja": unit("保存"), "pl": unit("Zapisz")}}}, path="a/L.xcstrings")
        self.catalog({"Open": {"localizations": {"ja": unit("開く")}}}, path="b/L.xcstrings")
        self.assertEqual(self.run_store("check")[0], 0)

    def test_store_image_without_a_headline(self):
        shot = {"file": "01.png", "title": {"ja": "見出し", "en": "Headline"}}
        frames = {"locales": ["ja", "en"], "sets": [{"name": "iphone", "shots": [shot]}]}
        self.write("scripts/store_frames.json", frames)
        self.assertEqual(self.run_store("check")[0], 0)
        self.write("scripts/store_frames.json", {**frames, "locales": ["ja", "en", "ko"]})
        self.assertIn("ko の見出しが無い", self.run_store("check")[1])

    def test_broken_json_is_reported(self):
        self.write("App/Localizable.xcstrings", "{")
        code, out = self.run_store("check")
        self.assertEqual(code, 1)
        self.assertIn("JSON として読めない", out)


if __name__ == "__main__":
    unittest.main()
