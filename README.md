# skills

touyou 個人の Agent Skills 集。**Claude Code** と **OpenAI Codex** の両方で同じスキル群を利用できる。

## インストール

### Claude Code

```sh
/plugin marketplace add touyou/skills
/plugin install writing-pack@touyou-skills    # 日本語ライティング系
/plugin install quality-pack@touyou-skills    # コード品質計測系
/plugin install dev-flow-pack@touyou-skills   # PR・チケット・bot 自動化系
/plugin install a11y-pack@touyou-skills       # Apple プラットフォームのアクセシビリティ対応
/plugin install meta-pack@touyou-skills       # このリポジトリ自体の運用・拡充支援
/plugin install store-pack@touyou-skills      # ストア画像（スクショに見出し・背景・枠）
/plugin install security-pack@touyou-skills   # 定期の脆弱性チェックを環境に合わせて設定
/plugin install perf-pack@touyou-skills       # 計測にもとづく性能改善のループ
/plugin install apple-app-pack@touyou-skills  # Apple プラットフォームのアプリの立ち上げ・macOS への移植
/plugin install design-pack@touyou-skills     # 画面の設計・レビュー（レイアウトで説明する）
```

プラグインは目的別に分かれているので、必要なものだけ入れて OK。

### OpenAI Codex

```sh
codex plugin marketplace add touyou/skills
# その後、Codex の `/plugins` から `touyou-skills` をインストール
```

Codex 側はプラグインを 1 つ (`touyou-skills`) に集約してあり、配下の全スキルが一括で有効になる。

## プラグイン / スキル一覧

| Claude Plugin | Codex Plugin | Skill | 用途 |
| --- | --- | --- | --- |
| `writing-pack` | `touyou-skills` | [`proofread-touyou`](./skills/proofread-touyou/SKILL.md) | touyou が書いた日本語の文章を AI 臭を残さずに校正する |
| `writing-pack` | `touyou-skills` | [`write-touyou`](./skills/write-touyou/SKILL.md) | touyou 名義で日本語の文章を新しく書く (生成・執筆・下書き)。本人の肉声で書き AI 臭を避ける |
| `quality-pack` | `touyou-skills` | [`code-quality-scorer`](./skills/code-quality-scorer/SKILL.md) | コード品質をコミット単位で採点し、2 ref の比較と履歴のトレンドを作る。ツール指標 / LLM 判定 / UI ロジック量を分けて報告。TS Web / Dart Flutter / Swift iOS に対応、Kotlin Android は skeleton |
| `dev-flow-pack` | `touyou-skills` | [`ai-bot-pr-review`](./skills/ai-bot-pr-review/SKILL.md) | AI bot (Codex / Copilot / CodeRabbit / Devin / Dependabot 系) が自動生成した PR を一括レビューして マージ・クローズ・保留を判定し、依頼で許可された操作を実行 |
| `dev-flow-pack` | `touyou-skills` | [`pr-review-loop`](./skills/pr-review-loop/SKILL.md) | PR にレビュー → 修正 → 再レビューを「指摘がなくなるまで」繰り返す。自分の PR=auto-fix / 他人=comment-only に自動切替 |
| `dev-flow-pack` | `touyou-skills` | [`review-followup`](./skills/review-followup/SKILL.md) | 過去に自分がレビューコメントを付けた PR を横断スキャンし、対応をコミット diff で裏取りしてから approve する |
| `dev-flow-pack` | `touyou-skills` | [`parallel-review-harness`](./skills/parallel-review-harness/SKILL.md) | 任意のレビュー観点を N 個の独立レビューアに割り当てて並列レビュー。実行環境を自己診断して二系統クロス / 単系統並列 / 逐次マルチパスに自動フォールバック |
| `dev-flow-pack` | `touyou-skills` | [`ticket-implementation`](./skills/ticket-implementation/SKILL.md) | Notion / Linear / GitHub Issue / Plain text のチケットから実装 → テスト → PR 作成まで一気通貫 |
| `dev-flow-pack` | `touyou-skills` | [`fresh-session-e2e`](./skills/fresh-session-e2e/SKILL.md) | 配布物の初回導入を、空ディレクトリ + 会話を継承しない別プロセス + 固定プロンプトで検証する。スキルやルール文書は、文書だけで完遂できるかの使い勝手テストも行う |
| `dev-flow-pack` | `touyou-skills` | [`minimal-comments`](./skills/minimal-comments/SKILL.md) | コードにはなるべくコメントを書かず、名前・型・構造・テストで読ませる。持ち主が自分でレビューすべき PR を判定し、その PR の本文に変更の仕組みを Mermaid で図解する |
| `a11y-pack` | `touyou-skills` | [`apple-accessibility`](./skills/apple-accessibility/SKILL.md) | SwiftUI / UIKit のアクセシビリティ実装・レビュー。HIG の Vision / Mobility / Cognitive / Hearing / Speech チェックリストと実装パターン集 |
| `meta-pack` | `touyou-skills` | [`harness-intake`](./skills/harness-intake/SKILL.md) | 実プロジェクトで磨いた AI エージェントハーネスの汎用パターンを、touyou/skills への GitHub Issue として起票する |
| `meta-pack` | `touyou-skills` | [`retrospective`](./skills/retrospective/SKILL.md) | セッション失敗と PR 指摘の「繰り返し」と、やりすぎを生むルールを掘り起こし、型・lint・CI・テスト / AGENTS.md / スキル / memory に足す・直す・外す候補として提示する |
| `store-pack` | `touyou-skills` | [`store-screenshot-composer`](./skills/store-screenshot-composer/SKILL.md) | 撮影済みのスクショに見出し・背景・端末の枠・拡大カードを付けて、App Store / Google Play 用の画像を JSON 設定から全ロケール・全サイズ一括で作る |
| `store-pack` | `touyou-skills` | [`store-pipeline`](./skills/store-pipeline/SKILL.md) | 掲載文の字数・訳し漏れ・差し込み記号の確認（CI からも呼べる）、訳す文言の書き出しと書き戻し、全言語の撮影、App Store Connect との差分と反映。言語やアプリが増えて、同じ確認や作業をくり返すようになったときに使う |
| `security-pack` | `touyou-skills` | [`security-watch-setup`](./skills/security-watch-setup/SKILL.md) | 自分の PC と手元のリポジトリに対する定期の脆弱性チェックを、エージェント・OS・シェル・PR を出してよい範囲に合わせて組み立て、定期タスク / launchd / cron などに登録する |
| `perf-pack` | `touyou-skills` | [`autonomous-perf-loop`](./skills/autonomous-perf-loop/SKILL.md) | 性能改善を「点数を決める → 1 つだけ変える → 計測 → 採用か差し戻し」のループで長時間まわす。整合性チェックに落ちたら 0 点、計測は本番以外、採用前にセキュリティだけのレビュー |
| `apple-app-pack` | `touyou-skills` | [`apple-app-setup`](./skills/apple-app-setup/SKILL.md) | 新しい Apple プラットフォームのアプリを App Intents 中心設計で立ち上げる。構想の聞き取り、App Intents の設計、ひな形の書き出し、エージェント向けの規約、検証と配信の段取りまで |
| `apple-app-pack` | `touyou-skills` | [`ios-to-macos-port`](./skills/ios-to-macos-port/SKILL.md) | 既にある iOS の SwiftUI アプリを、ネイティブの macOS アプリとしても出せるようにする。共通コードの分け方、タッチ前提の画面をマウス・キーボード・複数ウィンドウに直す決め方、症状から引ける落とし穴、iOS を変えていないことの確かめ方 |
| `design-pack` | `touyou-skills` | [`layout-first-ui`](./skills/layout-first-ui/SKILL.md) | 画面を作る・直す・レビューするときに、説明文ではなく並び・見出し・件数・状態の印で伝えるデザインルールを当てる。4 原則の実装の形と兆候、画面の言葉（用語・見出し・ボタン名）、読み込みと状態の見せ方、面の塗り分けと色の意味、改善点にするか好みに回すかの条件、装飾（影・色）を残すか外すかの条件、避けたい形とその理由、機械 → 4 原則 → 実画面の確かめ方、作り直すときの進め方 |

