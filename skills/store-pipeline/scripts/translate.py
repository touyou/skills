"""翻訳の前後の機械仕事: 訳す文言の書き出し、返ってきた訳の検査と書き込み、次の版の掲載文の下ごしらえ。"""

from __future__ import annotations

import hashlib
import json
import os

import catalog
import check
import config

GLOSSARY = os.path.join("docs", "localization", "glossary.json")


def simple(localization):
    """訳す人に見せる形。文字列か、フレーズの配列か、複数形などの入れ子 (そのまま)。"""
    if not localization:
        return None
    if "stringSet" in localization:
        return localization["stringSet"].get("values", [])
    if "variations" in localization or "substitutions" in localization:
        return localization
    return localization.get("stringUnit", {}).get("value")


def originals(data, key, entry):
    """作者の言葉 (en / ja)。同じ文言がいくつものカタログにあっても 1 回だけ訳せるよう、ID はこの中身から作る。"""
    texts = {code: simple(entry.get("localizations", {}).get(code)) for code in ("en", "ja")}
    source = data["sourceLanguage"]
    key_is_source = source != "en" or catalog.reads_as_is({"stringUnit": {"value": key}}, "en")
    if texts.get(source, "") is None and key_is_source:
        texts[source] = key
    texts = {code: text for code, text in texts.items() if text}
    identity = json.dumps([key, texts], ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(identity.encode()).hexdigest()[:10], texts


def app_catalogs(root, app):
    files = check.owned(app, config.tracked_files(root))
    for path in files:
        if path.endswith(".xcstrings"):
            data = config.read_json(os.path.join(root, path))
            with open(os.path.join(root, path), encoding="utf-8") as handle:
                yield path, handle.read(), data


def export(root, app_name, language, since, out):
    """まだ訳の無い文言と、since のあとに原文だけ変わった文言を書き出す。"""
    if since:
        config.check_revision(root, since)
    app = config.pick(config.load(root), app_name)
    authors = app.get("authorLocales", ["ja", "en"])
    entries, known = {}, {}
    for path, _, data in app_catalogs(root, app):
        before = check.at_revision(root, since, path) if since else None
        for key, entry in data["strings"].items():
            if not catalog.ships(path, key, entry, data["sourceLanguage"]):
                continue
            if catalog.reads_as_is(catalog.reference(data, key, entry), language):
                continue
            identity, texts = originals(data, key, entry)
            current = entry.get("localizations", {}).get(language, {})
            behind = language in check.outdated(before, key, entry, authors)
            if catalog.is_translated(current) and not behind and "needs_review" not in catalog.states(current):
                known[identity] = simple(current)
                continue
            row = entries.setdefault(identity, {"id": identity, "key": key, **texts, "in": []})
            row["in"].append(path)
            if entry.get("comment"):
                row["comment"] = entry["comment"]
            if catalog.is_translated(current):
                row["current"] = simple(current)
    reused = {identity: known[identity] for identity in entries if identity in known}
    glossary_path = os.path.join(root, GLOSSARY)
    glossary = config.read_json(glossary_path) if os.path.exists(glossary_path) else {}
    # 途中まで訳したファイルに重ねて書き出しても、訳し終えた分は残す
    finished = config.read_json(out)["translations"] if os.path.exists(out) else {}
    finished = {identity: text for identity, text in finished.items() if identity in entries and identity not in reused}
    config.write_json(out, {
        "app": app["name"], "language": language,
        "glossary": {term: words[language] for term, words in glossary.items() if language in words},
        "entries": [row for identity, row in entries.items() if identity not in reused],
        "translations": {**reused, **finished},
    })
    print("%s: 訳すもの %d 件、ほかのカタログから写したもの %d 件" % (out, len(entries) - len(reused), len(reused)))
    return 0


def expand(value, state="machine_translated"):
    """訳す人の書いた形を、カタログの形にする。"""
    def unit(text):
        return {"stringUnit": {"state": state, "value": text}}

    if isinstance(value, str):
        return unit(value)
    if isinstance(value, list):
        return {"stringSet": {"state": state, "values": value}}
    if "variations" in value or "substitutions" in value:
        return value
    unknown = set(value) - {"plural", "device"}
    if unknown or not all(isinstance(cases, dict) and "other" in cases for cases in value.values()):
        raise config.Stop("plural か device に other を付けた形で書く: %s" % json.dumps(value, ensure_ascii=False))
    return {"variations": {
        kind: {case: unit(text) for case, text in sorted(cases.items())} for kind, cases in sorted(value.items())
    }}


def merge(root, app_name, path):
    """返ってきた訳を、全部のカタログに入れる。記号の食い違いが 1 つでもあれば、何も書かない。"""
    app = config.pick(config.load(root), app_name)
    done = config.read_json(path)
    language, translations = done["language"], done["translations"]
    expected = {row["id"] for row in done.get("entries", [])}
    problems = ["%s: 訳が無い「%s」" % (row["id"], row["key"]) for row in done.get("entries", []) if not translations.get(row["id"])]
    writes, used, count = [], set(), 0
    for file, original, data in app_catalogs(root, app):
        touched = 0
        for key, entry in data["strings"].items():
            identity, _ = originals(data, key, entry)
            if identity not in translations or not catalog.ships(file, key, entry, data["sourceLanguage"]):
                continue
            used.add(identity)
            value = expand(translations[identity])
            texts = entry.setdefault("localizations", {})
            if identity not in expected and catalog.is_translated(texts.get(language, {})):
                continue  # ほかのカタログから写した訳で、ここにもうある訳を置き換えない
            reference = catalog.reference(data, key, entry)
            if isinstance(translations[identity], list) != ("stringSet" in reference):
                problems.append("%s: 原文と形が違う (Siri のフレーズだけを配列で書く)「%s」" % (identity, key))
                continue
            if not catalog.is_translated(value):
                problems.append("%s: 空の訳がある「%s」" % (identity, key))
            problems += ["%s: %s" % (identity, p) for p in catalog.spec_problems(reference, value, [t for c, t in texts.items() if c != language])]
            if catalog.values(texts.get(language, {})) != catalog.values(value):
                texts[language] = value
                entry["localizations"] = dict(sorted(texts.items()))
                data["strings"][key] = dict(sorted(entry.items()))
                touched += 1
        if touched:
            writes.append((file, catalog.dump(data, original)))
            count += touched
    problems += ["%s: カタログに当たる文言が無い (書き出したあとに原文が変わった)" % i for i in sorted((expected | set(translations)) - used)]
    if problems:
        print("何も書いていない。先に直す (%d)" % len(problems))
        for line in dict.fromkeys(problems):
            print("  " + line)
        return 1
    for file, text in writes:
        with open(os.path.join(root, file), "w", encoding="utf-8") as handle:
            handle.write(text)
    print("%s を %d か所に入れた (カタログ %d 個)" % (language, count, len(writes)))
    return 0


def next_version(root, app_name, platform, version):
    """次の版の掲載文を、いまの版から写す。更新文だけは空けておき、check に書き忘れを見つけさせる。"""
    app = config.pick(config.load(root), app_name)
    folders = [t["metadata"] for t in app.get("platforms", []) if platform in (None, t["platform"])] \
        or check.metadata_dirs(app, config.tracked_files(root))
    if not folders:
        raise config.Stop("掲載文のフォルダ (metadata/) が見つからない")
    for folder in folders:
        home = os.path.join(root, folder)
        names = [n for n in config.versions(home) if config.version_key(n) < config.version_key(version)]
        if not names:
            raise config.Stop("%s に元になる版が無い。先に asc metadata pull で取り込む" % folder)
        written = 0
        for locale, fields in config.listings(os.path.join(home, "version", names[-1])).items():
            target = os.path.join(home, "version", version, locale + ".json")
            if not os.path.exists(target):
                config.write_json(target, {k: v for k, v in fields.items() if k != "whatsNew"})
                written += 1
        print("%s/version/%s: %s から %d 言語を写した。更新文 (whatsNew) を書く" % (folder, version, names[-1], written))
    return 0
