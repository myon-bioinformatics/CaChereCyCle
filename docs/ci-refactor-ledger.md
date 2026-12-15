# 📒 CI リファクタリング台帳（CIRF）

毎時の定期実行が 1 リポジトリずつ CI・ワークフローを一時取得し、直列の解消を最優先に、命題・判定・並列・時間・概念・原因の出力・保管・入口の観点で、試行回数を減らし原因を判断しやすくできるかを検証した記録。

- 📝 1 リポジトリ = 1 節。定期実行は該当の節だけを書き換える（人が直してもよい）。
- 🏷 判定: ✅ 実施済み / 🟡 候補あり / ⚪ 見送り / ❔ 未確認
- 🕒 最終確認は UTC。いちばん古い節（— は最古）が次の対象。
- 🚫 Issue には書かない。写しをほかに作らない。

## CIRF-Aoi

- 🕒 最終確認: 2026-12-14T20:40:15Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: 0909eb3da08b9df152dd7c8da36119bd62956187
- 📝 メモ: 直列の解消=解消した: pytest ジョブの「Test with JUnit」は 1 本の pytest が全件を直列に走らせ、main の push 4 回（実行 49334712701 / 49322116127 / 49309580824 / 49302901214）で 262 / 294 / 288 / 214 秒・ジョブ 298 / 326 / 322 / 245 秒と CI の最長経路だった（ほかのジョブは 7〜34 秒ですでに同時、needs は changes の出力への実依存）。手元の JUnit（2 コア）で case 合計 308.6 秒のうち tests/test_child_registry.py 87.4 秒と tests/test_epsilon_generality.py 49.7 秒が 44% を占めたので、test ジョブを matrix lane: [main, heavy] に分け、全件実行のときだけこの 2 モジュールを別ランナーで同時に走らせた（変異検査が 4 並列で CPU を使い切るため同じランナーの parallel グループは避けた。差分で絞った実行は main の 1 レーンのまま）。変更後の実行 49381940397（緑、1 回だけ）は同じ工程が main 137 秒・heavy 121 秒（同時）、ジョブ 167 秒・140 秒、実行全体は 259〜344 秒 → 214 秒（ランナー待ち約 45 秒を含む）。テストは main 2338 件＋heavy 335 件＝従来の 2673 件（手元）、JUnit は junit-py3.15 と junit-py3.15-heavy に残り、failure-identity の expected-reports と契約テスト tests/test_workflows.py は同じコミットで新しい構造に書き換えた（ジョブ名は「pytest (Python 3.15, main / heavy)」に変わる）。ほかの観点: 命題条件（C004 の compare_condition）・判定（SakAnalytics）・原因の出力（reusable-junit-identity と producer-failed）・入口（OLNM の dry-run）は使用済み、概念（ONTO の役割宣言）と保管（CCCC の再利用）は ci.yml では未使用で効果は未確認、hosted のテスト単位の時間（timing.json）は未取得。変異検査の検証（0909eb3、手元 2 コア、直列で 1 件ずつ計測）: 174 変異体はすべて kill、1 件あたり中央値 0.71 秒・合計 157.5 秒に対し、pytest の起動と収集だけ（--collect-only）で 0.49〜0.72 秒かかり、最初に kill するテストは 22 種（上位は test_offline_cli_passes 37 件・test_child_heads_shape_and_prefixes_exist 33 件・test_identical_pure_subtree 31 件）で多くはすでに先頭近くで落ちている。kill するテストを先に並べる（set_cover_min を含む）案の上限は直列で約 50 秒・4 並列の hosted で十数秒にとどまり、最長経路は main レーン（137 秒）なので実行全体は縮まないため見送り（上限は手元の計測からの見積もりで hosted は未計測）。次の一手: 変更後の実行をあと 2〜3 回読んで 2 レーンの秒数を確かめる（遅い・不安定なら取り消す。0909eb3 の後は CI の push 実行がまだ無い）、縮めるなら変異体ごとの pytest 子プロセスの起動（174 回 × 約 0.5 秒）を減らす方法を提供元（xprobe の変異カタログ側）と合わせて検討する、main レーンは 17 秒以下のモジュールが横並びなので 3 レーン目は 2 レーンの数字が安定してから判断する、失敗時に heavy 側の JUnit が failure-identity に取り込まれることは赤の実行が出たときに確かめる。

## CIRF-ascii_artist

- 🕒 最終確認: 2026-12-14T22:26:51Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: 7d482121848facf1bdf4d0d6db8690af91413ca0
- 📝 メモ: 直列の解消＝解消した（168594cce9086078d90827c6d033c8a1a3638599）：Pages の build が 1 つのブラウザで約 35 群の検査と 22 枚の撮影を直列に実行しており（capture の工程 101〜108 秒・build 137〜150 秒・全体 174〜178 秒、run 49190694189 / 49212318895 / 49255605986）、matrix lane: [figures, layout] の別ランナーに分けて figures 47 秒・layout 71 秒の同時実行（build 86 / 111 秒、全体 147 秒、run 49404880024、計測は 1 回）になった。受領書と BTK check-capture-evidence はレーンごと、22 枚の合計と重複なしは tests/test_tooling.py で固定、公開は figures だけ・deploy は全レーンの成功待ちのまま。同じ push の CI（run 49404881078、actionlint ジョブ含む）も緑で、手元では NagoyAction actionlint --rfp（1a0ea07、Node 26.15.0）と pytest 851 passed を確認（actionlint 本体は手元に取得できず CI のジョブで確認）。ほかの観点は前回の判定を引き継ぎ今回は再確認していない（並列 matrix・時間 junit_timing・原因の出力 failure-identity・入口 OLNM・SakAnalytics は使用済み、ONTO/OnTautoLogy は当てはまらない）。次の一手：最長になった layout（71 秒、手元では軸 50 秒＋状態グリッド 25 秒）を 2 レーンに割るか、CI 側で最長の Locked development (windows-latest)（87〜115 秒、うち pytest 63〜74 秒）の分割、Chromium の導入 20〜25 秒×2 レーンの CCCC 再利用（未確認）。命題・試行の重複＝解消した（7d48212、所有者が対話で承諾）：Vendor locked baseline (3.12) から test (3.12) と重なる全 pytest を外し、再生成（recreate）と vendor 証跡だけにした。ジョブは 59〜72 秒 → 11 秒（run 49407948934、計測は 1 回、CI と Pages は緑）、全体は最長が windows のため 153 秒で変わらず。根拠は recreate の前後検査（blob SHA と SHA-256）、手元で再生成の変更 0 件、両経路の全 pytest 870 件の名前と結果の一致（手元は Python 3.13、3.12 と CI の JUnit 同士は未確認）。失うものは、resolve-vendor が落ちて test が走らない回に 3.12 の pytest 結果が残らないこと。

## CIRF-BlueProbe

- 🕒 最終確認: 2026-12-14T23:02:41Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: c22f8a276d0a2805c439280f3acb4ba8c81e9fa3
- 📝 メモ: 直列の解消=当てはまらない: main の成功した push 4 回（実行 49282560777 / 48997505128 / 48935336405 / 48898090612）で resolve-vendor 8〜16 秒 → test 3.12・3.15（matrix で同時）26〜37 秒 → failure-identity 14〜20 秒、Python result parity 9〜12 秒は最初から同時。最長経路の needs はどれも実依存（test は resolve-vendor の Aoi SHA と product_changed、collector は test の JUnit）で、工程はいちばん重い pytest でも 9〜15 秒、直列に並ぶ依存 checkout 3 本は合計 7〜8 秒（最長の Aoi が 5 秒）なので重ねても 2〜3 秒で実測のばらつきに埋もれる。実行全体が 4 分台になる回（49282560777、48935336405）はランナー待ち（1 ホップ最大 131 秒）で、工程の直列ではない。原因の出力=実施（c22f8a2）: follow-main の check に junit-report: true と --junitxml="$RUNNER_TEMP/follow-main-junit.xml" を宣言し、失敗時だけ動く follow-main-failure-identity（親の reusable-junit-identity、tested-commit-sha つき）を足し、製品側 collector の artifact-pattern を junit-py* に絞った（親の update-readme-stats.yml・TopOntoLogy と同じ形、契約テスト tests/test_fleet.py も同じコミットで追加）。push 後の実行 49414537682 は緑（test 25 / 29 秒、actionlint 30 秒、collector 12 秒、新ジョブは skipped）。追従候補が赤になる経路と、候補の JUnit が残った状態での製品 collector（TopOntoLogy の 49390120449 では緑）は BlueProbe では未確認で、次の 07:00 UTC の定時実行で確かめる。観測: 定時実行 49234201115（12-14 07:19、95935e6）は製品のテストが緑なのに failure-identity / collect だけ赤。親の reusable-junit-identity の parallel グループ内「Checkout pinned importer only」が actions/checkout の Context 生成で SyntaxError: Unexpected end of JSON input になり xprobe が無く import が落ちた（一過性とみられ、以後の push 2 回は緑、再実行はしていない。原因は親側で未確認）。ほかの観点: 並列（matrix・parity）、キャッシュ（setup-uv）、変更分類（classify-changes）は使用済み。命題（PythDRagoras）・集計（SakAnalytics）・概念（ONTO）・OLNM 入口は CI では未使用で当てはめ先は未確認、テスト単位の実測時間（junit_timing）は未取得。次の一手: 12-15 07:00 UTC の定時実行で junit-follow-main-1 が残り製品 collector が緑かを読む（赤なら c22f8a2 を取り消す）。同じ checkout の JSON エラーがほかのリポジトリでも出ていれば親の節で扱う。

