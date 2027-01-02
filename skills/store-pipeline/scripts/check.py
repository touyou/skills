"""ストアの文とアプリの文言の、機械で分かる間違いを探す。標準ライブラリだけで動くので CI でも使える。"""

from __future__ import annotations

import json
import os
import re
import subprocess

import catalog
import config

APP_STORE_LIMITS = {
    "name": 30, "subtitle": 30, "keywords": 100, "promotionalText": 170, "description": 4000, "whatsNew": 4000,
}
PLAY_LIMITS = {"title": 30, "short-description": 80, "full-description": 4000}
PLAY_RELEASE_NOTES_LIMIT = 500
HTML_TAG = re.compile(r"</?(?:a|b|br|div|em|h[1-6]|i|img|li|ol|p|span|strong|u|ul)(?:\s[^<>]*)?/?>", re.I)


class Report:
    def __init__(self):
        self.errors, self.warnings = [], []
        self.catalogs = self.listings = 0

    def error(self, path, message):
        self.errors.append((path, message.replace("\n", " ⏎ ")))

    def warn(self, path, message):
        self.warnings.append((path, message.replace("\n", " ⏎ ")))

    def show(self):
        for title, kind, rows in (("直す", "error", self.errors), ("見ておく", "warning", self.warnings)):
            if rows:
                print("\n%s (%d)" % (title, len(rows)))
            for path, message in rows:
                print("  %s: %s" % (path, message))
                if os.environ.get("GITHUB_ACTIONS"):
                    print("::%s file=%s::%s" % (kind, path, message.replace("%", "%25").replace("\r", "")))
        print("\n掲載文 %d 個、カタログ %d 個を見た。直す所 %d、見ておく所 %d" % (
            self.listings, self.catalogs, len(self.errors), len(self.warnings)))


def check_listing(report, path, fields):
    report.listings += 1
    for field, limit in APP_STORE_LIMITS.items():
        text = fields.get(field) or ""
        if len(text) > limit:
            report.error(path, "%s が %d 字。上限は %d 字なので、%d 字減らす" % (field, len(text), limit, len(text) - limit))
    for field in ("description", "whatsNew"):
        tag = HTML_TAG.search(fields.get(field) or "")
        if tag:
            report.error(path, "%s に HTML のタグ %s がある。ストアでは使えない" % (field, tag[0]))
    words = [word.strip().lower() for word in (fields.get("keywords") or "").split(",") if word.strip()]
    repeated = sorted({word for word in words if words.count(word) > 1})
    if repeated:
        report.warn(path, "keywords に同じ言葉が 2 回ある: %s" % "、".join(repeated))
    if re.search(r",\s|\s,", fields.get("keywords") or ""):
        report.warn(path, "keywords のカンマの横に空白がある。100 字のうちに数えられる")


def incomplete(fields, others, author_locales):
    """作者の言語にはあるのに、この言語に無い項目。更新文は別に見る。"""
    expected = {key for code, other in others.items() if config.base_language(code) in author_locales
                for key, text in other.items() if text and key in APP_STORE_LIMITS and key != "whatsNew"}
    return sorted(key for key in expected if not fields.get(key))


