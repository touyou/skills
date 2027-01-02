# scripts/store.json

アプリのリポジトリに置く。パスはリポジトリの一番上から書く。`check` `export` `import` `next-version` は、1 リポジトリ 1 アプリなら無くても動く。

```jsonc
{
  "apps": [
    {
      "name": "Toreta",
      "appId": "6820005190",                 // push で使う
      "paths": ["ios/App"],                  // 1 リポジトリに複数のアプリがあるときだけ。このアプリの訳があるフォルダ
      "authorLocales": ["ja", "en"],         // 作者が自分で書く言語 (既定)。古い訳を探すとき、こちらを原文とみなす
      "appLocales": {"es-ES": "es-ES"},      // ストアの言語とアプリの中の言語の対応が既定と違うときだけ
      "frames": "scripts/store_frames.json", // store-screenshot-composer の設定 (既定)
      "platforms": [
        {
          "platform": "IOS",                 // IOS / MAC_OS / VISION_OS / TV_OS。ストアの版ごとに 1 つ
          "metadata": "metadata/ios",        // asc metadata pull の --dir と同じ形
          "screenshots": {                   // 端末の種類: 上げる画像の置き場所
            "IPHONE_69": "StoreImages/iphone/{locale}",
            "IPHONE_DUO": "StoreImages/duo/{locale}"
          }
        }
      ],
      "capture": { /* 下 */ }
    }
  ]
}
```

- `{locale}` はアプリの中の言語（`es`）、`{store_locale}` はストアの言語（`es-MX`）になる。既定の対応は「中国語とポルトガル語はそのまま、ほかは前半だけ」
- 端末の種類は `asc screenshots sizes --all` の名前から `APP_` を取ったもの
- 画像の置き場所は `../touyou.github.io/StoreImages/toreta/iphone/{locale}` のように、となりのリポジトリでもよい
- `_` で始まる画像（`_overview.png`）は上げない
- `push` は `.asc/` に、上げる画像の写しと、入れ替える前の画像を置く。`capture` は `.screenshot-runs/` にログを置く。どちらも `.gitignore` に入れる

## capture

```jsonc
"capture": {
  "project": "Toreta.xcodeproj",
  "scheme": "ToretaUITests",
  "test": "ToretaUITests/ScreenshotTests",        // 配列でもよい
  "locales": ["ja", "en", "ko"],
  "output": "Screenshots/{device}/{locale}",      // 既定
  "env": {"SCREENSHOT_LANGUAGE": "{locale}"},     // テストに渡す変数
  "localeEnv": {"en": {"ENGLISH": "1"}},          // その言語のときだけ渡す変数
  "files": {"77-3回書きかえた": "03-rewrite"},     // 撮る場面を選んで、名前を替えるとき。無ければ添付を全部
  "freshInstall": "dev.touyou.example",           // 撮る前にアプリを消すとき、そのバンドル ID
  "devices": {
    "iphone": {"simulator": "iPhone 18 Pro Max", "size": "1320x2868"},
    "duo-closed": {"simulator": "iPhone Duo", "fold": "closed", "size": "1398x2034"},
    "duo-open": {"simulator": "iPhone Duo", "fold": "open", "size": "2853x2007", "landscape": true,
                 "env": {"SCREENSHOT_DUO_OPEN": "1"}},
    "mac": {"destination": "platform=macOS,arch=arm64", "size": "2880x1800", "fitWindow": true}
  }
}
```

- `output` には `{device}` と `{locale}` の両方が要る
- 言語は `-testLanguage` / `-testRegion` でも渡すので、アプリの `Locale.current` が変わる。変数は、テストが自分で言語を選んでいるときだけ要る
- `simulator` は同じ名前のうち、いちばん新しい OS の物を使う。決めたいときは `"os": "27.2"`。ほかの作業と取り合わない複製を使うときは、環境変数 `STORE_UDID_<端末の名前>`（`duo-open` なら `STORE_UDID_DUO_OPEN`）で渡す
- `size` はカンマで並べられる。撮れた画像が違う大きさなら失敗にする
- `landscape` は開いた Duo の内側（縦長で返る）を横に回してそろえる。`fitWindow` は Mac のウィンドウを縮めて余白を足す
- `project` `scheme` `test` `files` は、端末の側に書くとその端末だけ変えられる（Apple Watch など）