## CIRF-BrowserTestKit

- 🕒 最終確認: 2026-12-15T14:02:16Z
- 🏷 判定: 🟡 候補あり
- 🔗 コミット: —
- 📝 メモ: 直列の解消=候補（今回も実装なし、所有者の判断待ち 2 点）: main の push 4 回（実行 49548099314 / 49519298853 / 49517782708 / 49506970152、すべて緑、全体 437〜500 秒）で最長経路は changes 5〜11 秒 → 関門（python 64〜78 秒、うち「Run Python tests with JUnit」42〜52 秒）→ Chromium ジョブ 317〜366 秒（うち 1 本の pytest「Run Python browser tests with JUnit (Chromium only)」260〜311 秒）→ failure-identity 14〜30 秒。firefox は 273〜323 秒（同工程 207〜267 秒）、webkit は 194〜241 秒（143〜177 秒）、node は 66〜102 秒で、ブラウザ系 4 ジョブは関門の後に同時に始まる。(1) 関門（needs: python / node-browserless / vendor-locked）はデータの依存がない待ちで、changes の完了からブラウザ系の開始まで 75〜82 秒。外せばその分だけ全体が縮む見込み（未計測）だが、契約テスト test_browserless_lanes_do_not_install_engines_and_gate_browser_work が「軽い検査が落ちたらブラウザの取得を始めない」という起動条件として守っているので、起動条件を弱めない方針のまま外していない。(2) Chromium と firefox の pytest を test_evidence / test_page_inspect とそれ以外の 2 レーンずつに分ける案は、両方分けて初めて最長が webkit の 194〜241 秒まで下がる（見込み 80〜110 秒減、未計測）。ただしブラウザ系が 6 ジョブになり、Chromium ジョブは pytest の後に check-evidence --expect chromium-desktop,chromium-mobile・layout-demo・guide GIF・python-browser-evidence を同じ作業フォルダから作るので、レーンごとの証跡名と --expect、JUnit 名、expected-reports、契約テスト 3 ファイル（test_smoke.py / test_tooling.py / test_platform.py）の書き換えが要る。ロックどおりのブラウザ（Chromium 1255 ほか）をこの実行環境で取得できず手元で全件一致を確かめられないため、今日だけで 7 回 push のある main へ未検証のまま入れるのは避けた。測るなら PR を 1 本作ってその CI で前後を比べるのが安全。ほかの観点（変化なし）: baseline の二重 pytest は 6322959 で解消済み（Vendor locked baseline 25〜39 秒）、Firefox と WebKit の 2 レーン化は b3cd3e6、保管（CCCC nano_apt と apt / フォントのキャッシュ）・原因の出力（reusable-junit-identity と producer-failed）・yourself / cli_args / xprobe / Ironmate は使用済み、命題条件（PythDRagoras）・判定（SakAnalytics）・入口（OLNM）・時間（EoRR junit_timing）は未使用で効果は未確認。次の一手: 所有者が (1) 関門を外してよいか、(2) 2 レーン化を PR で測ってよいかを決めたら、その形で実装して前後の秒数を実行 ID と並べる。

## CIRF-CaChereCyCle

- 🕒 最終確認: 2026-12-15T01:02:54Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: c89f4d089743fb4b043d744cec335631d68a2dbd
- 📝 メモ: 直列の解消=当てはまらない: main の push 4 回（実行 49425726507 / 49415177165 / 49408660153 / 49405754904）で 8 ジョブはすべて同時に始まり 7〜40 秒、最重の工程は unittest の「Run product tests with native JUnit」8〜15 秒（3 OS は matrix で同時）、直列なのは全 JUnit を集める failure-identity（17〜31 秒、needs は成果物への実依存）だけで、独立なのに待っている工程はない。試行回数（命題・条件）=実施: この台帳だけを変える毎時の push が CI の全 9 ジョブ（壁時計 56〜85 秒、3 OS を含む）を起動していたが、台帳を読むジョブはない（台帳を消しても tests + ci/tests の既存 183 件が通る・Pages と Lean の paths にも含まれない・親の locked_ci 登録なし）ので、ci.yml の push に paths-ignore をこの 1 ファイルだけ入れ、除外が 1 ファイルだけ・pull_request と schedule は絞らない・テストと ci が台帳を参照しないことを契約テストで固定した（c89f4d0、push の実行 49434142420 は 9 ジョブ緑・52 秒、NagoyAction actionlint --rfp は findings 0 件）。実測: 変更後の台帳だけの push（3a7fa06）は 75 秒後も実行 0 件（変更前は毎回 9 ジョブ・56〜85 秒）、1 回だけの確認。失うもの: 台帳だけの push の先頭コミットには push の CI 結果が付かない（毎時 49 分の定時は付く）。ほかの観点: 並列（OS / Python の matrix）・原因の出力（reusable-junit-identity と producer-failed、6 報告を expected-reports に宣言）・時間の素材（各ジョブの JUnit）・保管（自リポジトリ）・cli_args / xprobe の vendor は使用済み、判定（SakAnalytics）・概念（ONTO）・入口（OLNM）・PythDRagoras の conditions は ci.yml とテストで未使用で、全体が 60 秒前後のため当てはめる効果は未確認。baseline と test の二重実行は vendor-locked ジョブがなく当てはまらない。次の一手: store.jsonl だけの push（Pages の再配備を含む）を同じ形で絞れるかは、CommittedStoreTests と guide の再生成が読むため別に確かめる。

## CIRF-cli_args

- 🕒 最終確認: 2026-12-15T02:01:49Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: 0e11467ce7fa1e0496c9396504056df3e02d6858
- 📝 メモ: main は緑（003b082 まで、開いている PR なし）。直列の解消は当てはまらない: changes（4〜7 秒）の後は全ジョブが同時に始まり、needs は実依存の changes と collector だけで、最長は core portability (macos) の pytest 1 工程（51〜60 秒、run 49282581128 / 48990978360 / 48818255171 / 48811824967）。これを分けるには macOS のジョブか依存（xdist）を増やすことになり、4 回中 3 回は runner 待ち（ジョブごと 148〜674 秒）が壁時計を占めているので見送り。時間で実施（0e11467）: ジョブログの進捗行の時刻から、macOS だけ 145〜216 件目の帯（test_stdlib_surfaces の http.server 3 件）が毎回 37〜39 秒（windows 3.6 秒）と読め、tests/conftest.py の local_server が HTTPServer.server_bind の socket.getfqdn（server_name を埋めるだけの逆引き）を通らないようにした。実測（run 49442977430、緑）: 同じ帯 37〜39 秒 → 3.2 秒、macos の pytest 工程 51〜60 秒 → 28 秒、ジョブ 66〜85 秒 → 57 秒、待ちのない回どうしの全体は 114 秒（48990978360）→ 92 秒。1 回だけの計測で、JUnit のテスト別秒数は成果物の取得先に届かず未確認。並列（OS×Node の matrix）・原因の出力（reusable-junit-identity と負例）・入口（scripts/ci_checks.py）は使用済み、baseline はもともと再生成だけ、判定（SakAnalytics）と概念（ONTO）は当てはまらず、保管は uv と docker の層キャッシュで足りている。次の一手（所有者の判断待ち・未実装）: push では node bridge (windows-latest・macos-latest / node latest) が core portability と同じ test_node_bridge.py 23 件＋node --test を同じ OS・Node・Python で走らせており、matrix の exclude で 2 ジョブ（20〜34 秒ずつ、同 run）を外せるが、tests/test_fleet.py が node レポート 6 本を必須として固定していて、直列の解消でも baseline の二重実行でもないため契約は書き換えていない。

## CIRF-DRAgoWing

- 🕒 最終確認: 2026-12-15T02:59:16Z
- 🏷 判定: 🟡 候補あり
- 🔗 コミット: —
- 📝 メモ: main 8d3cbe0 は緑、開いている PR なし（直近 300 実行で CI は成功 184・失敗 6、再実行 0。main の失敗は 12/11 の 1 回だけ）。直列の解消=当てはまらない: push の実行 4 回（49432734689 / 49419351364 / 49386810858 / 49379005883）で CI は 71〜114 秒、pytest (3.12 / 3.15) は matrix ですでに同時でジョブ 36〜45 秒・うち pytest の工程 14〜20 秒、Vendor dispatch 21〜33 秒・Python result parity 9〜10 秒も同時に走り、test の needs（changes の product_changed、Resolve Aoi の SHA）は出力への実依存で、残る直列は failure-identity の集約 13〜16 秒だけ（114 秒の回は pytest (3.15) のランナー待ち約 40 秒）。Pages（heatmap-pages.yml）の build ジョブは Chrome 検査 2 工程が直列（heatmap 23〜37 秒 → graph 16〜17 秒、実行 49419350699 / 49386810932 / 49356673430 / 49309449806、ジョブ 63〜95 秒）だが見送り: 2 工程とも BrowserTestKit の同じ uv プロジェクト環境へ違う group で同期し、同じランナーで Chrome を起動するため同時にすると環境と CPU が重なり、matrix で別ランナーに分けると uv・BTK 取得・フォント導入 7〜17 秒が二重になるうえ、並走する guide の build→verify→deploy が 57〜96 秒で実行全体はほぼ縮まない（効果は未計測）。baseline と test の二重実行=当てはまらない（vendor-locked ジョブがない）。原因の出力は使用済みで、PR の失敗 49408828754 は再実行なしで SUBFAILED 行（test_gif_figure の test_invalid_highlights_rejected_before_rasterization）まで読め、failure-identity も成果物に残っていた。並列（Python の matrix）・入口（scripts/ci_checks.py、cli_args / gh_identity の vendor）も使用済み、時間は手元（Python 3.15.0b4）で全 403 件が 17 秒・最重は test_no_top_level_vendor_package_imports 2.5 秒で削る余地は小さく、hosted のテスト単位の時間は未取得。命題（PythDRagoras）・集計（SakAnalytics）は CI の宣言には未使用で効果は未確認、概念（ONTO）は固定 SHA の実グラフを 1 件で使用、保管は uv キャッシュとフォントのキャッシュで足りている。候補は前回と同じ命題の母集団の差で、今回も手元で再確認した: follow-main が main へ push する前の検査（ci_checks.py follow-main-check、AOI_ROOT のみ）は 4 skipped、ci.yml と同じ環境変数を渡すと 2 skipped で、ONTO 実グラフ（tests/test_graph_spine.py）と CCCC 配布検査（tests/test_distribution.py）の 2 件が未実行のまま自動 push が通る。次の一手: follow-main-check に ONTO 固定 SHA と CCCC distribution.py を（SHA を ci.yml と二重に持たない形で）渡すかを所有者が決めること。自動 push の判定を変えるため今回も未実装。常に skip される test_ffss.py の FFSS_ROOT 検査は未確認のまま。

