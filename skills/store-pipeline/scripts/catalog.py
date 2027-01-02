"""String Catalog (.xcstrings) の読み書きと、差し込み記号の比較。"""

from __future__ import annotations

import json
import re

SPEC = re.compile(
    r"%%"
    r"|%(?:(?P<ref_pos>\d+)\$)?#@(?P<ref>\w+)@"
    r"|%(?:(?P<pos>\d+)\$)?[-+#0]*\d*(?P<type>(?:\.\d+)?(?:hh|h|ll|l|q|L|z|t|j)?[@diuxXofFeEgGcs])"
    r"|(?P<name>\$\{\w+\})"
)


def specs(text, substitutions=None):
    """差し込み記号の集合。位置つきにそろえるので、語順を入れ替えた訳も同じとみなす。"""
    found, position = set(), 0
    for match in SPEC.finditer(text):
        if match["name"]:
            found.add(match["name"])
        elif match["ref"]:
            rule = (substitutions or {}).get(match["ref"])
            if rule is None:
                found.add("%%#@%s@ (定義が無い)" % match["ref"])
                continue
            position += 1
            index = rule.get("argNum") or int(match["ref_pos"] or position)
            found.add((index, rule.get("formatSpecifier", "lld")))
        elif match["type"]:
            # 「100%free」のような、数のうしろのただの % は記号ではない
            if len(match["type"]) == 1 and match["type"] != "@" and not match["pos"] and text[:match.start()][-1:].isdigit():
                continue
            if not match["pos"]:
                position += 1
            found.add((int(match["pos"] or position), match["type"]))
    return found


# 1 つ、2 つなどは数を書かない言い方ができる。few や many は幅のある数なので、書かないと何個か分からない
NUMBERLESS_PLURALS = {"zero", "one", "two"}
# other のほかに、ふつうの数で使う形。無いと other で出て、文法が合わない (CLDR の複数形の規則)
NEEDED_PLURALS = {
    "pl": {"few", "many"}, "ru": {"few", "many"}, "uk": {"few", "many"}, "cs": {"few"}, "sk": {"few"},
    "hr": {"few"}, "ro": {"few"}, "sl": {"two", "few"}, "lt": {"few"}, "ar": {"zero", "two", "few", "many"},
}


def missing_plurals(localization, language):
    """複数形を書いているのに、その言語で要る形が足りない。"""
    needed = NEEDED_PLURALS.get(language.split("-")[0], set())
    groups = [localization] + list(localization.get("substitutions", {}).values())
    return sorted(set().union(*(
        needed - set(group["variations"]["plural"]) for group in groups if "plural" in group.get("variations", {})
    )))


def show_specs(found):
    return " ".join(sorted(s if isinstance(s, str) else "%%%d$%s" % s for s in found)) or "なし"


def units(localization):
    """(複数形の区分か None, stringUnit) を、複数形・端末別の入れ子もたどって返す。"""
    if "stringUnit" in localization:
        yield None, localization["stringUnit"]
    for kind, cases in localization.get("variations", {}).items():
        for case, child in cases.items():
            for inner, unit in units(child):
                yield (case if kind == "plural" else inner), unit


def values(localization):
    """値だけを平らに並べる。Siri のフレーズ (stringSet) も含む。"""
    if "stringSet" in localization:
        return list(localization["stringSet"].get("values", []))
    found = [unit.get("value", "") for _, unit in units(localization)]
    for rule in localization.get("substitutions", {}).values():
        found += [unit.get("value", "") for _, unit in units(rule)]
    return found


def states(localization):
    if "stringSet" in localization:
        return [localization["stringSet"].get("state", "")]
    found = [unit.get("state", "") for _, unit in units(localization)]
    for rule in localization.get("substitutions", {}).values():
        found += [unit.get("state", "") for _, unit in units(rule)]
    return found


def is_translated(localization):
    texts = values(localization)
    return bool(texts) and all(texts) and "new" not in states(localization)


def reads_as_is(source, code):
    """訳が無くても困らない文言: 記号や数だけのものと、英語で見るときの、もともと英語の文言。"""
    words = "".join(SPEC.sub(" ", text) for text in values(source))
    if not re.search(r"[^\W\d_]", words):
        return True
    return code.split("-")[0] == "en" and all(ch.isascii() or not ch.isalpha() for ch in words)


def reference(catalog, key, entry):
    """訳と比べる相手。原文の言語に値があればそれ、無ければキーそのもの。"""
    source = entry.get("localizations", {}).get(catalog["sourceLanguage"])
    if source and any(values(source)):
        return source
    return {"stringUnit": {"state": "translated", "value": key}}


def phrase_specs(localization):
    return {frozenset(specs(v)) for v in values(localization)}


def spec_problems(source, translated, other_languages=()):
    """差し込み記号の食い違いを文章で返す。

    複数形の「1 つ」などでの不足は数えない。
    """
    if "stringSet" in translated:
        allowed = phrase_specs(source)
        for other in other_languages:
            allowed |= phrase_specs(other)
        problems = []
        for phrase in values(translated):
            if "${applicationName}" not in phrase:
                problems.append("アプリ名が入っていない: %s" % phrase)
            elif frozenset(specs(phrase)) not in allowed:
                problems.append("原文に無い組み合わせの記号: %s" % phrase)
        return problems

    subs = source.get("substitutions")
    texts = source["stringSet"]["values"][:1] if "stringSet" in source else [u.get("value", "") for _, u in units(source)]
    wanted = max((specs(text, subs) for text in texts), key=len, default=set())
    problems = []
    for plural, unit in units(translated):
        text = unit.get("value", "")
        if not text:
            continue
        got = specs(text, translated.get("substitutions"))
        extra, lacking = got - wanted, wanted - got
        if plural in NUMBERLESS_PLURALS:
            lacking = set()
        if extra or lacking:
            problems.append("原文 [%s] / 訳 [%s]: %s" % (show_specs(wanted), show_specs(got), text))
    for name, rule in translated.get("substitutions", {}).items():
        for plural, unit in units(rule):
            if plural == "other" and "%arg" not in unit.get("value", ""):
                problems.append("%s の other に %%arg が無い: %s" % (name, unit.get("value", "")))
    return problems


def ships(path, key, entry, source):
    """訳す対象か。訳さないと決めた物、空白、値の無い Info.plist の項目、コードから消えた物は外す。"""
    if entry.get("shouldTranslate") is False or not key.strip() or entry.get("extractionState") == "stale":
        return False
    if path.endswith("InfoPlist.xcstrings"):
        localization = entry.get("localizations", {}).get(source)
        return localization is None or any(values(localization))
    return True


def languages(catalog):
    return {catalog["sourceLanguage"]} | {
        code for entry in catalog["strings"].values() for code in entry.get("localizations", {})
    }


def dump(catalog, original):
    """Xcode が書いた形に合わせて書き出す。元のファイルとの差分が、変えた所だけになる。"""
    separator = " : " if '"sourceLanguage" : ' in original else ": "
    text = json.dumps(catalog, ensure_ascii=False, indent=2, separators=(",", separator))
    if re.search(r"\{\n\n\s*\}", original):
        text = re.sub(r"^(\s*)(.*) : \{\}(,?)$", lambda m: "%s%s : {\n\n%s}%s" % (m[1], m[2], m[1], m[3]), text, flags=re.M)
    return text + ("\n" if original.endswith("\n") else "")