def check_metadata(report, root, metadata_dir, author_locales, version=None):
    """App Store の掲載文。公開済みの古い版は変えられないので、ふつうはいちばん新しい版だけを見る。"""
    folder = os.path.join(root, metadata_dir)
    info = config.listings(os.path.join(folder, "app-info"))
    for locale, fields in info.items():
        path = "%s/app-info/%s.json" % (metadata_dir, locale)
        check_listing(report, path, fields)
        if incomplete(fields, info, author_locales):
            report.warn(path, "無い項目: %s" % "、".join(incomplete(fields, info, author_locales)))
    names = config.versions(folder)
    if version in names:
        names = names[:names.index(version) + 1]
    if not names:
        return
    latest = "%s/version/%s" % (metadata_dir, names[-1])
    current = config.listings(os.path.join(root, latest))
    previous = config.listings(os.path.join(folder, "version", names[-2])) if len(names) > 1 else {}
    for locale, fields in current.items():
        path = "%s/%s.json" % (latest, locale)
        check_listing(report, path, fields)
        if incomplete(fields, current, author_locales):
            report.warn(path, "無い項目: %s" % "、".join(incomplete(fields, current, author_locales)))
        if previous and not fields.get("whatsNew"):
            report.warn(path, "更新文 (whatsNew) が無い")
        elif fields.get("whatsNew") and fields["whatsNew"] == previous.get(locale, {}).get("whatsNew"):
            report.warn(path, "更新文が前の版 %s と同じまま" % names[-2])
    for locale in sorted(set(info) - set(current)):
        report.warn(latest, "%s の掲載文が無い (app-info にはある)" % locale)
    for locale in sorted(set(current) - set(info)):
        report.warn("%s/app-info" % metadata_dir, "%s の名前とサブタイトルが無い (%s にはある)" % (locale, names[-1]))

    def changed(locale, field):
        return locale in previous and current[locale].get(field) != previous[locale].get(field)

    for field in ("description", "keywords", "promotionalText"):
        authors = [locale for locale in current if config.base_language(locale) in author_locales and changed(locale, field)]
        behind = [locale for locale in current
                  if config.base_language(locale) not in author_locales and locale in previous and not changed(locale, field)]
        if authors and behind:
            report.warn(latest, "%s は %s だけ変わった。%s の訳が古いかもしれない" % (field, "・".join(authors), "・".join(behind)))


def check_play(report, root, files):
    for path in files:
        parts = path.split("/")
        if "play" not in parts or not path.endswith(".txt"):
            continue
        if "listings" in parts:
            limit = PLAY_LIMITS.get(parts[-1][:-4])
        elif "release-notes" in parts:
            limit = PLAY_RELEASE_NOTES_LIMIT
        else:
            continue
        report.listings += 1
        with open(os.path.join(root, path), encoding="utf-8") as handle:
            length = len(handle.read().strip())
        if limit and length > limit:
            report.error(path, "%d 字。上限は %d 字なので、%d 字減らす" % (length, limit, length - limit))


def at_revision(root, revision, path):
    done = subprocess.run(["git", "show", "%s:./%s" % (revision, path)], cwd=root, capture_output=True, encoding="utf-8")
    return json.loads(done.stdout) if done.returncode == 0 else None


def outdated(before, key, entry, author_locales):
    """原文の側 (作者が書く言葉) だけ変わって、訳が前のままの言語。"""
    old = (before or {}).get("strings", {}).get(key)
    if old is None:
        return []
    old_texts, new_texts = old.get("localizations", {}), entry.get("localizations", {})

    def changed(code):
        return catalog.values(old_texts.get(code, {})) != catalog.values(new_texts.get(code, {}))

    if not any(changed(code) for code in new_texts if code in author_locales):
        return []
    return sorted(code for code in new_texts if code not in author_locales and not changed(code))