## CIRF-Err-o-RoadRunner

- 🕒 最終確認: 2026-12-15T04:19:00Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: e6bdd84f27b53ff28fa179c351376bb3cd8367a8
- 📝 メモ: main e6bdd84 は緑（run 49461037762）、開いている PR なし、直近 40 回に失敗・再実行なし。直列の解消: 重いのは「Tests with JUnit」（単一の pytest、変更前の push 4 回で 3.15 が 193〜322 秒・3.x が 227〜318 秒、run 49381960766 / 49282592116 / 49170399526 / 49165939911）だけで、3.15 と 3.x は matrix で同時実行済み、vendor-locked → test の needs は 9〜18 秒の関門（落ちたら pytest を走らせない契約）なので外さない。pytest を matrix のレーン（手元の配分で test_sentinel+test_version 約 158 秒／残り約 165 秒）に分ける案は候補のまま見送り: 成果物名 junit-py<版> を parse_matrix_variant・収集・failure-identity / setup-identity の expected-reports・対象限定スイートの分岐が前提にしており、小さな変更に収まらないため。時間・保管（実施）: 手元の JUnit で、sentinel を子プロセスで起動するテストが 1 件約 5 秒かかる原因は、失敗記録が 0 件でも履歴 squad がコーパス 2041 件（毎日の自動収集で増える）の索引を作ること（構築 5.0 秒）と特定し、記録が無いときは作らないようにした（e6bdd84。手元 Python 3.13・2 コアで全体 329.2 → 285.8 秒、test_sentinel 85.9 → 20.6 秒、9387 passed・62 skipped）。hosted の「Tests with JUnit」は変更後 1 回で 3.15 が 245 秒・3.x が 215 秒（run 49461037762）と変更前のばらつきの範囲内で、hosted での効果は未確定（JUnit 成果物はこの環境から取得できず、テスト別の時間は未計測）。同じコミットで、squad_timeout=5.0 のため変更前の main でも単独実行だと落ちた test_history_corpus_matches_earlier_aoi_runs（全体実行では先のテストが索引キャッシュを温めて通っていた）を製品の既定値で走らせる形に直した。命題・判定・並列・概念・入口・原因の出力は前回のとおり使用済み（follow-main-failure-identity の実際の取り込みは、候補検査が落ちた回がまだ無く未確認）、baseline はもともと再生成と証跡だけの形で二重実行なし。次の一手: 失敗記録がある昇格は今も毎回約 5 秒かけて索引を作り、コーパスが増えると既定の squad_timeout 10 秒に近づくので、索引を検証済みの形で持ち越す（CaChereCyCle）か読む範囲を絞る案を実物で確かめること、push 3〜4 回分の hosted 秒数で今回の効果を確かめること、残る重い所（test_version 約 72 秒・test_combo_mutation_script_zero_survivors 約 37 秒、手元）を命題で見直すこと。

## CIRF-FluidFullSpeedSimulation

- 🕒 最終確認: 2026-12-15T05:19:20Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: ce411e5c3e084eea4113329a80855bcc1fbd673e
- 📝 メモ: 直列の解消=解消した（1 回だけの実測）: ジョブは既に同時だが、いちばん重い工程の中身が直列だった。tests/test_experiments.py の Experiments.setUpClass が既定引数の全 35 実験を 1 本ずつ回し、手元（2 コア）で 106 秒と全 pytest 197 秒の半分（E27 が 39 秒）を占め、同じ待ちを pytest 3.15 と runtime 3 レーンが 1 回ずつ払っていた。まだ回していない実験を concurrent.futures.ProcessPoolExecutor（上限は 4 と論理コア数の小さい方）で同時に回す形にした（ci.yml・契約テスト・ジョブ・成果物・権限は変更なし）。手元で直列と並列の 35 実験の結果が一致・git 差分なし・JUnit の 535 件の名前と結果が変更前と全件一致・python -S の unittest が 3.12 fork / 3.15 forkserver / spawn 模擬で OK。実測: 変更前の main の push 5 回（実行 49468285881 / 49454632324 / 49426733625 / 49425582307 / 49379943298）の runtime 工程は ubuntu 3.12 が 136 / 192 / 138 / 136 / 127 秒、Windows が 222 / 155 / 153 / 224 / 186 秒、macOS が 233 / 183 / 188 / 271 / 199 秒、変更後の実行 49469332389（緑）は 94 / 127 / 151 秒、実行全体は 224〜319 秒 → 191 秒。pytest 3.15 の Test with JUnit は 196 / 141 / 114 / 142 / 128 秒 → 153 秒で、変更前の幅の中にあり改善は確認できていない（この間にテストが増えており、同じ内容での比較は直前の 196 秒だけ）。開いていた PR #155・#156 は別の作業者が作業中で runtime が PR では走らないため main へ入れた（両 PR は push の直前にマージ済み）。ほかの観点は今回は再確認しておらず前回のまま: 並列（matrix）と原因の出力（failure-identity、producer-failed）は使用済み、命題・SakAnalytics・ONTO・NagoyAction・junit_timing・CCCC・OLNM 入口は ci.yml では未使用で効果は未確認、runtime は JUnit を残さない。次の一手: 次の 2〜3 回の main の実行で 191 秒前後が続くか・Windows と macOS が安定しているかを見て、遅い・不安定なら ce411e5 を取り消す。残る直列は pytest 3.15 の 1 本の pytest（153 秒）と tests/test_ttl.py の 1 テスト 24 秒（手元）で、前者は matrix lane の分割が候補（未計測）。Windows だけで落ちる test_vendored_files_match_the_lock（ロック対象が -text 外で CRLF 化）を親 tools/fleet_check.py の check_lock で Linux の PR 時点に落とす案は候補のまま。

## CIRF-gh_identity

- 🕒 最終確認: 2026-12-15T06:05:45Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: 0efcc657142e4cdd9b15b576a4659a551f421c0d
- 📝 メモ: 直列の解消=解消した: test ジョブは vendor-locked の出力も成果物も使わないのに needs で後ろに並んでいた（main の push 成功 4 回、実行 49334707822 / 49282393952 / 49182203831 / 49074446408 で baseline のジョブ 17 / 21 / 13 / 20 秒、changes 完了→test 開始の待ち 21 / 109 / 17 / 27 秒、実行全体 127 / 238 / 119 / 133 秒）ので、test の needs を changes だけにして baseline と同時に始めた。変更後の実行 49475826869（緑、1 回だけ）は待ち 1 秒・実行全体 112 秒、baseline 15 秒、test ジョブ 83 秒（Run selected tests with JUnit は 57〜61 秒 → 67 秒で、1 回分なのでぶれか悪化かは未確認）。failure-identity の needs・producer-failed、baseline の権限と再生成はそのまま、契約テスト tests/test_fleet.py に「test は changes だけを待つ」を足し、nagoyaction.py actionlint --rfp（Node 26.15.0）は findings 0 件、CI の actionlint も緑。失うもの: baseline が落ちる回も test のランナー時間（約 75 秒）を使う（代わりに JUnit は残る）。ほかの観点: baseline と test の二重 pytest は当てはまらない（baseline は再生成だけ、親の locked_ci 登録なし）、判定・時間・原因は reusable-junit-identity で使用済み、入口は OLNM の ghi あり、命題（PythDRagoras）と概念（ONTO）の宣言は tests に無く未確認、キャッシュは setup-uv のみ。次の一手: 残る最長は test の pytest 1 本（57〜67 秒）で、手元の JUnit（2 コア、case 合計 109.7 秒）では tests/test_fleet.py が 50.4 秒（46%）を占めるので、全件実行のときだけ matrix lane で fleet と残りに分ける案（ジョブ名・expected-reports・契約テストの書き換えが要る、効果は未計測）を確かめる。手元では tests/test_git.py の first-parent 系 2 件が git 2.43 で落ちる（CI は緑、変更前も同じ）。

## CIRF-Ironmate

