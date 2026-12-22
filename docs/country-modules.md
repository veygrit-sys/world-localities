# 国・地域別の更新と将来の分離

更新単位は国・地域コード、保管と原典固有処理の境界は `registries/` の各レイヤーです。国別に共通処理を複製せず、中央台帳から既存の処理を呼び出します。[実行方針と完了条件](implementation-strategy.md) に沿って更新します。

## 台帳の役割

| 台帳 | 管理すること |
|---|---|
| [catalog.json](../countries/catalog.json) | 250収集コードの保存先、物理ファイル参照、配布先、次の作業 |
| [modules.json](../countries/modules.json) | 国別の原典レイヤー、共有入力の抽出条件、NOTICE・原典・検査の対応 |
| [registry_catalog.json](../localities/registry_catalog.json) | 地域別領域と共有コードの構成 |

250コードは主権国家数や全国網羅済みの国数ではありません。バミューダ・グリーンランド・サンピエール島とミクロン島の行政名など、共有ファイル内の記録も国コードで選択します。住所形式しかない国、限定的な観測がある国、原典レイヤーがある国を区別します。

`catalog.paths` は物理ファイルの参照で、共有ファイル内の国の判定や単独配布の全依存を表しません。意味上の対応は `modules.layers` と `selector` を参照してください。`NA` はナミビアの文字列として保持します。

## 国別の確認・検証・復元

リポジトリのルートから実行します。

```bash
python -m localities country validate-catalog
python -m localities country inspect --country JP
python -m localities country verify --country JP
python -m localities country verify --country DE
python -m localities country verify --country BM
python -m localities country restore --country JP --output /tmp/JP-country-restored
```

`inspect` は原典レイヤー別に件数・記録された基準日・未解決・利用条件への参照を返します。観測行数を合算して一意住所数にしません。最新性・全国完全性・配達可能性の確認は別に表示します。

`verify` は許可済みのアダプターを使い、元の地域別検証・ハッシュ照合・国の選択を実行します。結果は台帳整合性、保存済み原典の同一性、行の再現性を区別します。レイヤーごとに検査範囲は異なり、未検査は `not_checked`、住所形式しかない国は全体を `unsupported` として返します。失敗・未対応は終了コードも失敗になります。

日本ではアジアの保存済みアーカイブ・変換行の再現と公式レイヤーの保存ハッシュ、ドイツでは欧州の保存ハッシュ・変換行の再現、バミューダでは限定的な行政名と原典参照を検査します。これらの成功は住所精度や配達可能性の証明ではありません。

`restore` は検査後に、明示した新しい出力先へ対象データと共有原典・NOTICEを展開します。元リポジトリや既存出力を上書きしません。出力は選択したデータで、サービス一式ではありません。

従来の `python scripts/country_modules.py validate` は保存パスの整合検査として維持します。国別一覧の同期は `python scripts/render_country_index.py --check` で確認できます。

## World-Profiles との照合

`profile-refs` は国別原典、住所書式、郵便観測の3台帳をオフラインで結合し、250収集コードの参照を JSON（`world-localities/profile-refs/v1`）で標準出力に返します。外部ファイルは任意です。

```bash
python -m localities profile-refs
python -m localities profile-refs --world-profiles /tmp/world-profiles.json
python -m unittest discover -s tests -p test_world_profiles.py
```

`world-profiles/v1` を渡すとコード集合の一致、ISO3の書式・一意性を検査します。`links.localities` があれば `inventory_state`、`address_template_source`、`postal_collection_status`、`distinct_codes` を照合します。不一致、住所書式の循環参照、台帳の国選択の不一致は終了コード2になります。

例えば AX は FI の基本書式を参照します。AX 固有の補正と原典の選択条件はそのまま残ります。`pending_source` や観測数0から郵便番号制度の有無は判断できません。配達可否は判定せず、原典の検査は引き続き `country verify` で実行します。

## 変更の影響と選択検査

`update-check` は固定した台帳間で、国別の原典件数と検索対象件数を原典別報告から再計算します。取得は行いません。既定では検査計画を返し、`--verify` を付けると原本を再生します。

