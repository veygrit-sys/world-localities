# 国・地域台帳の空白補完（2026-12-23）

250収集コードのうち、旧国別台帳で住所形式だけだった7コード（AQ CD CR CU MA MG NG）と、限定観測だけだった3コード（BM GL PM）について、公開GeoNames原典ZIPを取得・保存した。

| 指標 | 更新前 | 更新後 |
|---|---:|---:|
| 原典レイヤーあり | 240 | 249 |
| 限定的な観測 | 3 | 1（AQ） |
| 住所形式のみ | 7 | 0 |
| 地理参照レイヤーのある管理コード | 243 | 250 |

250は収集対象コード数であって主権国家数ではない。**地名の原典参照があることと、全国の住所・道路・郵便番号・配達可能性の完全性は別。**

| コード | 地名等 P | 行政区画 ADM | その他行政 A | 基地 S | 未解決の親 |
|---|---:|---:|---:|---:|---:|
| AQ | 34 | 0 | 1 | 118 | 0 |
| BM | 31 | 11 | 1 | 0 | 0 |
| CD | 37,237 | 421 | 14 | 0 | 170 |
| CR | 5,901 | 564 | 1 | 0 | 1 |
| CU | 16,082 | 185 | 2 | 0 | 58 |
| GL | 255 | 23 | 3 | 0 | 36 |
| MA | 46,946 | 2,589 | 83 | 0 | 990 |
| MG | 24,174 | 19,183 | 11 | 0 | 264 |
| NG | 61,429 | 3,976 | 39 | 0 | 374 |
| PM | 13 | 2 | 1 | 0 | 0 |
| 計 | 192,102 | 26,954 | 156 | 118 | 1,893 |

443,546原典全地物から219,330件を検索用に決定的変換（A/P全件、AQのみSTNB・STNMを追加）。原本は合計約12 MBで、変換CSVを重複格納せず必要時に再生成。国別ZIPの取得時点・SHA-256、変換後全行ダイジェスト・内訳を各metadata.jsonに固定した。原典の別言語タグなしの名称は翻訳済みと扱わない。住所候補191,296件は共通のGeoNames地物種別による候補であり、個別の配送先の実在や利用可能性を認定しない。

AQは基地・地名参照のみで、全件を住所候補から除外。現行の基地運用・基地別輸送手続と民間配達可否は不明。MA/EHなど、原典の国コード・代替国コードはそのまま保持し、境界・主権の認定を行わない。未解決親1,893件、国スコープのみ358件、ADM1未解決地名646件は推測補完しない（互いに重なる指標）。詳細な難所・次の作業は[機械可読台帳](gap-register-20261223.json)。 既存台帳を含む行政階層・出典版の見直し88コードについては、各コードの原典別の記録値と課題を[追加の精査待ち一覧](hierarchy-review-queue-20261223.json)に保存した（メタデータ点検であり、88コードの全行再検証ではない）。

## 利用・再検証（オフライン）

リポジトリルートから次を実行する。

```bash
python -m localities country inspect --country NG
python -m localities country verify --country NG
python -m localities.geonames_supplement verify
python -m localities.geonames_supplement search --country CD --text Kinshasa
python -m localities.geonames_supplement search --country CR --level 2
python -m localities.geonames_supplement search --country AQ --kind station_reference
python -m localities.geonames_supplement search --country NG --text Abuja --candidates-only
```

検索は原典の名称・ASCII名・タグなし別名の部分一致を返す。国コード、地物種別、行政レベル、ページングを指定できる。親の特定は既存共有処理（source admin codeが一意である場合のみ）に従う。元の住所文字列を外部サービスへ送信しない。

過去の地域別固定版（旧Africa・Caribbean・Central America等のscope/manifest/coverage）は変更せず、新しい日付の独立出典としてcatalog/modulesへ追加する。旧private原典を復元・転載したとはしない。CRの既存補足、MA/NGの境界参照、BM/GL/PMの限定的な行政観測は別出典として扱い、行数を合算しない。道路・番地・郵便番号・法定行政階層の再検証は継続課題。

[出典・ライセンス](NOTICE.md)