- 🕒 最終確認: 2026-12-15T07:06:03Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: 6fe46addb43534f4134a5dca339d54ac3b2283f1
- 📝 メモ: 並列（直列の解消）: 最長経路の Marp ジョブ（97〜132 秒、実行 49233632234・49219691859・49178825955・48972347030・49387619889）で、apt 導入（17〜40 秒）が依存のない checkout 3 本・setup-uv・setup-node・uv sync・npm ci 2 本（19〜22 秒）の後ろに直列だったのを、apt の復元と導入を先頭へ移して導入を Actions ネイティブの background + wait にして解消した。変更後 1 回（49484397208、緑）: Marp ジョブ 75 秒、ジョブ開始から試験開始まで 48〜75 秒 → 31 秒、apt 導入 19 秒は全部ほかの準備の裏、failure-identity の開始は実行開始から 108〜143 秒 → 87 秒。Install locked Marp CLI tools は 5〜9 秒 → 11 秒（取り合いの可能性、1 回のみで未確定）。契約テストは無変更で緑、actionlint --rfp findings 0。前回の日次 failure-identity の修正は 12-14 20:40 の日次（49387619889）で緑を確認。時間・入口・保管は使用済み、命題・判定・概念は未使用で未確認。次の一手: 次の 2〜3 回の push/日次で Marp ジョブ秒と安定性を見て、遅い・不安定なら 6fe46ad を取り消す。今は test（59〜82 秒、うち全 pytest 26〜40 秒）と Marp の試験工程（39〜47 秒）が並ぶ最長経路なので、次は pytest の中の重い試験を junit_timing で読む。follow-main の候補 JUnit の接続は候補のまま。

## CIRF-MAKIMONO

- 🕒 最終確認: 2026-12-14T21:21:15Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: 387d608742e1f4f408ecde0475c9c47b7b047ed2
- 📝 メモ: 直列の解消=解消した: test (3.15, 26.15.0) の「Test」は 1 本の pytest が全件を直列に走らせ、main の push 5 回（実行 49392889795 / 49298124341 / 49283287311 / 49273622845 / 49255779849）で 366 / 311 / 343 / 423 / 328 秒・ジョブ 445 / 365 / 395 / 478 / 377 秒と CI の最長経路だった（3.12.15 の行は Test 186〜224 秒、ほかのジョブは 4〜25 秒）。実行 49298124341 のログの進行行の時刻で 309.6 秒のうち約 173 秒が tests/test_browser_modules.py の実 npm / WASM ビルド（MAKIMONO_JS_ADOPT があるときだけ走る 10 件。手元 2 コアの JUnit でも case 合計 218 秒中 147 秒）だったので、test の matrix に 3 行目（3.15、lane: browser_modules）を足してこのモジュールだけを別ランナーで同時に走らせ、もとの 3.15 の行は 3.12.15 の行と同じくその 10 件を skip する形にした（新しいジョブ・ファイル・依存なし、既存 2 行のジョブ名・needs・権限・起動条件は不変）。変更後の実行 49394190158（緑、1 回だけ）は Test が 3.15 本体 146 秒・browser_modules 176 秒（同時）、ジョブ 191 秒・227 秒、実行全体は 421〜518 秒 → 285 秒で、最長経路は 3.12.15 の行（Test 217 秒・ジョブ 237 秒）に移った。件数は本体 1844 passed / 35 skipped ＋ レーン 94 passed（変更前 1854 passed / 25 skipped の差 10 件がレーン側で実行。コミット本文の「差 26 件」は手元の環境由来の skip を含む数で、hosted の実数は 10 件）、JUnit は junit-python-3.15-node-26.15.0-browser_modules を加えた 3 本が failure-identity に届き（expected-reports に追加）、成果物 makimono-browser-modules は同じ名前でレーンから上がり、契約テスト tests/test_budget.py・test_fleet.py・test_tooling.py は同じコミットで新しい構造に書き換えた。Chromium の導入（24〜26 秒）は 3.15 の 2 行で 1 回ずつになりランナー合計時間は増える。ほかの観点: 並列（matrix）・原因の出力（reusable-junit-identity と producer-failed）・時間（共有コレクタの timing.json、ただし成果物のホストに届かず中身は未確認）・保管（CCCC を vendor で使用、setup-uv のキャッシュ）は使用済み、命題条件（PythDRagoras）・判定（SakAnalytics）・概念（ONTO）・入口（OLNM）は ci.yml では未使用で当てはめ先は未確認。前回の follow-main-after（97ab33c）の後、日次の follow-main（実行 49166613093、2026-12-13T21:31Z）は after と pytest（1815 passed）を通ったあと最後の git の工程で赤（receipt 不一致ではない。原因は未読）、その後の毎時の追従（「🔁 follow own main」の 3 コミット）は緑で入っている。次の一手: 変更後の実行をあと 2〜3 回読んで 2 レーンの秒数を確かめる（遅い・不安定なら 387d608 を取り消す）、3.12.15 の行で進行 54〜67% の区間が約 136 秒かかる（3.15 では同じ区間が約 72 秒）モジュールを JUnit で特定して同じ形のレーンにできるか確かめる、test の needs にある vendor-locked（9〜17 秒＋ランナー待ち、出力への依存なし）は契約テストが検証の門として固定しているので外すかどうかは所有者の判断にする。

## CIRF-markdown

- 🕒 最終確認: 2026-12-15T08:01:53Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: 80d7883da9dbc8882b31ed8864a30d3a34462ec6
- 📝 メモ: 直列の解消=解消した: test は resolve-vendor の出力を受け取らず pytest の前に自分で同じ vendor_sync.py check を走らせているのに needs で待っていた（main の push 49195564763 / 49165689166 / 49119576205 で changes 完了から test 開始まで 21 / 12 / 12 秒、resolve-vendor 12 / 9 / 8 秒）ので、test の needs を changes だけにして同時に始めた（80d7883）。変更後の実行 49492910330（緑、1 回だけ）は changes 完了から test 開始まで 2 秒、test の終了は起動から 65 秒（従来 54 / 84 / 135 秒でランナー待ちと setup-node の揺れが大きく、実行全体 89 秒は従来 71〜152 秒の範囲内）。契約テスト tests/test_tooling.py は同じコミットで書き換え（test の needs / if が resolve-vendor と同じ、test 内の check が pytest の前に無条件で走ること）、権限・起動条件・JUnit と証跡・failure-identity の needs は変えていない、手元は全 pytest 1692 passed・18 skipped（3.15.0b4、JS ミラー未導入）と NagoyAction 1a0ea07 の actionlint --rfp で findings 0、親の locked_ci 登録なし。失うもの: resolve-vendor が赤の回も test が起動して同じ検査で落ちる。残る重い工程は test の Run pytest 20〜34 秒と Vendor locked baseline の Run pytest 21〜25 秒（すでに同時、ジョブ 36〜41 秒・test 35〜56 秒）で、これ以上の直列は見つからない。ほかの観点: 原因の出力（reusable-junit-identity と producer-failed）・並列・入口（scripts/ci_checks.py と cli_args）・保管（uv キャッシュ）は使用済み、定時 follow-main の JS ミラー導入（a922e75）は実施済み、PythDRagoras・SakAnalytics・ONTO・NagoyAction の CI 宣言と OLNM 入口は未使用で当てはめ先は未確認、hosted の timing.json は未取得。次の一手: 所有者が 12/14 に承諾した「baseline と test の全 pytest の二重実行をやめる」を許可の手順 1〜6 で確かめること（baseline は recreate 後に同じ ubuntu・3.15 で全 pytest を走らせ、前回の確認では test 1700 件の真部分集合 1689 件。baseline は最長経路ではないので全体の壁時計は変わらない見込み・未計測）、あわせて failure-identity が locked-junit / frontend-junit-all を取り込まない点と follow-main 候補の JUnit 未宣言を見ること。

## CIRF-myon-bioinformatics

- 🕒 最終確認: 2026-12-15T09:11:36Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: bba4aa83f721c983476ddd126bf5dad80bdf2e62
- 📝 メモ: 並列（直列の解消）: Python tests の最長経路 pytest (3.15) ジョブ（158〜199 秒、実行 49419339924・49425602926・49439518099・49489283357）で「Run tests with JUnit」1 工程が 129〜170 秒を直列に使っていたのを、JUnit 実測で重い 4 ファイル（test_pages_guide_cache 42 秒・test_js_adopt 20 秒・test_tools 17 秒・test_follow_main_guard 16 秒、全体 192 秒の半分）を同じジョブ内の Actions ネイティブ background + wait（reports/junit-long.xml）にして解消した。変更後 1 回（49504235759、緑）: 試験工程 106 秒（長い側 82 秒・残り 106 秒が同時）、ジョブ 136 秒。ただしこの回はランナー待ちが 33 秒あり、実行全体は 200 秒で短くなっていない（変更前 182〜217 秒）。ジョブ名・成果物名・権限・起動条件は無変更、expected-reports に junit-long.xml を追加、契約テストは「長い側の一覧 = 残り側の --ignore 一覧」を新しく固定。手元では全件とテスト名 2550 件・結果が一致、actionlint --rfp findings 0、Validate GitHub Actions 緑。未確認: 残り側が先に失敗した回に長い側の JUnit が最後まで残るか、複数回での安定性。前回の「style.css」修正後の Update README stats 定時は 12-15 00:56 に緑を確認、Vendor consumer lock reconciliation の定時の赤は所有者の #645 で対処済み（次の定時は未確認）、Parent child CI の定時は 12-15 07:10 も赤で #646 の後の回は未確認（baseline 見直しは所有者判断）。命題・判定・概念は ci.yml の宣言としては未確認、原因の出力・保管・時間は使用済み、入口は当てはめ先未確認。次の一手: 次の 2〜3 回で試験工程の秒数を見て、遅い・不安定なら bba4aa8 を取り消す。安定なら 10〜15 秒のファイルを 1 つ長い側へ移して 82 秒と 106 秒の偏りを均す。

