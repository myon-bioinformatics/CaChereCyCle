# ♻️ CaChereCyCle

<p align="center">
  <img src="https://myon-bioinformatics.github.io/CaChereCyCle/icon.png" alt="CaChereCyCle icon" width="160" />
</p>

[Icon](https://myon-bioinformatics.github.io/CaChereCyCle/icon.png) · [Favicon](https://myon-bioinformatics.github.io/CaChereCyCle/favicon.png) · 🌐 [Portfolio](https://myon-bioinformatics.github.io/)

📘 [利用ガイド / Usage guide](https://myon-bioinformatics.github.io/CaChereCyCle/) (GitHub Pages)

One JSONL store for small assets (icons, favicons, diagrams) kept as Base64 — standard library only.
小さな資産を Base64 で 1 か所に集約し、一次ファイルは入れたら片付け、使う分だけ手元に戻す。

## 📜 ふっかつのじゅもん（文字で持ち運ぶ）

ファイルや資産のバイト列を、選んだ文字だけの文字列（じゅもん）にして、メモ・チャット・JSON の文字列欄に貼れるようにする。
`spell` / `unspell` / `spell_alphabet`（Python・Node の `py_launch.cjs` から名前で呼べる）。

| 🔤 文字 | 1 文字 | 12 B の長さ | 向き |
| --- | --- | --- | --- |
| `64` ひらがな | 6 bit | 19 文字 | 書き写して打ち直す（カタカナで打っても読める） |
| `128` ＋ を ん・カタカナ・A–Z | 7 bit | 17 文字 | 読み間違えにくい |
| `4096` ＋ JIS 漢字 | 12 bit | 10 文字 | 貼る（Base64 の半分の文字数） |
| `10` 数字だけ（旧形式） | 約 3.3 bit | 34 文字 | 🔳 QRコード（数字モードにバイトの 98.8% が入る。住所の `#` の後ろにも置ける） |
| `"decimal-v2"` 明示版 | 約 3.3 bit + 検査情報 | 41 文字 | `v2:35:` の後に従来 34 桁＋Damm 検査 1 桁 |
| 自前の文字（2 の累乗個、2〜65536） | log₂ 個 | — | `ACGT`、絵文字、`spell_alphabet(…)` をつないだ・削ったもの |

```sh
python cccc.py spell --file deck.pptx --kinds 4096 > deck.spell      # 📜 ファイル → じゅもん（5 7 5 の行）
python cccc.py spell --spec OnTautoLogy.favicon --alphabet ACGT --one-line
python cccc.py unspell deck.spell --kinds 4096 --out deck.pptx       # 📜 じゅもん → ファイル
python cccc.py spell --file deck.pptx --alphabet decimal-v2 > deck-v2.spell
python cccc.py unspell deck-v2.spell --alphabet decimal-v2 --out deck.pptx
```

- 🧾 CRC-16 で確かめる: 64・128 では 1 文字違い・隣どうしの入れ替えは必ず弾き、それ以外の変化は 65,536 回に 1 回すり抜ける。
- 数字だけの旧形式 `10` は従来どおり出力・読込できる。ただし十進 1 桁の変更でも CRC-16 が偶然一致しうる。`"decimal-v2"` を明示すると `v2:<検査桁込みの桁数>:<旧形式の数字列＋Damm検査桁>` となる。バージョン・厳密な桁数・Damm・旧 CRC を順に照合し、1 桁の置換・挿入・欠落を拒否する。旧形式への自動降格はしない。QR に組み込む側は接頭辞を Byte セグメント、数字列を Numeric セグメントに分けられる。検査は誤記検出であり署名・認証ではない。旧出力・既存利用元の自動移行は行わない。
- 🤝 64・128・4096 は PySaiyanWeBoo のページの保存（`spell_text`・records.js）と同じ文字・同じ並び: 同じバイトなら同じじゅもん。
- ⚠️ 圧縮ではない（縮むなら先に deflate）。暗号でも署名でもない。文字数は減っても UTF-8 のバイト数は増える（かな・漢字は 1 文字 3 B）。

## 圧縮・可逆変換の使い分け

どのリポジトリが何を受け持つかは [QueRyu の一覧](https://github.com/myon-bioinformatics/QueRyu#圧縮可逆変換の使い分け) にあります。

- spell/unspell は任意バイト列の可逆符号化であり、圧縮そのものではない。文字集合は64/128/4096、または重複なし・NFC安定・空白/制御/結合文字なしの2の累乗個（2〜65536）。復元に同じ順序の集合が必要。
- 圧縮してから文字にする時は zlib → spell の順。spell はバイト列をそのまま復元するため、圧縮済み入力を unspell した後は zlib.decompress 等で元データに戻す。tar は `archive_pack` / `temporary_tar`、大きいデータの一時圧縮は `temporary_compressed` で扱う。

- 16進数字16種類は4ビット/文字、明示した64種類の文字集合は6ビット/文字。自前の8/32/512種類なども3/5/9ビットで使える（1〜16ビット/文字）。標準の16進/Base64フォーマットそのものではなく、既存CRC付きのspell形式。元のバイト列は変換幅にかかわらず同じ。`BinaryCache` はそのままのバイト列を保存し、数値配列のビット詰め・量子化を推定しない。非バイト境界の整数配列はTalkCompressの担当。

- 現行の spell/unspell とCLIは入力全量を保持する。stdin対応はストリーミングを意味しない。CRC-16は誤記検出用で認証ではない。文字数が減ってもUTF-8バイト数や実トークン数の削減は保証しない。TalkCompressの実測で比較する。

```python
import cccc as CCCC
raw = b'ACGT\n'
text = CCCC.spell(raw, 'ACGT', wrap=False)
assert CCCC.unspell(text, 'ACGT') == raw
```

```python
import zlib
import cccc as CCCC
raw = b'ACGT\n' * 1000
text = CCCC.spell(zlib.compress(raw), 4096)
assert zlib.decompress(CCCC.unspell(text, 4096)) == raw
```

### 汎用バイト変換・完全性検証（QueRyuからの移管先）

- `verify_stream(source, sha256=..., size=..., destination=..., max_bytes=...)`：チャンク単位のSHA-256・容量照合。必要なら呼び出し側の一時領域へコピー。
- `DeflateWriter(destination)` と `inflate_verified(source, destination, size=..., sha256=...)`：標準zlib形式。復元時は余剰・連結・破損ストリーム、容量とSHA不一致を拒否。キャッシュの寿命と公開は呼び出し側が管理。
- `temporary_compressed()` / `temporary_tar()`：一時的なDEFLATE保存・復元と標準tar。既定8 MiBのspoolでメモリからファイルへ退避し、元の長さとSHA-256を検証してから復元ストリームを公開する。`spool_limit=0` は最初からディスク。
- `archive_pack` / `archive_list` / `archive_get` / `archive_write`：通常tarの作成・一覧・安全な個別取り出し・バイナリsinkへの書き込み。tar自体は圧縮形式ではなく、本文照合には信頼済みSHAが必要。
- `records, data = archive_read_many(tar, names, max_bytes=..., max_total_bytes=...)`：一回の全メンバー走査で選択した本文と全regular memberのSHA-256・容量を返す。重複・欠落・不正名・不正TAR終端は拒否し、選択本文の合計容量を制限する。上限はTAR全体のI/O量やプロセスRSSではない。呼び出し側が私有の不変TARを渡し、返された全一覧を独立したmanifestと照合してから使う。単一の大きなメンバーをディスクへ取得する場合は既存の `archive_get` を使う。 `tar` はパスまたは検証済みの不変 `bytes` を受け取る。`max_total_bytes` は未選択を含む全regular memberの論理本文容量の上限。
- `BinaryCache.restore_verified(key, sha256=..., size=..., stored_sha256=..., stored_size=..., max_stored_bytes=...)`：任意の3つのstored receipt引数をすべて指定すると、保存CCZを一度だけ読み、照合済みの私有スナップショットから復元する。復元したデータの独立したSHA-256と容量照合は従来どおり必須。
- 実JSONコーパスの保存比較は既存CIの `RepositoryJsonBundleTests` で共通化。TopOntoLogy の `tests/expected/*.json` と OnTautoLogy の `examples/*.json`（どちらも main。実際の commit と一覧は計測結果に残す）を、原本のGit blob ID・SHA-256・全バイト一致および破損拒否で検査する。raw / 個別CCZ / 単一TAR-CCZのmanifest込み容量とファイル数を別々に記録し、圧縮が有利とは仮定しない。上流の原本や配置は変更しない。既存のTopOntoLogy artifact形式は維持し、OnTautoLogyの比較結果は `repository-json-ontautology-candidate` に保存する。

```sh
python cccc.py archive pack data/ --out data.tar
python cccc.py archive list data.tar
python cccc.py archive get data.tar genome.fasta --out genome.fasta
```

取得キャッシュ・ネットワーク・来歴管理はQueRyu。

## 🖼 アイコン・ファビコンの概念図

<p align="center">
  <img src="docs/brand/concept-board.png" alt="アイコン（512 px）とファビコン（32 / 16 px）、put → store.jsonl → 参照 → sync の流れ、コマンドとサイズ変換、Python / Node からの使い方" />
</p>

| | 置き場所 | 中身 | 寿命 |
| --- | --- | --- | --- |
| 🏛 保管庫 | `store.jsonl`（このリポジトリ） | 1 行 = 1 資産 `{"id","sha256","mime","b64"}`、id 順 | 恒久 |
| 🏷 参照 | 各リポジトリの既存 JSON | id だけ（例 `"assets": ["OnTautoLogy.favicon"]`） | 恒久 |
| ⚡ 手元 | `.cache/assets/`（gitignore） | `sync` が書く `<id><ext>` | いつ消してもよい |

📊 絵だけでなく、作り直しに時間のかかる結果（JSON）も同じ形で置ける。例: `MAKIMONO.route-judgments` は、TalkCompress の判定モデルが質問 40 問を道具の種類ごとに判定した確率。使う側は `CCCC.get(id)` で読むだけで、モデルは要らない。 `Err-o-RoadRunner.error-guide` は、失敗の型のナレッジグラフ（🎯 手がかり・やること・確かめ方）と、横断 CI の失敗コーパスの実例、言葉で引く索引（`error-guide/1`）。

```sh
# 📥 入れる（同じ中身なら何もしない。既定の上限 1 MiB、--max-bytes 0 で解除）
python cccc.py put docs/brand/favicon.png --id OnTautoLogy.favicon
# 📋 一覧（prefix や --mime で絞り込み可） / 📤 取り出す（--out - で標準出力） / 🗑 消す
python cccc.py ls
python cccc.py ls Aoi. --mime text/markdown
python cccc.py get OnTautoLogy.favicon --out favicon.png
python cccc.py drop OnTautoLogy.favicon
# ⚡ 参照している id だけを手元へ（自分が前に書いた不要分は 🧹 片付け）
python cccc.py sync OnTautoLogy.favicon OnTautoLogy.icon --cache _site/brand
# 📐 サイズ別は保管せずその場で作る（NAME= で出力名を指定、元とファイルが変わらなければ作り直さない）
python cccc.py sync favicon.ico=xprobe.favicon@16,32,48 icon-180.png=xprobe.icon@180:opaque icon-512.png=xprobe.icon@512 --cache _site
# 🎨 Ironmate のブランド一式（studio/brand/ の 18 ファイル、manifest.webmanifest 以外）がここから同じバイトで出る
python cccc.py sync favicon.ico=Ironmate.icon@16,32,48 favicon-16.png=Ironmate.icon@16 favicon-32.png=Ironmate.icon@32 \
  favicon-48.png=Ironmate.favicon icon-192.png=Ironmate.icon app-512.png=Ironmate.app app-maskable-512.png=Ironmate.app \
  app-192.png=Ironmate.app@192 apple-touch-icon.png=Ironmate.apple-touch-icon icon.svg=Ironmate.logo mono.svg=Ironmate.logo-mono \
  dark-green.svg=Ironmate.logo-dark-green famicom.svg=Ironmate.logo-famicom gameboy.svg=Ironmate.logo-gameboy \
  pixel-3d.svg=Ironmate.logo-pixel-3d heatmap.svg=Ironmate.logo-heatmap hero.svg=Ironmate.hero readme.svg=Ironmate.readme --cache _site/brand
```

| 📐 spec | 出力 |
| --- | --- |
| `ID` | 保管したバイト列そのまま |
| `ID@192` | 192 px の正方形 PNG（透過を保つ） |
| `ID@180:opaque` | 透過を左上の色（透明なら白）で塗った PNG（ホーム画面用。iOS は透過を黒にする） |
| `ID@16,32,48` | その 3 サイズ（px）を入れた .ico |

縮小はブロック平均（透過で重み付け）、拡大は画素の複製なので、ドット絵はぼけない。元は 8 bit・非インターレースの PNG。

`png_decode(data, max_pixels=1 << 24)` は幅・高さ・RGBA バイト列を返す。
画素数の上限は用途に合わせて下げられる。上限超過と非対応形式は `UnsupportedPNG`、CRC 不一致や展開長の不一致は `ValueError` になる。
`png_encode(width, height, rgba, compression=9)` は 1 画素 4 バイトの RGBA を PNG に変換する。圧縮レベルは zlib の既定値を使う `-1` または `0`〜`9` を選べる。
`resize_pixels(width, height, rgba, size, opaque=True, nearest=True)` は復号済みの画素を正方形に収め、背景を不透明にして最近傍法で縮小する。両指定の既定値は `False` で、通常の `resize` と同じく透過とブロック平均を使う。

```python
import cccc as CCCC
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
call("cccc.py", "sync", { args: [["OnTautoLogy.icon"]], kwargs: { cache: "_site/brand" } });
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

## 🧪 再生成できるテスト入力

`TalkCompress.test-predictive-rows-v1` は既存の [TalkCompress 回帰テスト](https://github.com/myon-bioinformatics/TalkCompress/blob/ff68acd15a91e5004e1770d4f0555097a15f6e52/tests/test_predictive_rows.py) で使う合成整数列の小さな再生成レシピ（JSON 1,050 B）。3,000 行 × 3 列の原TNI1バイト列（18,013 B）を複製保管せず、固定コミット・テストとcodecのblob・周期・変更箇所・期待容量とSHA-256を保持する。生成は既存TalkCompressの`pack_integer_rows`で行い、検証済みの入力のみを必要に応じてローカルのBinaryCacheへ置く。

```sh
python -S cccc.py get TalkCompress.test-predictive-rows-v1 --out predictive-rows-v1.json
```

`MAKIMONO.test-tone-speech-v1` は既存の [MAKIMONO 非発話テストfixture](https://github.com/myon-bioinformatics/MAKIMONO/blob/515634f168e77504a24cc4148074330c428f3f7a/tests/test_tone_speech_fixture.py) の合成入力レシピ（JSON 1,122 B）。固定fixture・facade・runnerの出典と入力、24 kHz・mono・PCM16・0.7秒・33,644 BのWAV期待SHA-256を保持する。既存テストの一時fixtureとNodeで再生成できる。発話・音源・録音・モデルを保管せず、声質・読み上げの正しさを表すものではない。

```sh
python -S cccc.py get MAKIMONO.test-tone-speech-v1 --out tone-speech-v1.json
```

キャッシュ済み入力も毎回独立した期待SHA-256と容量で照合する。試験結果、通過判定、外部音声や個人データは登録しない。元の回帰テストと正式CIは省略しない。

## 共用ブラウザ資産：Tone.js

Tone.js の合成エンジンと各依存パッケージの所有者・ライセンスを保ったまま、
[MAKIMONO の固定ビルダー](https://github.com/myon-bioinformatics/MAKIMONO/tree/cd7a07627787fd57957aef7364d4e87da3b1a608/tools/build/browser-modules)
が生成した 3 ファイルを既存の `store.jsonl` に保持する。
MAKIMONO は生成、CCCC はバイト列の保管と復元、PSWB は HTML とプレイヤー、
Ironmate は楽曲計画を担当する。公開先では元のファイル名を維持する。

| Asset ID | 復元するファイル | Bytes |
| --- | --- | ---: |
| `Tone.js.studio` | `tone-studio.min.js` | 215741 |
| `Tone.js.studio-license` | `tone-studio.LICENSE.txt` | 5204 |
| `Tone.js.studio-build` | `tone-studio.build.json` | 682 |

採用元は [MAKIMONO main CI 47756120191](https://github.com/myon-bioinformatics/MAKIMONO/actions/runs/47756120191)
（commit `cd7a07627787fd57957aef7364d4e87da3b1a608`、artifact `16032486372`）。
Tone 15.1.22 / esbuild 0.25.12 / Node 26.13.1 と元の npm lock SHA-256 は
そのままの生成記録に残る。JS の SHA-256 は
`d6eea9d4b052d1cdb3117ba1e92f7d8887d0c871a4e38420d261b2365e25c215`。
LICENSE は Tone と同梱された 4 依存パッケージの通知全文を保持する。
JS と LICENSE は移管前の [PSWB 実音声 CI](https://github.com/myon-bioinformatics/PySaiyanWeBoo/actions/runs/47758330693)
と [Portfolio Pages](https://github.com/myon-bioinformatics/myon-bioinformatics.github.io/actions/runs/47744393331)
の成果物ともバイト一致を確認した。

```sh
python -S cccc.py sync --cache build/site/vendor \
  tone-studio.min.js=Tone.js.studio \
  tone-studio.LICENSE.txt=Tone.js.studio-license \
  tone-studio.build.json=Tone.js.studio-build
```

利用側はレビュー済み CCCC commit の `cccc.py` と `store.jsonl` を取得し、
この既存 CLI で復元する。復元に npm/Node は不要。更新は MAKIMONO の生成・検証、
この 3 資産の採用、利用側の CCCC commit 更新と実音声検証を順に行う。
このストアは上流のソースリポジトリや原本ライセンスを置き換えない。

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


## 🧰 CI 限定の apt 準備（`ci/nano_apt.py`）

**RFP: CCCC が nano_apt の正規実装・オフライン回帰テストを所有。**
`cccc.py` は引き続き資産ストア・復活の呪文の単体ファイルであり、
OS に依存する apt のインストーラーを起動時に読み込まない。
`ci/nano_apt.py` は Linux (Debian/Ubuntu) 上で明示的に実行する専門機能。
必要なリポジトリだけが、正規の CCCC ソースを SHA/バイト列で検証して
`vendor/nano_apt.py` に採用する。リポジトリ独自の apt ラッパーは作らない。

```sh
python -S ci/nano_apt.py --list scripts/apt-ci-fonts.txt
sudo python3 -S ci/nano_apt.py --list scripts/apt-ci-fonts.txt --install --strict --receipt apt-receipt.json
python -S -m unittest discover -s ci/tests -p 'test_nano_apt.py' -v
```

同じプロセスで既に `yourself.diagnose()` を実行した場合は、
`nano_apt.main(argv, os_release=facts["os_release"])` でその回の観測を渡せる。
未観測の `None` や空辞書も再取得しない。省略時は標準ライブラリだけで取得する。
証跡には ID と VERSION_ID の文字列だけを残し、インストール判定には使わない。

- 入力は明示的なパッケージ一覧、全体64KiB上限と厳格な構文チェック。
- dpkg-queryによる読取専用判定と、任意の `--install` / `--download-only`。
- 既存のapt署名インデックス検証、制限付きリトライ、.debキャッシュ、状態・SHA-256証跡、失敗停止を保持。
- CIのパッケージ一覧、フォント、UNOなど**何をインストールするか**は呼び出し側が決める。
- 親リポジトリのvendor/SHA監査の実装は親に残す。ここには複製しない。
- Windows/macOSでの実行は対象外。LinuxのPython 3.12/3.15で本物のCLI入口と偽aptで検証する。

### Verified local binary response cache

`BinaryCache(directory, max_bytes=...)` implements the small mapping protocol
used by clients such as SSIS acquisition: membership, get/set and explicit
deletion of a lowercase SHA-256 key. CCZ1 stores key, original byte length,
SHA-256 and the existing CCCC deflate stream in one atomic binary file per key.
It reuses `DeflateWriter`, `inflate_verified` and atomic cache replacement.
No Base64, JSONL asset store, implicit network access, eviction policy or
external authenticity claim. Corruption fails closed; the caller must
explicitly remove an entry or use a different cache key when refreshing.

```python
from cccc import BinaryCache
from hashlib import sha256
cache = BinaryCache(".cache/responses")
key = sha256(b"source identity").hexdigest()
cache[key] = b"original bytes"
assert cache[key] == b"original bytes"
```

## Python 配布物の収録検査（任意の専門機能）

`cccclib/distribution.py` は生成済み wheel / sdist のファイル一覧を調べ、利用側が明示した必須パスの欠落と除外パターンへの違反を検出する。`python -I -S cccclib/distribution.py FILE.whl --require entry.py --require lib/schema.json --forbid 'docs/*' --forbid '*/README.md'`。チェックアウトまたは固定SHAの当該ファイル単体で利用可能。正常は0、契約不一致は1、不正アーカイブ・入力は2。sdistでは単一のルートを除く。wheelの`.data`と`.dist-info`は保持する。案件固有資料の除外は明示的に選ぶ。ビルドに必要なREADME・ライセンス・メタデータを一律に除外しない。メンバー一覧の検査であり、CRC・内容の完全性・インストール・実行成功は別の検査。コア `cccc.py` は専門機能をimportしない。

### Actual CCZ candidate sizing

`measure_binary_cache(parts, receipt=b"", max_bytes=16*1024*1024)` measures
one nonempty mapping of role names to byte payloads in a fresh private
content-addressed `BinaryCache`. It writes complete CCZ files, restores and
checks each role against the original bytes, counts duplicate digests once
in physical file lengths, writes the supplied raw receipt and returns
`parts`, `logical_bytes`, `unique_files`, `ccz_bytes`, `receipt_bytes` and
`total_bytes`. Per-role lengths may repeat; use the aggregate rather than
summing per-role CCZ lengths. Logical inputs including duplicates and receipt
must fit the explicit limit (at most 4096 roles). Staging is removed before
return. No caller cache is read or changed. Results measure file byte lengths,
not allocation blocks, archive framing, a persistent receipt format, or timing.
The caller owns role/order binding, independently trusted identities, scientific
or application semantics, and candidate selection. Compare identical logical
outputs including all external receipt costs; keep the original on ties if
that is the caller's policy.

A local offline comparison on SSIS 3KMD run 47324484656 / artifact 15834983015
using the existing provider functions and this candidate helper measured
261616 B raw manifest, 84645 B whole manifest CCZ, 78667 B split TNR1 and
74020 B dictionary TNR1/TNB1, each including the same original coordinate
CCZ and a role-bound receipt with source and coordinate SHA-256. All restored
the original manifest bytes. For repeated signed zeros, dictionary CCZ payload
alone was smaller, but adding the actual binding receipt reversed the decision.
The experiment uses the merged TalkCompress numeric codec and CCCC excerpts;
the full provider CI is the independent regression gate.


### Installed single-file CLI for OLNM

Python uses `import cccc` and the checkout runs as `python -S cccc.py`. The installed distribution and command keep the name `cacherecycle` (no runtime
dependencies). The repository asset store is not bundled into the wheel;
supply an explicit `--store` for asset operations. The binary cache uses an
explicit local directory and existing CCZ verification:

```sh
cacherecycle cache --directory .cache/bytes put result.bin
cacherecycle cache --directory .cache/bytes get SHA256 --sha256 SHA256 --size BYTES --out restored.bin
```

Retain the returned key, original digest and size independently. The caller
must establish the successful computation and identity of the expected bytes;
the cache receipt alone is not a successful test verdict. Restore rejects
missing/corrupt/mismatched entries and refuses to overwrite an existing output.
Use `--out -` for verified bytes on stdout. No new cache format or compression
algorithm. The default input/output bound is 16 MiB per object.