各スキルは [Agent Skills 仕様](https://docs.claude.com/en/docs/agents-and-tools/agent-skills/overview) に準拠した `SKILL.md` を持つ。呼び出しの言い回しは各 `SKILL.md` の description に、手順と判断基準は本文にある。

## スキルの選び方と設定

- 最小限の文章校正は `proofread-touyou`、新規執筆・大幅なリライトは `write-touyou`。
- 新規 PR レビューと修正は `pr-review-loop`、過去の指摘への対応確認は `review-followup`、bot PR の一括判定は `ai-bot-pr-review`。
- 複数視点の独立レビューは `parallel-review-harness`、数値の採点・比較は `code-quality-scorer`。
- Apple のアプリを新しく作るのは `apple-app-setup`、既にある iOS アプリに macOS 版を足す・移したあとの Mac 版を見直すのは `ios-to-macos-port`。
- コードを書く・PR を作るときのコメントの既定と、本人レビュー向け PR の判定・図解は `minimal-comments`。

PR・チケット系の既存 `.claude/<skill>.local.md` は Claude Code / Codex 共通で使う。設定の完全版は各スキルの `references/configuration.md`、実行判断は `SKILL.md` を正本とする。投稿・push・マージ等はユーザーの依頼で許可された範囲に従い、設定例だけで権限を広げない。

## 開発・運用ルール

開発手順、ディレクトリ構造の詳細、新しいスキルを追加するときの手順、プラグイン切り分けの方針などは [`AGENTS.md`](./AGENTS.md) を参照 (Claude Code は `CLAUDE.md` 経由で同じファイルを読む)。