## CIRF-myon-bioinformatics.github.io

- 🕒 最終確認: 2026-12-15T16:18:25Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: 0a6710a35c155a4198b8d17551038cd60a6b58aa
- 📝 メモ: 直列の解消=解消した（3 段階目・実測 1 回）: main の成功 5 回（49541370132 / 49544088467 / 49547744448 / 49554618510 / 49567211111）で最長経路は static 88〜115 秒 → browser (front) 432〜579 秒（world は 358〜405 秒）で、front の中では「Check the front page in Chromium」が tests/test_front_page.py と tests/test_maps.py を 1 本の pytest で直列に走らせ 302〜401 秒だった。2 つはもともと module スコープの fixture で別々に stage・別々の Chromium を持つので、0a6710a（開いている PR #552 のブランチ、main には未マージ）で front レーンの parallel グループ 2 工程に分けた（ジョブ・ランナー・成果物は増やさず、-p no:cacheprovider、stage 先は tempfile、ポートは port 0、証跡は test-results/ の別フォルダ、契約テスト tests/test_fleet.py を同じコミットで合わせ 4 通りに壊して失敗を確認、actionlint --rfp findings 0）。実測: 同じ PR の変更前 3 回（49551295006 / 49564976695 / 49576947589）は同工程 321 / 396 / 320 秒・front ジョブ 465 / 572 / 468 秒・実行全体 613 / 698 / 598 秒、変更後 49585079678（緑、1 回だけ）は前面ページ 251 秒と地図 98 秒が同時でグループ 251 秒・front ジョブ 399 秒・world 387 秒・実行全体 525 秒、テストは前面 135 件成功 2 件スキップ・地図 48 件成功。ランナーの当たり外れ（302〜323 秒の回と 389〜401 秒の回）があるので、効果の確定にはあと 2〜3 回要る。ほかの観点: 命題は PythDRagoras の locale 命題を front で、並列は NagoyAction の分割（World 4 回）を、原因の出力は failure-identity（producer-failed つき）を、保管は uv と Chromium のキャッシュを使用済み、直近 100 実行で main の CI は成功 14・取消 5・失敗 0。判定（SakAnalytics）・時間（EoRR junit_timing）・概念・OLNM の入口は未確認。baseline と test の二重実行は当てはまらない（ci.yml に vendor-locked ジョブなし、Vendor lock は別ワークフロー）。次の一手: PR #552 のマージ後に main の 2〜3 回で秒数を確かめ、遅い・不安定なら 0a6710a を取り消す。残る front の直列は前面ページ 251 秒（--durations の上位は 25 / 14 / 13 秒で、あとは 5〜8 秒が並ぶ平らな分布）と、その前の chat 30〜39 秒・Studio 46〜62 秒なので、test_front_page.py を World と同じ NagoyAction の --localci-repeat 2 で 2 工程に分けるか、Studio を同じグループへ入れる（3〜4 個の Chromium の取り合いは実測で判断）。browser が static の試験 66〜88 秒を待つ点（計画だけ先に出せば省ける）と、前面ページ工程の JUnit 追加は未実装。

## CIRF-NagoyAction

- 🕒 最終確認: 2026-12-15T10:08:02Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: 353b44b5fea64e188d11322db34b52120fa38f36
- 📝 メモ: 直列の解消=解消した（効果は小さめ・1 回だけの実測）: pytest ジョブの「Test with JUnit」は 1 本の pytest が全件を直列に走らせ、main の push 4 回（実行 49498001784 / 49474940605 / 49458887478 / 49424169822）で 3.12 が 72 / 51 / 61 / 62 秒・3.15 が 65 / 69 / 73 / 60 秒、ジョブ 71〜99 秒、実行全体 133〜142 秒（49424169822 だけランナー待ちで 231 秒）と最長経路（resolve-vendor 14〜21 秒 → pytest → failure-identity 15〜21 秒）の中心だった（ほかのジョブは 7〜58 秒ですでに同時、test の needs は Aoi の SHA への実依存）。手元の JUnit（2 コア、Python 3.12）で case 合計 77.4 秒のうち tests/test_localci.py 20.3 秒と tests/test_worker.py 15.0 秒が 46% だったので、この 2 ファイルを親（bba4aa8）と同じ background 工程＋wait で残りと同時に走らせた（ジョブ・matrix・ジョブ名・needs・権限は変えず、JUnit は junit-py<版> に junit.xml と junit-long.xml の 2 本、expected-reports に追加、契約テストを tests/test_localci.py に追加し 4 通りの壊し方で失敗を確認）。変更後の実行 49514480356（緑、1 回だけ）は同じ試験工程が 3.12 で 50 秒（long 41 秒と同時）・3.15 で 40 秒（long 35 秒と同時）、ジョブ 74 / 67 秒、実行全体 122 秒。手元では直列 83 秒 → 同時 41〜42 秒で、テスト 733 件の名前と結果は直列と一致、actionlint --rfp（Node 26.15.0）は findings 0。3.12 の 50 秒は変更前の下限（51 秒）と並ぶので、効果の確定にはあと 2〜3 回の実行が要る。ほかの観点は前回（2026-12-14）から変わらず: 命題・判定・概念・原因の出力・入口・保管は使用済み、baseline と test の二重実行は当てはまらない（vendor-locked ジョブなし）。次の一手: 変更後の push 実行をあと 2〜3 回読み、縮まない・不安定なら 353b44b を取り消す。残り側が先に落ちた回に junit-long.xml が成果物に残るかを赤の実行で確かめる。次に長いのは setup-node 7〜9 秒と resolve-vendor 待ち約 20 秒。前回の候補（実プロバイダ検証 15 件の unittest 結果を junit-role-py* へ JUnit として足す）は未着手。

## CIRF-nvd_nist_known_vulns

- 🕒 最終確認: 2026-12-15T11:03:42Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: 72244f0cb4298dc3090daed21e30e96ab2c4c27f
- 📝 メモ: main 72244f0 は緑（実行 49524816557）・開いている PR なし。直列の解消=当てはまらない（候補は見送り）: main の成功 4 回（実行 49282791962 / 48818295318 / 48811851535 / 48698427507）と定時の全件 49373945636 で、いちばん重い工程は test (3.15) の pytest 12〜17 秒・Locked development の pytest 6〜23 秒と小さく、ジョブは resolve-vendor 10〜14 秒・test 22〜46 秒・portability 19〜52 秒ですでに同時に走っている。残る直列は changes → resolve-vendor → test → failure-identity だが、test は resolve-vendor の vendor-snapshot を download して再生成後のバイト列で走る実依存（docs/vendor-automation.md の「1 回だけ解決して全ジョブが同じ snapshot を試す」設計、ascii_artist も同じ形）なので、needs は外さなかった（手元の recreate は変更 0 件で check と同じバイト列になるが、設計の変更は所有者判断）。baseline と test の二重 pytest=当てはまらない（resolve-vendor は再生成と証跡だけ）。保管・キャッシュ=実施（72244f0cb4298dc3090daed21e30e96ab2c4c27f）: test (3.15) は cp315 の wheel がない PyYAML 6.0.3 を毎回ソースからビルドしていた（ビルドだけで 7.6〜11.1 秒、pytest の工程は 3.15 が 12〜17 秒・3.12 が 5〜6 秒）。何も入れない resolve-vendor と test (3.15) が setup-uv の同じキーを使い、完全一致で当たると保存されないためビルド済みの wheel が一度も入らなかった（旧ハッシュでは 1670 バイトの空のキャッシュ）ので、test の setup-uv に cache-suffix: test を足して専用のキーにした。push 後の実行 49524816557 はキーが新しい回で、test (3.15) は当たらずにビルドして 1.3 MB を保存（pytest の工程 14 秒、実行全体 85 秒で変更前の空いている回 81〜85 秒と同じ）。効果は未計測: 次の全件実行（毎日 19:30 UTC の定時か次の push）で test (3.15) の「Record native pytest outcomes and JUnit」が 3.12 並みの 5〜6 秒になるか、ログに Building pyyaml が出ないかを確かめるのが次の一手（手元の uv 0.11.32 では prune --ci 後も wheel が残り入れ直し 0.29 秒。CI の uv 0.13 系と Python の修正版が上がったときの再利用は未確認、follow-main の検査は元のキーのままでビルドが残る）。ほかの観点は前回と同じ: 原因の出力（reusable-junit-identity と producer-failed、5 報告を宣言）・並列（Python 2 版と OS 3 種の matrix）・時間の素材（各ジョブの JUnit）・変更検出・cli_args / xprobe の vendor は使用済み、PythDRagoras・SakAnalytics・ONTO・NagoyAction・CCCC の CI 宣言と OLNM 入口は未使用で当てはめ先は未確認、hosted の timing.json は未取得。残る候補: Locked development の 3 OS は Node 26 を用意せず Node 対応 2 件を常に skip（96 passed・3 skipped）しているのを実行させるか、docs/vendor-automation.md の「every OS/Python job downloads」が portability に当てはまらない記述を直すか。

