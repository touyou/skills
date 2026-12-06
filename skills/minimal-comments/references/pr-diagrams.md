# PR に置く図の選び方とひな形

変更の形に合わせて図の種類を選ぶ。どれにも当てはまらないときは、変わった所が一目で分かる形を選び、無理に 1 種類へ寄せない。

| 変更の形 | 図 | 見せること |
|---|---|---|
| 呼び順・経路が変わる（API、認証、Intent → アプリ → サーバ） | `sequenceDiagram` | 誰が誰をどの順で呼ぶか。変わった矢印 |
| 分岐・判定が変わる（ゲート、rate limit、エラー処理） | `flowchart` | 条件と行き先。新しく増えた / 消えた分岐 |
| 状態が変わる（購入、同期、画面の状態） | `stateDiagram-v2` | 状態と遷移。増えた遷移と、入れなくなった状態 |
| 構造・依存の向きが変わる（モジュール追加、責務の移動） | `flowchart`（変更前 / 変更後の 2 つの `subgraph`） | 箱と矢印の向き |
| 保存データの形が変わる（マイグレーション、キャッシュ） | `erDiagram` か `flowchart` | 増えた / 消えた欄、古いデータがどう読まれるか |
| 複数の経路への影響（Web / iOS / Android / MCP） | `sequenceDiagram`（経路ごとの participant）+ 補足の Markdown の表 | 図で呼び順、表で経路ごとの前後の振る舞い |

## ひな形

### 経路が変わる

```mermaid
sequenceDiagram
    participant App as iOS アプリ
    participant API as /api/generate
    participant Gate as nativeVerificationGate
    App->>API: POST（App Attest の assertion 付き）
    API->>Gate: verify(assertion)
    Gate-->>API: ok / reject
    Note over Gate: 変更: 失敗時に Turnstile へ回さず 401
    API-->>App: 200 / 401
```

### 分岐が変わる

```mermaid
flowchart TD
    A["requestQuota(user)"] --> B{"サインイン済み?"}
    B -- はい --> C["日次クォータ 20"]
    B -- いいえ --> D{"端末検証を通過?"}
    D -- はい --> E["日次クォータ 5"]
    D -- いいえ --> F["429"]
    class D,E changed
    classDef changed fill:#fde68a,stroke:#b45309
```

### 構造が変わる

```mermaid
flowchart LR
    subgraph before["変更前"]
        V1["SettingsView"] --> S1["PurchaseService"]
        W1["Widget"] --> S1
    end
    subgraph after["変更後"]
        V2["SettingsView"] --> K["PurchaseKit"]
        W2["Widget"] --> C["SharedSnapshot"]
        K --> C
    end
    class K,C changed
    classDef changed fill:#fde68a,stroke:#b45309
```

## 崩れやすい書き方

- **ラベルに括弧・記号・日本語を入れるときは `A["..."]` と引用符で囲む**。囲まないと `(` `)` `:` などで構文が壊れ、GitHub では図の代わりにエラーが出る
- `class` 指定は、その図に出てくるノードの id にだけ付ける。存在しない id を指すと図ごと描かれないことがある
- `end` は小文字だけでノード名にしない（`subgraph` の終わりと解釈される）。`End` や `"end"` にする
- ノードは 15 個までを目安にする。超えるなら変わった所の外側を削るか、図を 2 枚に分ける
- PR を作ったら、本文のプレビューで図が描かれているかを見る。描かれていなければ直してから持ち主に渡す
