---
name: store-pipeline
description: App Store の掲載文、アプリの訳、スクリーンショットの決まった作業をスクリプトで回す。字数・訳し漏れ・差し込み記号の確認（CI でも動く）、訳す文言の書き出しと書き戻し、言語ごとの撮影、App Store Connect との差分と反映。「新しい言葉を足したい」「ローカライズして」「更新文を全部の言語に入れて」「スクショを全言語で撮り直して」「掲載文をストアに反映して」「訳し漏れが無いか見て」に使う。
license: MIT
metadata:
  author: touyou
  version: "0.1.1"
---

# store-pipeline

アプリと言語が増えても、手間が掛け算で増えないようにする。数えれば分かること、写すだけのことはスクリプトがやり、モデルは翻訳、読み直し、言葉を足す順番、画面の違和感を見るところに時間を使う。

アプリのリポジトリの中で `python3 <このスキル>/scripts/store.py <作業>` を呼ぶ。標準ライブラリだけで動く。スクリプトはアプリにコピーせず、アプリごとの違いは `scripts/store.json` に書く（[references/config.md](references/config.md)。`check` は無くても動く）。

## だれが何をするか

| 作業 | 機械 | モデル・人 |
|---|---|---|
| 足す言葉を決める | 国別の数字を言葉ごとにまとめる（dev-tasks の `metrics/locale_candidates.py`） | 文の長さやアプリの中身と合わせて順番を決める |
| 訳す | `export` で訳す文言だけを出し、`import` で検査して入れる。記号と複数形の抜けもここで止まる | 訳す、別のモデルが読み直す（[references/translate.md](references/translate.md)） |
| 確かめる | `check`。PR では CI が回す | 「見ておく」に出た物を直すか決める |
| 掲載文を用意する | `next-version` で前の版から写す | 更新文を書く、訳す |
| 撮る | `capture` で言語 × 端末を撮り、並べた画像も作る | 切れ、重なり、訳し残しを目で見る |
| ストア画像 | `store-screenshot-composer` の `compose.py` | 見出しを書く |
| ストアに入れる | `push` が差分を見せ、`--write` で入れて読み直す | 差分を見て、入れてよいか決める |

## 新しい言葉を足す

1. `store.py export ko --out /tmp/ko.json`。ほかのカタログに同じ文言の訳があれば写してあり、`entries` には訳す物だけが残る
2. [references/translate.md](references/translate.md) に沿って訳し、`translations` に `{"id": "訳"}` を足す。別のモデルに読み直してもらう
3. `store.py import /tmp/ko.json`。記号の食い違いや抜けが 1 つでもあれば何も書かずに全部並べるので、直してもう一度
4. 掲載文は `metadata/<OS>/app-info/<言語>.json` と `version/<次の版>/<言語>.json` に置く。`scripts/store_frames.json` の `locales` と見出しにも足す
5. `store.py check`
6. Mac で `store.py capture --locale ko`。`.screenshot-runs/overview-<端末>.png` で、となりの言語と見比べる

チップや課金の表示名は App Store Connect の側にあり、ここには出てこない。

## 版を上げる

1. `store.py next-version 1.5.0`。掲載文が全部の言語で写り、更新文だけが空く
2. 更新文を書いて訳す。英語の用語は直訳せず、利用者がふだん使う呼び名で書く（「今回の版」ではなく「今回のバージョン」）。説明文やキーワードも変えたら、ほかの言語も
3. アプリの原文も変わっているので `store.py export <言語> --since <前の版のコミット>` を言語ごとに。原文だけ変わって訳が前のままの物も、いまの訳（`current`）と一緒に出る
4. `store.py check --base <前の版のコミット>`

## ストアに入れる（Mac）

版はストアの側に先に要る（`asc versions create`）。

1. `store.py push 1.5.0 --platform IOS`。掲載文の変わる行の全部、入れ替わる画像、画像や掲載文の無い言語が出る。ここでは何も書き込まない
2. 差分を見せて、本人の返事をもらう。公開中のページに出る文なので、機械が通しても人が決める
3. 最後に出た番号を付けて `--write <番号>`。見たあとに文、画像、ストアの中身のどれかが変わっていれば番号が合わずに止まる。入れたあとに読み直し、元の画像は `.asc/backup/` に残す

- 新しい言葉は、掲載文ができてからでないと画像を受け付けない。1 回目で掲載文、もう 1 回で画像が入る
- 審査中の版があるとアプリ情報が 2 つあり、asc が選べないと `--app-info` を求める。`asc apps info list --app <ID>` で編集中のほうの ID を渡す
- 審査への提出は入れていない。掲載を直すことと審査に出すことは、決める人も時期も別だから
- リポジトリの文が正本。ストアの画面で直した文は、差分に「変える」と出る。残したいなら先に `asc metadata pull` で取り込む

## CI

`check` は PR で回す。別のリポジトリにあるこのスキルを、そのまま呼べる。

```yaml
      - uses: actions/checkout@v5
        with:
          fetch-depth: 2
      - uses: touyou/skills/skills/store-pipeline@main
        with:
          base: ${{ github.event_name == 'pull_request' && 'HEAD^1' || '' }}
```

「直す」があると失敗する: 字数の超過、訳の抜け、差し込み記号の食い違い（実行時に落ちたり、数が消えたりする）、キーが日本語なのに英語の訳が無い文言、Siri のフレーズにアプリ名が無い、ストア画像の見出しの抜け、HTML のタグ。
「見ておく」は失敗にしない: 更新文や項目の抜け、原文だけ変わった訳、足りない複数形、コードから消えた文言。途中の PR では普通に起きるため。

## 落とし穴

- **キーワードの上限は 100 文字で数える**。Apple の説明は「100 bytes」と書いているが、100 バイトを超える日本語のキーワードが通って公開されている（Intento の ja は 59 字・147 バイト。2027-01 に確認）。asc も文字で数える
- **撮影は UI テストが画像を `XCTAttachment` に名前を付けて残していることが前提**。作り方は apple-app-setup の `references/screenshot-capture.md`
- **iPhone Duo の開閉はコマンドから変えられない**。`capture` は今の状態の分だけ撮って残りを知らせるので、DeviceHub で切り替えて続きを撮る
- **Vision Pro は UI テストから撮れない**。アプリごとの撮影スクリプトを使う
- **訳を入れてもビルドで確かめる**。アプリの中の `.lproj` に新しい言語があるかは、クリーンビルドで見る

## 依存

- `check` `export` `import` `next-version`: Python 3.9 以上と Git
- `capture`: Xcode。並べた画像を作るときだけ Pillow
- `push`: [asc](https://github.com/rorkai/App-Store-Connect-CLI) と、そのサインイン