## CIRF-OneLaunchNumerousModules

- 🕒 最終確認: 2026-12-15T12:05:44Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: 6aafd771dcf2b8cc3721617801eb921fd4d59d43
- 📝 メモ: 直列の解消=解消した: test ジョブの通常テストは 1 本の pytest が全ファイルを直列に走らせ、main の push 4 回（実行 49513987496 / 49506471457 / 49502323985 / 49497143652）で 38 / 49 / 45 / 53 秒・ジョブ 78 / 85 / 102 / 91 秒と最も重い工程だった（ほかのジョブは 6〜28 秒ですでに同時、failure-identity の needs は結果への実依存）。手元の JUnit（2 コア、合計 45.4 秒）で tests/test_input_assistance.py 17.4 秒と tests/test_docs.py 8.1 秒が 56% を占めたので、この 2 ファイルを既存の native background の形で別工程（id shell-tests-long、reports/junit-long.xml）に分け、残りと同時に走らせた（一時フォルダ・OLNM_HOME・UV_TOOL_DIR はテストごとに別、ポートなし、JUnit は別ファイル、手元で 139 件の名前と結果が分ける前と一致）。変更後の実行 49535389786（緑、1 回だけ）は長い方 22 秒・残り 19 秒（同時）で待ち 22 秒、ジョブ 68 秒（この回は zsh 導入が 22 秒と長め）、実行全体は 102〜130 秒 → 98 秒。failure-identity の expected-reports に junit-py3.x/junit-long.xml を足し、契約テスト tests/test_fleet.py と README を同じコミットで合わせた（NagoyAction actionlint --rfp は Node 26.15.0 で findings 0 件）。前回の候補（zsh 導入を Node / uv の用意と重ねる）は所有者側の 6cab795（#100）で実施済み。未確認: CI の JUnit 成果物の中身は取得できず件数は手元だけ、横断監査（PR・日次）が digest で読む junit.xml は長い 2 ファイルを除いた分になる、PR・日次の経路での秒数は未計測。ほかの観点: 命題・条件（PythDRagoras）、概念（ONTO）、原因（failure-identity + producer-failed）、保管（CCCC nano_apt）、入口は使用済み、SakAnalytics は当てはまらない、EoRR junit_timing の出力内容は未確認、baseline と test の二重実行は vendor-locked ジョブがなく当てはまらない。次の一手: push では live 検査（12〜18 秒）が junit.xml を読まないのに通常テストの後に直列なので、横断監査の有無で工程を分けて重ねられるかを確かめる（未実装）。

## CIRF-ONTO

- 🕒 最終確認: 2026-12-15T12:57:44Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: 2bfc24dcc9fbd0e8afa6434a0f00dcc35a685192
- 📝 メモ: 直列の解消=当てはまらない: main の push 4 回（実行 49544132234 / 49467099136 / 49433847456 / 49281968802）で consumer (3.12) 13〜22 秒・consumer (3.15) 18〜26 秒・Python result parity 7〜10 秒・actionlint 6〜15 秒はすべて同時に始まり、工程は最長でも「Test all API roles once and publish native JUnit」の 3〜6 秒、needs は failure-identity（15〜18 秒）が 3 ジョブの結果と JUnit を読む実依存だけで、依存のない直列待ちはない。実行全体が 42〜50 秒でなく 131 秒・206 秒になった 2 回はランナー待ち（consumer (3.12) の開始が作成から 86 秒・99 秒後）で、ci.yml では縮められない。Pages（build 16〜17 秒 → verify 33〜41 秒 → deploy 10〜12 秒）も成果物を受け渡す実依存で、親の reusable-pages-static の持ち物。ほかの観点: baseline と test の二重 pytest は vendor-locked ジョブがなく当てはまらない、3.12 と 3.15 の全 pytest は版ごとの別命題、原因の出力は使用済み（失敗実行 48809382224 で失敗工程名と junit-py3.12 / failure-identity / investigation / handoff が再実行なしで残っていた。fail-fast: false を入れた 2bfc24d 以降は main の失敗がなく、片方失敗時の挙動は未計測のまま）、判定の母集団は直近 300 件で Shared Python API が schedule 100 件すべて成功・push 59 件中失敗 1・PR 51 件中失敗 3 と取消 1 で、REST の event で分けて読めるので追加の集計は不要、時間・命題条件（pythlib/conditions.py の呼び出しは tests/test_onto_path.py のみ）・保管・概念は各レグ 30 秒未満で減らせる試行がなく見送り、入口は OLNM の onto あり。今回の実装なし。次の一手: main で consumer が片方だけ失敗した回が出たら、もう片方の結論と JUnit が残ることを実行 ID で確かめる。

## CIRF-OnTautoLogy

- 🕒 最終確認: 2026-12-15T13:38:48Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: 53fe4d5607ecc47153e42426c32b548de40ae105
- 📝 メモ: 直列の解消=解消した（53fe4d5、所有者が 2026-12-15 にこの形を承諾）: graph-exchange は push と定時では test の出力を使わないのに、PR の経路分類が test ジョブ内にあったため needs: test で待っていた。変更前の main の push 4 回（実行 49544096884 / 49517768891 / 49281958346 / 49250327043）は changes 3〜8 秒 → test (3.15) 68〜83 秒 → graph-exchange (3.12 / 3.15) 41〜51 秒 → failure-identity 15〜27 秒の直列で、ランナー待ちのない 49250327043 が全体 162 秒。分類（suite_paths）を changes ジョブへ移して PR でも走らせ、graph-exchange の needs から test を外した。変更後の実行 49552739065（緑、1 回だけ）は test 85 秒（うち「Run tests with native JUnit」62 秒、変更前は 41〜58 秒）と graph-exchange 41 / 43 秒が同じ時刻に作られて同時に走り、全体 126 秒（162 秒から 36 秒減。別ランナーなので pytest 工程が伸びた理由は取り合いではなく、ばらつきかは 1 回では不明）。いまの最長経路は changes → test → failure-identity。契約テスト tests/test_fleet.py は同じコミットで新しい構造に書き換え、failure-identity の needs・producer-failed・expected-reports・権限は変えていない。変わった挙動: PR に changes ジョブが 1 本増え、graph-exchange は test の成否を待たずに走る。未観測: PR の経路（次の PR で changes → test / graph-exchange が同時に始まること、docs だけの PR で工程が飛ぶこと）と、定時実行。test 内の pytest 1 本は準備に約 25 秒かかるのでレーン分割は当てはまらない。ほかの観点（変化なし）: 二重 pytest は vendor-locked ジョブがなく当てはまらない、命題条件（PythDRagoras conditions / set_cover_min）・概念（ONTO）・原因と時間（reusable-junit-identity・producer-failed・timing.json）・保管（CCCC nano_apt・uv キャッシュ）・入口（olnm ontautology）は使用済み、SakAnalytics は ci.yml では未使用で効果は未確認。3.12 の床が落ちると 3.15 の全テストと JUnit が出ない件（a53676b → d092a08 で取り消し）は所有者の判断待ちのまま。次の一手: 次の PR の実行で PR の経路を確かめ、push の実行をあと 2〜3 回読んで 126 秒前後が続くかを見る。

## CIRF-PySaiyanWeBoo

- 🕒 最終確認: 2026-12-15T13:28:31Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: b7d7a1f60a9a84da723bbdef579cb7197c6ad0a6
- 📝 メモ: 直列の解消=解消済み（別の作業者の b7d7a1f、今回の実装なし）: 前回の候補だった Local Gradio DOM の「Pages in Chromium」と「Pylab retention 60 cycles」の直列（1 ジョブで実測 17 分 44 秒）は、matrix lane: [browser, retention] の 2 レーンに分かれていて、main の push 4 回（実行 49546096396 / 49544055395 / 49531456352 / 49526272871、すべて緑）で browser 507〜569 秒（うち Pages in Chromium 390〜456 秒）と retention 540〜575 秒（うち 60 サイクルの工程 488〜527 秒）が同時に走っていた。いま push 全体を決めているのは retention の 1 工程で、60 サイクルを順に回すヒープ計測なので分けられず、browser 側の Pages in Chromium を割っても全体は縮まないため、これ以上は当てはまらない。CI は changes 11 秒 → Vendor locked baseline 12〜18 秒 → tooling 138〜176 秒（Run pytest 133 秒）→ failure-identity 16〜24 秒で、tooling が baseline の検証済み vendor 成果物を受け取る実依存。baseline はもともと再生成と証跡だけで二重 pytest は当てはまらない。Platform matrix は 5 レーン同時で最長 firefox / desktop 392 秒（Photo studio 230 秒＋BrowserTestKit probe 127 秒が同じジョブ内で直列）だが、全体は Gradio DOM のほうが長いので候補どまり（短縮は未計測）。ほかの観点（前回から変化なし）: 命題・判定・概念・保管・原因の出力は使用済み（ci_checks.py が PythDRagoras conditions・SakAnalytics・yourself・ONTO・CCCC を取得、failure-identity に producer-failed、nano_apt と apt / uv キャッシュ）、OLNM 入口は当てはまらない。gradio-dom.yml は collector がなく、Pages / retention が赤のとき再実行なしで原因まで読めるかは未確認のまま。開いている PR #513 は作業中（検査の実行中）で、main も今日だけで複数の作業者のコミットが続いているため触っていない。次の一手: Gradio DOM が赤になった回が出たら、build/gradio-dom の証跡だけで原因まで読めるかを実行 ID で確かめる。

