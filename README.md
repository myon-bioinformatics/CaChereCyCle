# ♻️ CaChereCyCle

<p align="center">
  <img src="https://myon-bioinformatics.github.io/CaChereCyCle/icon.png" alt="CaChereCyCle icon" width="160" />
</p>

[Icon](https://myon-bioinformatics.github.io/CaChereCyCle/icon.png) · [Favicon](https://myon-bioinformatics.github.io/CaChereCyCle/favicon.png) · 🌐 [Portfolio](https://myon-bioinformatics.github.io/)

📘 [利用ガイド / Usage guide](https://myon-bioinformatics.github.io/CaChereCyCle/) (GitHub Pages)

One JSONL store for small assets (icons, favicons, diagrams) kept as Base64 — standard library only.
小さな資産を Base64 で 1 か所に集約し、一次ファイルは入れたら片付け、使う分だけ手元に戻す。

## 📜 カスタム復活の呪文の文字集合（実験用）

PSWB #338の新しい可逆なSPA1文字変換向けに、公開可能な
[ひらがな・カタカナ・漢字・単独絵文字の順序付きプロフィール](profiles/spell-mixed-v1.json)
を用意しました。**CCCCが担当するのは共有文字集合の保存・復元のみ**で、
符号化と復号はPSWB、圧縮効率比較はTalkCompressが担当します。

`store.jsonl`への登録はこのPRでは行っていません。承認後に既存の
`cacherecycle.py put profiles/spell-mixed-v1.json --id PySaiyanWeBoo.spell.mixed-v1 --mime application/json`
で明示的に登録します。既存の大容量ストアを今回の追加だけで再生成することは避けました。
[データ形式・検証・注意点](docs/spell-alphabets.md)。

## 🖼 アイコン・ファビコンの概念図

<p align="center">
  <img src="docs/brand/concept-board.png" alt="アイコン（512）とファビコン（32 / 16）、put → store.jsonl → 参照 → sync の流れ、コマンドとサイズ変換、Python / Node からの使い方" />
</p>

| | 置き場所 | 中身 | 寿命 |
| --- | --- | --- | --- |
| 🏛 保管庫 | `store.jsonl`（このリポジトリ） | 1 行 = 1 資産 `{"id","sha256","mime","b64"}`、id 順 | 恒久 |
| 🏷 参照 | 各リポジトリの既存 JSON | id だけ（例 `"assets": ["OnTautoLogy.favicon"]`） | 恒久 |
| ⚡ 手元 | `.cache/assets/`（gitignore） | `sync` が書く `<id><ext>` | いつ消してもよい |

📊 絵だけでなく、作り直しに時間のかかる結果（JSON）も同じ形で置ける。例: `mcp-toolcall-lab.route-judgments` は、TalkCompress の判定モデルが質問 40 問を道具の種類ごとに判定した確率。使う側は `CCCC.get(id)` で読むだけで、モデルは要らない。 `Err-o-RoadRunner.error-guide` は、失敗の型のナレッジグラフ（🎯 手がかり・やること・確かめ方）と、横断 CI の失敗コーパスの実例、言葉で引く索引（`error-guide/1`）。

```sh
# 📥 入れる（同じ中身なら何もしない。既定の上限 1 MiB、--max-bytes 0 で解除）
python cacherecycle.py put docs/brand/favicon.png --id OnTautoLogy.favicon
# 📋 一覧（prefix や --mime で絞り込み可） / 📤 取り出す（--out - で標準出力） / 🗑 消す
python cacherecycle.py ls
python cacherecycle.py ls Aoi. --mime text/markdown
python cacherecycle.py get OnTautoLogy.favicon --out favicon.png
python cacherecycle.py drop OnTautoLogy.favicon
# ⚡ 参照している id だけを手元へ（自分が前に書いた不要分は 🧹 片付け）
python cacherecycle.py sync OnTautoLogy.favicon OnTautoLogy.icon --cache _site/brand
# 📐 サイズ別は保管せずその場で作る（NAME= で出力名を指定、元とファイルが変わらなければ作り直さない）
python cacherecycle.py sync favicon.ico=xprobe.favicon@16,32,48 icon-180.png=xprobe.icon@180:opaque icon-512.png=xprobe.icon@512 --cache _site
```

| 📐 spec | 出力 |
| --- | --- |
| `ID` | 保管したバイト列そのまま |
| `ID@192` | 192 px の正方形 PNG（透過を保つ） |
| `ID@180:opaque` | 透過を左上の色（透明なら白）で塗った PNG（ホーム画面用。iOS は透過を黒にする） |
| `ID@16,32,48` | その 3 サイズを入れた .ico |

縮小はブロック平均（透過で重み付け）、拡大は画素の複製なので、ドット絵はぼけない。元は 8 bit・非インターレースの PNG。

```python
import cacherecycle as CCCC
CCCC.put("icon.png", "OnTautoLogy.icon")      # 📥 → {"id", "sha256", "mime", "bytes", "changed"}
CCCC.get("OnTautoLogy.icon")                  # 📤 bytes（sha256 で検証）
CCCC.entry("OnTautoLogy.icon")                # 🔎 Base64 付きの 1 行（JSON のまま）
CCCC.derive("OnTautoLogy.icon@16,32,48")      # 📐 .ico の bytes（resize / ico も単体で呼べる）
CCCC.sync(["OnTautoLogy.icon", "icon-192.png=OnTautoLogy.icon@192"], cache="_site/brand")  # ⚡ {"written", "kept", "removed"}
```

並列の実験で異なる資産を展開するときは、実験ごとに一時キャッシュを作れます。
同じ入力を読む子プロセスにはこのパスを渡し、すべての読み取りが終わるまで `with` 内で待ちます。
ブロックを抜けると、例外時も一時ディレクトリごと片付きます。

```python
with CCCC.temporary_cache(["favicon.ico=xprobe.favicon@16,32,48"]) as cache:
    icon_path = cache / "favicon.ico"
    # このブロック内で icon_path を使う
```

```js
// 🟩 Node: 親リポジトリの py_launch.cjs で関数名を指定して呼ぶ（__main__ を通らない）
const { call } = require("./vendor/py_launch.cjs");
call("cacherecycle.py", "sync", { args: [["OnTautoLogy.icon"]], kwargs: { cache: "_site/brand" } });
```

- 🏷 id は `<リポジトリ名>.<何か>`。リポジトリ名は表記どおり（`Err-o-RoadRunner.icon`・`OnTautoLogy.favicon`・`myon-bioinformatics.github.io.icon`、`A-Z a-z 0-9 _ -` とドット区切り）。大文字小文字だけ違う id は入れない（Windows・macOS では同じファイル名になる）。そのまま手元のファイル名になる
- 📝 利用頻度・更新頻度・情報量の低い `.md`（アーカイブ済みの調査メモ等）も `text/markdown` として `<リポジトリ名>.<パスをドット区切り>`（拡張子 `.md` なし → `sync` で `.md` が付く）でキャッシュ保持できる。ただしルート `README.md`・`AGENTS.md`・`GENESIS.md`・`propositions` 等のコア文書は Git に残し、複数リポジトリに重複した同一説明はキャッシュではなく 1 か所へ統合して整理する
- 🔑 `sha256` で中身を照合：同じなら書かない・壊れていれば止まる
- 📏 GIF デモなど大きいものはファイルのまま（README が data URI の画像を表示しないため）
- 🌐 公開リポジトリなので、公開してよい資産だけを置く

Python 3.12+（✅ 3.12 は SHA 照合で確認済み ／ 🧪 実装とテストは最新の 3.x ／ ⭐ 推奨: 最新の 3.x） · 🧪 `python -S -m unittest discover -s tests`

[Formal ownership checks](docs/formal-verification.md) prove which old manifest
names the deletion phase may remove, and why repeating a successful request
does not delete current outputs. Real-file tests connect the model to `sync`.

## 🎞️ Demo

![CaChereCyCle の利用ガイド: put / ls / get / sync / drop のそのままの出力、サイズ展開の実物、機能全一覧、スマホ幅](docs/evidence/browser.gif)

🗓️ 2026-11-29 · 🧭 Chromium 158 · 🐧 Linux · receipt [`docs/evidence/browser.json`](docs/evidence/browser.json)

同じ GIF は[利用ガイド](https://myon-bioinformatics.github.io/CaChereCyCle/)の `🎞 GIF デモ` タブにも並びます。▶️ 実行 の出力は、空のフォルダで実際に動かした結果そのままで、`tests/`（GuideRunTests）がガイドと突き合わせます。

```sh
# 🎞 撮る（Pages と同じ利用ガイドを一時フォルダに組み、browser.json の plan で撮る。足りないものは BrowserTestKit が取りに行く）
uvx --from git+https://github.com/myon-bioinformatics/BrowserTestKit evidence-gif docs/evidence/browser.gif --guide --force
# 📘 利用ガイドだけ手元に組む（Pages ワークフローの guide_* をそのまま読む）
uv run --no-project --with git+https://github.com/myon-bioinformatics/PySaiyanWeBoo python -c "import pysaiyanweboo as p; p.guide_site(site='_site', repository='myon-bioinformatics/CaChereCyCle', **p.guide_inputs())"
```