def check_catalogs(report, root, paths, author_locales, base):
    """アプリの文言。1 つのアプリの中では、どのカタログも同じ言語がそろっているものとして見る。"""
    catalogs = {path: config.read_json(os.path.join(root, path)) for path in paths}
    report.catalogs += len(catalogs)
    wanted = set().union(*(catalog.languages(data) for data in catalogs.values())) if catalogs else set()
    for path, data in catalogs.items():
        source = data["sourceLanguage"]
        before = at_revision(root, base, path) if base else None
        missing, review, behind, plurals, stale = {}, {}, {}, {}, []
        # 原文が英語のアプリで、キーが日本語の文言は、英語の訳が無いと英語の画面に日本語が出る
        targets = sorted(wanted if config.base_language(source) == "en" else wanted - {source})
        for key, entry in data["strings"].items():
            if entry.get("extractionState") == "stale":
                stale.append(key)
            if not catalog.ships(path, key, entry, source):
                continue
            texts = entry.get("localizations", {})
            reference = catalog.reference(data, key, entry)
            for code in targets:
                if not catalog.is_translated(texts.get(code, {})):
                    if catalog.reads_as_is(reference, code):
                        continue
                    missing.setdefault(code, []).append(key)
                    continue
                if code not in author_locales and "needs_review" in catalog.states(texts[code]):
                    review.setdefault(code, []).append(key)
                for form in catalog.missing_plurals(texts[code], code):
                    plurals.setdefault((code, form), []).append(key)
                for problem in catalog.spec_problems(reference, texts[code], [text for other, text in texts.items() if other != code]):
                    report.error(path, "%s の差し込み記号が原文と合わない。%s" % (code, problem))
            for code in outdated(before, key, entry, author_locales):
                behind.setdefault(code, []).append(key)
        for code, keys in missing.items():
            report.error(path, "%s の訳が %d 件無い: %s" % (code, len(keys), examples(keys)))
        for code, keys in review.items():
            report.warn(path, "%s に確認待ちの印 (needs_review) が %d 件: %s" % (code, len(keys), examples(keys)))
        for code, keys in behind.items():
            report.warn(path, "%s の訳が古いかもしれない %d 件: %s" % (code, len(keys), examples(keys)))
        for (code, form), keys in plurals.items():
            report.warn(path, "%s の複数形に %s が無い %d 件: %s" % (code, form, len(keys), examples(keys)))
        if stale:
            report.warn(path, "コードから消えた文言が %d 件残っている: %s" % (len(stale), examples(stale)))


def check_frames(report, root, path):
    """ストア画像の見出し。足した言語の見出しを書き忘れると、見出しの無い画像ができる。"""
    data = config.read_json(os.path.join(root, path))
    for locale in data.get("locales", []):
        bare = [
            "%s/%s" % (group["name"], shot["file"])
            for group in data.get("sets", []) for shot in group.get("shots", [])
            for field in ("title", "subtitle")
            if isinstance(shot.get(field), dict)
            and not any(shot[field].get(k) for k in (locale, config.base_language(locale), "default"))
        ]
        if bare:
            report.error(path, "%s の見出しが無い: %s" % (locale, examples(bare)))


def examples(keys, limit=5):
    shown = "、".join("「%s」" % key.replace("\n", " ")[:40] for key in keys[:limit])
    return shown + (" ほか" if len(keys) > limit else "")


def owned(app, files):
    """このアプリのファイル。1 リポジトリに複数のアプリがあるときは paths で分ける。"""
    roots = app.get("paths")
    return files if not roots else [f for f in files if any(f.startswith(r.rstrip("/") + "/") for r in roots)]


def metadata_dirs(app, files):
    declared = [target["metadata"] for target in app.get("platforms", []) if "metadata" in target]
    if declared:
        return declared
    return sorted({m[1] for m in (re.match(r"(.*\bmetadata(?:/[^/]+)*?)/(?:app-info|version/[^/]+)/[^/]+\.json$", f) for f in files) if m})


def run(root, base=None):
    apps, files, report = config.load(root), config.tracked_files(root), Report()
    if base:
        config.check_revision(root, base)
    for app in apps:
        for folder in app.get("paths", []) + [t["metadata"] for t in app.get("platforms", []) if "metadata" in t]:
            if not os.path.isdir(os.path.join(root, folder)):
                raise config.Stop("store.json の %s にある %s が無い" % (app["name"], folder))
        mine = owned(app, files)
        authors = app.get("authorLocales", ["ja", "en"])
        for folder in metadata_dirs(app, mine):
            check_metadata(report, root, folder, authors)
        check_catalogs(report, root, [f for f in mine if f.endswith(".xcstrings")], authors, base)
        frames = app.get("frames", "scripts/store_frames.json")
        if frames in files:
            check_frames(report, root, frames)
    check_play(report, root, files)
    report.show()
    return 1 if report.errors else 0