## CIRF-PythDRagoras

- 🕒 最終確認: 2026-12-15T13:29:05Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: 5c09a8af9499db6908b33c5a363d955cc40888b8
- 📝 メモ: 直列の解消=当てはまらない: main の push 4 回（実行 49546172454 / 49544092101 / 49282619252 / 49279924145、すべて緑）で Vendor dispatch 18〜23 秒・Python result parity 10〜15 秒・changes 4〜7 秒は同時に始まり、pytest (Python 3.x) 36〜49 秒（うち「Test with JUnit」18〜25 秒）と actionlint 16〜20 秒は changes の product_changed / workflow_changed を読む実依存、failure-identity 13〜19 秒は全ジョブの結果と JUnit を読む実依存で、依存のない直列待ちはない。全体はランナー待ちがなければ 73 秒（49279924145）、待ちが重なると 201〜409 秒（49544092101 は failure-identity の開始待ちだけで 255 秒）で、ci.yml では縮められない。baseline と test の二重 pytest は vendor-locked ジョブがなく当てはまらない（下限 3.12 は Aoi なしで動く 2 本だけで全件とは別命題）。原因の出力は使用済み（a09b26b で follow-main の候補の JUnit、5c09a8a で junit-py3.12 を既存の収集へ。落ちたときの経路は CI では未観測のまま）。前回未確認だった観点: 入口は OLNM の olnm.py に pythdragoras の委譲があり使用可、SakAnalytics は vendor 済みだが ci.yml と scripts/ci_checks.py からの呼び出しはなく、ジョブの命題宣言（自前の conditions / set-cover）も CI では未使用で、5 ジョブ・各 50 秒未満では外せる重複した試行がないため見送り、ONTO・CCCC の再利用も同じ理由で当てはまらない。今回の実装なし。次の一手: テスト本体の unittest.TestCase と docs の実行例を pytest に寄せるかは所有者の判断待ち、main で赤が出たら junit-py3.12 と follow-main の収集経路が再実行なしで原因まで届くかを実行 ID で確かめる。

## CIRF-QueRyu

- 🕒 最終確認: 2026-12-15T13:57:25Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: db972490aea402ba04920264def661e4a6660664
- 📝 メモ: 直列の解消: 実施済み（db97249）で、今回 3 回分の工程時間で実測できた。changes 開始→pytest ジョブ生成は、変更前（changes→resolve-vendor の直列）19/15 秒（49255770748/49112635011）、変更後（並走）6/11/5 秒（49544138693/49490222544/49545535506）で、取り消さず残す。全体の壁時計はランナー待ち（1 ジョブ 47〜253 秒）が支配的で 374〜403 秒のままなので「全体が速くなった」とは書かない。残る重い工程は pytest 8〜12 秒（ジョブ 23〜34 秒）・actionlint 20 秒・failure-identity 13〜20 秒で、これ以上の直列の解消は当てはまらない（resolve-vendor は 2 レーンに同じ SHA を渡すための 1 段）。今回の実装なし。12-15 07:41 の定時（49490222544）は failure-identity を含め緑で、#145 の対処を確認。12-15 の #147（0150c7a）で日次の定時は test・resolve-vendor が follow-main（56 秒）の後ろに直列になったが、検証済みの結果コミットと tree を受け取る実依存なので解消の対象外。候補（未計測・小）: 日次の定時では follow-main の check（3.15 の全 pytest 21 秒）と test の 3.15 レーンが同じ tree を走らせる二重になりうる。ほかの観点: 入口は scripts/ci_checks.py（cli_args）、原因の出力は reusable-junit-identity（EoRR）、依存の同定は gh_identity、絞り込みは classify-changes、保管は vendor/cacherecycle.py を使用済み。PythDRagoras の命題宣言・SakAnalytics の集計・ONTO は CI では未使用で、全 pytest が 10 秒前後のため集合被覆の効果は小さい見込み（未確認）。次の一手: 12-16 07:30 の定時（#147 後の初回）で follow-main→test の直列の秒数と、3.15 の二重が実際に同じ tree かを読む。

## CIRF-SakAnalytics

- 🕒 最終確認: 2026-12-15T14:57:21Z
- 🏷 判定: ⚪ 見送り
- 🔗 コミット: —
- 📝 メモ: 直列の解消: 当てはまらない（再確認）。main a064de5 までの push 実行 4 回（49563076441 / 49545829177 / 49544087674 / 49539871343）で、resolve-vendor 5〜17 秒の後に pytest ジョブ 51〜58 秒（うち pytest 工程 31〜39 秒、#158 の前は 38〜49 秒）・Vendor dispatch 23〜35 秒・actionlint 22〜25 秒が並列、parity 8〜15 秒は独立、collect 12〜17 秒が最後で、待ち行列のない実行は全体 86〜91 秒（残りの 229〜291 秒はランナー待ち）。12/15 の #159・#160 で 07 時の定時実行は parity・resolve-vendor・pytest・Vendor dispatch が follow-main（旧構造の 49485941619 で 82 秒、うち候補の全 pytest 検査 44 秒）の後に直列になったが、検査対象を follow-main の出力（result-commit-sha と result-tree-sha）に合わせるための実際の依存で、tests/test_fleet.py が契約として固定しているので解消しない。新構造の 07 時の実行はまだ無く、全体の秒数は未計測（旧構造は 106 秒）。命題: follow-main の検査（Python 3.15）と test ジョブ（Python 3.x）は同じコミット・ツリーで全 pytest を走らせるが Python の版が違い、親も result-tree-sha を「full CI coverage ではない」としているので二重ではない（3.x が実際に解決する版は未確認）。baseline（vendor-locked）ジョブは無く「許可」は当てはまらない。原因の出力は候補側の JUnit も follow-main-failure-identity で別に残る形になり使用中、判定は自リポジトリが提供元、保管は cacherecycle を使用中、概念と OLNM の入口は未確認。次の一手: 12/16 07 時の定時実行で新構造の全体秒数と follow-main → pytest の待ちを測り、旧構造より大きく伸びていれば所有者の判断材料として書く。

## CIRF-SciSeqInfSuites

- 🕒 最終確認: 2026-12-14T14:13:43Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: 5aecafedd827909a2105c605672d694545f90131
- 📝 メモ: 直列の解消=解消した: test ジョブで pytest（48〜80 秒）の後に待っていた stdlib unittest（27〜46 秒）を Actions ネイティブの parallel グループ 1 つにまとめ、同じ工程の合計が 3.15 レーンで 117 秒（75+42、実行 49303664495）→ 80 秒、3.12 レーンで 82 秒（51+31）→ 38 秒、ジョブは 152→110 秒・94→49 秒（変更後は実行 49305275587 の 1 回だけ。3.15 では取り合いで unittest が 42→60 秒に伸びたが合計は短い）、JUnit 4 本と failure-identity は従来どおり残り、契約テスト tests/test_fleet.py は同じコミットで新しい構造に書き換えた。ほかの観点: 原因の出力は failure-identity（producer-failed つき）を使用済み、保管は uv キャッシュと CaChereCyCle の提供元を使用済み、命題（pytest と stdlib unittest が同じ 818 件を 2 回走らせている重複を PythDRagoras set-cover で外せるか）・判定（SakAnalytics）・時間（EoRR junit_timing）・概念・入口（OLNM）は未確認。次の一手: 変更後の実行をあと 2〜3 回読んで秒数を確かめる、test の needs: vendor-lock（10〜14 秒の待ち、データ依存なし）を外せるか契約と合わせて検討する、同じ 818 件の二重実行を命題で整理する。

## CIRF-TalkCompress

- 🕒 最終確認: 2026-12-15T14:01:33Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: 14b2b9cb012662781d6cf440662797f06846e6e9
- 📝 メモ: 直列の解消=解消した（14b2b9c）: test ジョブの「Test with JUnit」は全件を 1 プロセスで直列に走らせ、変更前の main の push 4 回（実行 49544152039 / 49373643120 / 49360262027 / 49340462535）で 209 / 254 / 165 / 180 秒・ジョブ 222 / 268 / 179 / 196 秒と最長経路だった（parity 26〜33 秒、browser 35〜59 秒、actionlint 約 25 秒はすでに同時）。test ジョブを matrix lane: [main, heavy] に分け、全件実行のときだけ重い 6 ファイル（test_roundtrip_reaudit / test_final_pass_guards / test_paragraph_roundtrip / test_pd_corpus_extended / test_morpho_articles / test_roundtrip_gates）を別ランナーで同時に走らせた（差分で絞った実行は main の 1 レーンのまま）。変更後の実行 49557069739（緑、1 回だけ）は同じ工程が main 98 秒・heavy 89 秒（同時）、ジョブ 115 秒・101 秒、実行全体は 216〜299 秒 → 155 秒。手元（Python 3.15.0b4、2 コア）で全件 6500 件と main 3326 件＋heavy 3175 件が重なり 0・名前と結果すべて一致（tiktoken の o200k_base を取得できず 799 件は両経路で同じく失敗。成功での一致は CI の緑と、収集が 2 本の報告を受理したことで確認、CI の JUnit 本体はこの実行環境から取得できず件数は未照合）。JUnit は junit-py3.15 と junit-py3.15-heavy に残り、failure-identity の expected-reports に heavy を足した（needs・producer-failed・権限は変更なし）。ONTO 履歴の checkout と onto-snapshot-history・uv キャッシュの保存は main レーンだけ。契約テスト tests/test_ci_python_matrix.py は同じコミットで書き換え、2 レーンが全ファイルを過不足なく分ける検査を足した。ジョブ名は「pytest (Python 3.15, main / heavy)」に変わった（ブランチ保護なし）。ほかの観点（変化なし）: 二重 pytest は vendor-locked ジョブがなく当てはまらない、時間（timing.json）・原因の出力（reusable-junit-identity、producer-failed）・変更分類（ci / svg）・概念（vendor/onto.py）・保管（CCCC nano_apt、setup-uv キャッシュ）・cli_args は使用済み、PythDRagoras の conditions / set-cover・SakAnalytics・OLNM 入口は ci.yml では未使用で効果は未確認。次の一手: push の実行をあと 2〜3 回読んで 155 秒前後が続くかを見る。main レーンが 98 秒と長めなので、CI の timing.json が読めるようになったら test_tense_matrix（手元では取得失敗で実測できず）の位置を見直す。

