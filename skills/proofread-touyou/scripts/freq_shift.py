#!/usr/bin/env python3
"""AI 以前と AI 共作の文章で頻度が変わった言い回しを候補として出す。

  freq_shift.py --before 'old/*.md' --after 'new/*.md' [--draft d.md] [--word 語 ...]

--before / --after は複数回指定できる。標準ライブラリだけで動く。
出力は候補の一覧で、AI 臭かどうかの判定ではない。
"""
import argparse
import glob
import math
import re
import sys
from collections import Counter

KANA = re.compile(r"[ぁ-ん]")
CLAUSE = re.compile(r"[ぁ-んァ-ヶー一-龥々]+")


def prose(path):
    """コード・表・URL・frontmatter・HTML コメントを除いた地の文。"""
    with open(path, encoding="utf-8") as f:
        t = f.read()
    t = re.sub(r"\A---\n.*?\n---\n", "", t, flags=re.S)
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    t = re.sub(r"^[ \t]*(```|~~~).*?^[ \t]*\1[^\n]*$", "", t, flags=re.S | re.M)
    t = re.sub(r"`[^`\n]*`", " ", t)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)
    t = re.sub(r"\]\([^)]*\)", "]", t)
    t = re.sub(r"https?://\S+", " ", t)
    t = re.sub(r"^\s*\|.*$", "", t, flags=re.M)
    return t.replace("**", "")


def drop_headings(text, words):
    """見出しに words を含む節（更新履歴など）を、同じ深さの次の見出しまで除く。"""
    out, skip = [], 0
    for line in text.split("\n"):
        m = re.match(r"(#+)\s+(.*)", line)
        if m and (not skip or len(m[1]) <= skip):
            skip = len(m[1]) if any(w in m[2] for w in words) else 0
        if not skip:
            out.append(line)
    return "\n".join(out)


def mask_shared(texts, n=20, docs=3):
    """複数の記事に同じ形で入る定型文（連載の案内など）を除く。"""
    df = Counter()
    for t in texts:
        df.update({t[i:i + n] for i in range(len(t) - n + 1)})
    out = []
    for t in texts:
        chars = list(t)
        for i in range(len(t) - n + 1):
            if df[t[i:i + n]] >= docs:
                chars[i:i + n] = " " * n
        out.append("".join(chars))
    return out


def overlap(a, b):
    """同じ言い回しの切れ端とみなすか。"""
    n = max(2, min(len(a), len(b)) - 2)
    return any(a[i:i + n] in b for i in range(len(a) - n + 1))


def grams(text, lo, hi):
    c = Counter()
    for m in CLAUSE.finditer(text):
        s = m.group()
        for n in range(lo, hi + 1):
            for i in range(len(s) - n + 1):
                g = s[i:i + n]
                # 題材の名詞（カタカナ・漢字だけの語）を避け、言い回しを残す
                if KANA.search(g) and not re.search(r"[ァ-ヶー]", g):
                    c[g] += 1
    return c


class Corpus:
    def __init__(self, patterns, lo, hi, exclude=(), skip=()):
        self.paths = sorted({p for pat in patterns for p in glob.glob(pat)}
                            - {p for pat in exclude for p in glob.glob(pat)})
        if not self.paths:
            sys.exit("該当するファイルがありません: " + ", ".join(patterns))
        self.texts = mask_shared([drop_headings(prose(p), skip) for p in self.paths])
        self.chars = sum(len(re.sub(r"\s", "", t)) for t in self.texts)
        if not self.chars:
            sys.exit("地の文がありません: " + ", ".join(patterns))
        self.tf, self.df = Counter(), Counter()
        for t in self.texts:
            g = grams(t, lo, hi)
            self.tf.update(g)
            self.df.update(g.keys())

    def rate(self, n):
        return n * 1000 / self.chars


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--before", action="append", required=True)
    p.add_argument("--after", action="append", required=True)
    p.add_argument("--exclude", action="append", default=[], help="before / after から外すファイル")
    p.add_argument("--skip-heading", action="append", default=["更新履歴"],
                   help="見出しにこの語を含む節を数えない")
    p.add_argument("--draft", help="この文章に出てくる候補だけに絞る")
    p.add_argument("--word", action="append", default=[], help="この語の頻度を並べて出す")
    p.add_argument("--min-docs", type=int, default=4, help="after 側で何記事以上に出るか")
    p.add_argument("--min-ratio", type=float, default=3.0)
    p.add_argument("--top", type=int, default=40)
    a = p.parse_args()
    lo, hi = 3, 6
    b, f = (Corpus(x, lo, hi, a.exclude, a.skip_heading) for x in (a.before, a.after))
    print(f"before: {len(b.paths)} 記事 {b.chars} 字 / after: {len(f.paths)} 記事 {f.chars} 字")
    draft = None
    if a.draft:
        draft = Corpus([glob.escape(a.draft)], lo, hi, (), a.skip_heading)

    if a.word:
        print("\n語\tbefore/千字\tafter/千字" + ("\tdraft/千字" if draft else ""))
        for w in a.word:
            rs = [c.rate(sum(t.count(w) for t in c.texts)) for c in (b, f, draft) if c]
            print(w + "".join(f"\t{r:.3f}" for r in rs))
        return

    rows = []
    for g, n in f.tf.items():
        if f.df[g] < a.min_docs or (draft and not draft.tf[g]):
            continue
        ratio = ((n + .5) / f.chars) / ((b.tf[g] + .5) / b.chars)
        # 記事の割合でも増えていること（1 記事での連発を除く）
        if ratio >= a.min_ratio and f.df[g] / len(f.paths) > b.df[g] / len(b.paths):
            rows.append((math.log(ratio) * f.df[g], g, n, ratio))
    rows.sort(key=lambda r: (-r[0], -len(r[1]), r[1]))
    kept = []
    for r in rows:
        if len(kept) >= a.top:
            break
        if not any(overlap(r[1], k[1]) for k in kept):
            kept.append(r)
    print("\n言い回し\tbefore/千字\tafter/千字\t倍率\tafter の記事数" + ("\tdraft の回数" if draft else ""))
    for _, g, n, ratio in kept:
        print(f"{g}\t{b.rate(b.tf[g]):.3f}\t{f.rate(n):.3f}\t{ratio:.1f}\t{f.df[g]}"
              + (f"\t{draft.tf[g]}" if draft else ""))


if __name__ == "__main__":
    main()