```bash
python -m localities update-check --country FR
python -m localities update-check --changed-path registries/north-america/admin-seeds.json --verify
python -m localities update-check --source official-ba-postal-directory-20261118 --verify
python -m localities update-check --baseline /tmp/previous --world-profiles /tmp/world-profiles.json --verify
python -m localities update-check --resume retry_source
python -m localities update-check --all --verify
python -m unittest discover -s tests -p test_locality_update.py
```

- `--baseline` は前版の `countries/modules.json`、`addressing/profiles.json`、`postal/catalog.json`、`postal/sources.json` を同じ構成で置いたディレクトリです。住所書式本文、言語別の上書き、郵便原本の版・利用条件・件数を比較し、新旧の利用先を展開します。`lookup_delta` は前版なしの場合は null です。
- 原本やコードの変更は `--changed-path` でリポジトリ相対パスを列挙します。国の追加、共通コードや判定不能なファイルの変更では全件を検査します。`--country` は地域の検査と書式の継承先、`--source` は郵便原典IDとその利用国を指定します。いずれも反復指定できます。
- FR は12の継承先、北米の共有行政名ファイルは BM・GL・PM が対象です。郵便原典は同じ原本を一度だけ再生し、ハッシュ、行数、種別を照合します。全寄与原典を再生した地域のみ国別の異なる番号数を照合します。BA の保存済み556行は検索対象0行です。検索対象行があっても、個別番号への一致や配達可否は確定しません。
- [原典の復旧台帳](plans/source-recovery-20261124.json)のP1は `--resume retry_source`（再取得候補）、`permission_review`（許諾確認）、`extraction_review`（抽出確認）で作業を選べます。取得前に対象の `next_action` を確認し、許諾待ちを自動取得へ回さないでください。
- `verification.countries` には原典ごとの個別検査結果が残ります。書式のみの国は `unsupported` です。国別検査の失敗は終了コード1、入力・郵便原本・台帳の不一致は2です。選択検査後もリリース前の全原本再生と通常CIは維持します。

## 更新と品質の管理

1. `inspect` で保存済みの版・不足・次の作業を確認する。
2. 原典の取得日、原典基準日、公開条件、ハッシュを固定する。
3. 別の作業ディレクトリで変換し、追加・削除・所属・改称の差分を照合する。
4. `verify` と通常PRのオフラインCIを実行する。共通コード変更では関連地域も確認する。
5. 原典・NOTICE・品質記録を更新し、再現できる版を配布する。

台帳の `quality` は台帳追加で品質を引き上げないための未検証値です。実際の件数・未解決・検査結果は国別のレイヤーレポートに記録します。ライブ原典との最新性の照合は通常CIと分離し、未確認は不明のまま保持します。

## 大容量データの配布

既存の圧縮・分割データとGit履歴は維持します。新しい大容量原本や生成索引は、原典の利用条件を確認してから通常Gitと分けて配布します。

日本の先行実証では、明示した2つの保存済み出典レイヤーについて梱包・ハッシュ照合・別ディレクトリへの復元を確認しました。[バンドルの作成・検証・復元](country-bundle.md) と [実行証跡](../releases/countries/JP/bundle-verification.json) を参照してください。

`release_manifests` は実在する公開先を確定してから登録します。現在の日本バンドルの証跡はローカル往復検証で、公開リリースではありません。

公開配布のJSONには `schema_version: 1`、`country`、`version`、`data_schema_version`、40桁の `source_commit`、`notice_path`、`quality_report`、`artifacts` を記録します。各artifactは安全な `path`、HTTPSの `url`、バイト単位の `size`、`sha256` を必須とします。

`python scripts/country_modules.py validate-release --country JP --manifest releases/countries/JP/実際の版.json` は管理情報の形を検査します。実配布ファイルのダウンロード・ハッシュ・NOTICE同梱も別途照合します。

## 国別リポジトリへ分離するとき

原典・共有依存・利用条件・品質記録を国単位で一覧化し、別環境で取得・変換・検証・復元できることを先に確認します。共通コードの版を固定してから公開先と実在する配布を台帳へ登録します。

`storage.kind: external` の参照は40桁コミットに固定し、元と移行先の件数・ハッシュ・検索結果・権利表記を比較します。外部コードの自動実行や最新版への無条件の追随は行いません。形式変更とデータ削除は分離し、戻せる版を残します。