## CIRF-TaxOntOy

- 🕒 最終確認: 2026-12-14T16:57:05Z
- 🏷 判定: ⚪ 見送り
- 🔗 コミット: —
- 📝 メモ: 直列の解消は当てはまらない: main の push 実行 4 回（49281990087 / 48881019983 / 48818227582 / 48811802417）で Python result parity 9〜11 秒・test 25〜36 秒（最重の pytest 工程 14〜22 秒）・actionlint 7〜27 秒は needs なしで独立に走り、全体 56〜424 秒の差はランナー待ちで工程の直列ではない（定時の follow-main→test は test が follow-main の生成コミットを検査する実依存）。原因の出力は EoRR failure-identity（producer-failed 宣言つき）と生 JUnit 保管、入口は scripts/ci_checks.py と親の再利用ワークフロー（actionlint --rfp / follow-main / compare-python-results）で使用済み、命題・判定・保管は 124 テスト 1 工程 20 秒前後では減らす試行がなく当てはまらない、テスト単位の時間（junit_timing）は未確認。次の一手: pytest 工程が 60 秒を超えたら junit_timing で重いテストを特定してから再訪、実装なし。

## CIRF-TopOntoLogy

- 🕒 最終確認: 2026-12-14T15:58:42Z
- 🏷 判定: ⚪ 見送り
- 🔗 コミット: —
- 📝 メモ: 直列の解消: 当てはまらない。main 8f56c71 は緑・開いている PR なし（直近 100 実行で失敗は 12/11 の push 2 件のみ・再実行 0）。push の成功実行 4 回（49281873538 / 49124397818 / 49120573935 / 48992117379）で test (3.x) 71〜112 秒・Python result parity 10〜34 秒・actionlint 6〜20 秒は同時に始まり、failure-identity の collect 12〜22 秒だけが最後、test の needs: follow-main は日次に候補 SHA を受け取る実依存（日次 49162460111 は follow-main 34 秒→test 84 秒）。重いのは test の「Run tests with native JUnit and coverage」1 工程 61〜94 秒だけで後続の inference / regenerate / taxontoy-table は各 4 秒未満、中身は coverage 付きの単一 pytest なので、分けるには pytest-xdist の追加か matrix 分割と coverage combine・expected-reports・tests/test_fleet.py の契約の書き換えが要り、ジョブ準備に対して得が小さく見送り（未計測）。時間: 手元（2 コア、coverage なし）で 294 passed・5017 subtests が 42.3 秒、最重は tests/test_onto_relocation.py::test_cli_rejects_old_layout_dependency 8.6 秒（xprobe relocation_probe を十数回、子プロセスを直列）で次点は 2.4 秒以下、hosted の timing.json は未取得。ほかの観点: 原因の出力は使用済み（failure-identity と follow-main-failure-identity、producer-failed つき。12/11 の 48809458819 は再実行なしで test_fleet の FAILED 行まで読めた）、命題・判定・並列は NagoyAction role_tests / checkout_scope_report・PythDRagoras・SakAnalytics を ci_checks.py とテストが使用、概念は ONTO 固定 SHA の実グラフ、保管は vendor の cacherecycle（expected の ccz アーカイブ）を使用、入口は scripts/ci_checks.py と cli_args、OLNM と yourself は未使用で未確認。次の一手: 同じ test_onto_relocation が test（3.x）と parity（3.12、工程 12〜18 秒）で 2 回走る分は対応下限の確認として意図されたもの（bdcf489）なので残し、relocation_probe の独立な観測を xprobe 側で束ねられるかを提供元で検討する（効果は未計測）。

## CIRF-xprobe

- 🕒 最終確認: 2026-12-14T17:58:09Z
- 🏷 判定: ⚪ 見送り
- 🔗 コミット: —
- 📝 メモ: main 54bafca は緑・開いている PR なし（main の push 直近 40 回は成功 38・失敗 2〔12/9・12/11〕・再実行 0）。直列の解消: 当てはまらない。成功した push 実行 4 回（49283298356 / 49189049166 / 48925977417 / 48919128510）で changes 5〜11 秒・Node-only 6 本 9〜59 秒・Vendor locked baseline 13〜17 秒・Python result parity 14〜22 秒・actionlint 6〜9 秒（49283298356 だけ setup-node が 140 秒で 154 秒、ランナー側の揺れ）は needs なしで同時に始まり、直列は test の needs: changes（5〜11 秒）と最後の failure-identity collect 15〜25 秒だけ。最重は pytest 3 レーンの「Test with branch coverage」1 工程で ubuntu 29〜33 秒・macOS 35〜54 秒・Windows 48〜58 秒（ジョブ 47〜90 秒）、同じジョブ内のほかの工程は各 5 秒以下。changes の選択結果を使うのは Windows / macOS だけで（scripts/run_coverage_tests.py は Linux では常に全件＋分岐網羅 90%）、ubuntu レーンは changes を待つ実依存がないが、外すにはジョブを分ける必要があり全体を決める Windows レーンは実依存なので見送り（未計測）。時間: 手元（54bafca、2 コア、網羅なし）で 1148 件＋2637 subtests が 25.4 秒、最重は tests/test_relocation_probe.py の 1 件 2.4 秒で、分ける重いテストはない（手元の Node が 22 のため Node 26 必須の 1 件だけ失敗、CI とは無関係）。原因の出力: 使用済み（自前の xprobe.py --junit による failures.json と、producer-failed つきの共有 failure-identity。失敗した 48809274823 / 48229596987 でも test-report-*・failure-identity・investigation・handoff の成果物が残っていた）。命題に近い選択実行は親の classify-changes と cli_args の suite_paths、入口は scripts/run_coverage_tests.py と cli_args・yourself・Ironmate xml_structure の vendor を使用済み。PythDRagoras・SakAnalytics・NagoyAction・OLNM・CaChereCyCle は ci.yml では未使用で、30 秒前後の 1 工程では減らす試行が見当たらず効果は未確認。次の一手: Windows の網羅つき工程が 90 秒を超えたら共有コレクタの timing.json で重いテストを特定して再訪、実装なし。

## CIRF-yourself

- 🕒 最終確認: 2026-12-14T19:04:57Z
- 🏷 判定: ✅ 実施済み
- 🔗 コミット: a3ca708b3c786f0b15fb24b05b0edac00409129b
- 📝 メモ: 直列の解消=解消した（工程の中の直列）: main の push 成功 4 回（49283310404 / 49188021848 / 48990949631 / 48930740207）で、ジョブは changes 5〜6 秒 → resolve-vendor 10〜20 秒 → test（3 OS の matrix で同時、43〜104 秒）→ failure-identity 14〜24 秒、runtime・TLS・parity は最初から同時で、resolve-vendor → test は vendor-snapshot 成果物の実依存なので needs は組み替えない。重いのは test の単一工程「Test with branch coverage」（ubuntu 17〜28 秒 / macos 33〜50 秒 / windows 41〜60 秒）で、手元の --durations では 22 秒中 12 秒が test_mutation_script_zero_survivors（37 個の変異体を子プロセスの pytest で 1 つずつ）だったため、scripts/runner_fingerprint_mutations.py を標準ライブラリの ThreadPoolExecutor（yourself.resource_facts の usable_cpus、上限 4）で同時実行にし、共有の書き込み先 .pytest_cache は -p no:cacheprovider で外した（一時フォルダと受領証は変異体ごとに別、ワークフローと契約テストは無変更）。実測: 手元でスクリプト単体 10.6〜12.5 秒 → 6.2〜6.4 秒、CI の同じ工程は変更後の実行 49367148869（緑、1 回だけ）で ubuntu 16 秒 / macos 13 秒 / windows 44 秒で、macos は短くなったが ubuntu と windows は変更前の幅の端〜内側なので効果は未確定。ほかの観点: 原因の出力は failure-identity と runtime-log-handoff（producer-failed つき）を使用済みで、直近 100 実行の赤 2 件（48809518069 push、48883803372 定時 follow-main）はどちらも証跡が残り再実行 0、入口と判定の材料は xprobe の受領証・cli_args を使用済み、保管は uv キャッシュを使用済み、命題（PythDRagoras）・判定（SakAnalytics）・時間（EoRR junit_timing）・概念・OLNM の入口は未確認。次の一手: 変更後の実行をあと 2〜3 回読んで 3 OS の秒数を確かめ（windows が縮まない・不安定なら取り消す）、windows の残り約 40 秒を JUnit の testcase 時間で特定する。
