# World-localities 高速地名候補検索 2026-12-23
基準: main b91812811037d20d1d87643ebe76fc2742aca92c。既存住所入力補助・住所検証・翻訳・送り状変換・郵便番号索引は維持。新しい fast_places は国別の地名候補検索、範囲検索、別名、バッチ、限定誤記候補を扱う。住所点・番地・配達可否の確定には既存 validate を使う。GeoNames CC BY 4.0 の地域派生ファイルの出典は registries/africa/NOTICE.md、各 metadata.json と索引 meta を照合する。派生索引はローカルに生成しGitには入れない。

## 再現
Python 3.12、SQLite標準拡張RTree/FTS5。ルートから実行。GISは隣のチェックアウト（geo_snapshot.py の既存 publish/export を再利用）。オプション比較のみ marisa-trie 1.4.2、rapidfuzz 4.0.1、zstandard 0.25.0。
```sh
python -m unittest discover -s tests -p test_fast_places.py
python -m evaluation.fast_search_benchmark
python -m evaluation.fast_search_picker
PYTHONPATH=../GIS python -m evaluation.fast_search_gis
python -m evaluation.fast_search_oss
for n in 100000 1000000 10000000; do python -m evaluation.fast_search_scale "$n"; done
python -m localities.fast_places /tmp/ke.sqlite --build registries/africa/countries/KE/entities.csv.gz
python -m localities.fast_places /tmp/ke.sqlite --country KE --query Nairobi
```
検索候補には原典ファイル相対パス、原典ID、親ID、座標を返す。版は索引metaのSHA-256。GISの原典管理・取得コードをコピーしない。--root と --manifest を利用すれば既存GISの検査済み書き出しから構築可能。候補は常に未検証住所。新規索引生成は一時ファイルで行い成功時のみ置換。国別に個別DBを生成する運用が可能。既存インデックスとAPIを変更しない。

## 30候補の採否
|項目|判定・理由|
|---|---|
|1 FST|保留。FSTそのものは未測定|
|2 Double-array Trie|保留。MARISA圧縮Trieを別途比較|
|3 LOUDS|保留。実データの接頭辞索引に対して比較が必要|
|4 Roaring Bitmap|保留。候補集合積の負荷未確認|
|5 最小完全ハッシュ|保留。更新と未知キー照合の比較が必要|
|6 H3/S2|保留。RTreeとの境界比較が必要|
|7 RTree|採用。範囲検索と直線的な座標条件を比較|
|8 Hilbert|保留。空間局所性の測定が必要|
|9 Morton|保留。同上|
|10 階層空間分割|国別DB、国条件、RTreeで部分対応|
|11 Ngram|FTS5 trigram比較。今回の完全一致では不採用|
|12 Levenshteinオートマトン|保留。実装は限定編集距離1の全探索|
|13 ビット並列編集距離|RapidFuzz比較。高速だが追加依存のため任意候補|
|14 音韻|未実装。言語別評価が必要|
|15 Unicode|NFKC・casefoldの候補索引採用。原文保持|
|16 国別文法|既存 addressing プロファイル維持|
|17 重み付きFST|保留。OpenFst/Pynini未実行|
|18 階層グラフ|既存親ID参照維持。グラフ推論未追加|
|19 郵便番号|既存PostalPicker維持、SQL変更は遅いため却下|
|20 多言語同一性|原典の同一IDの別名を検索。異原典の統合は保留|
|21 mmap|SQLite 32MiB要求。実際の割当量は未計測|
|22 SIMD|RapidFuzz比較。SIMD有無は未測定|
|23 シャーディング|国別入力を独立DB化、全世界索引は未構築|
|24 適応キャッシュ|SQLiteページキャッシュのみ。適応方式未実装|
|25 ゼロコピー|SQLite内部に委ねる。Python出力はコピーあり|
|26 差分索引|国単位の置換と旧版維持。行差分・自動更新は未実装|
|27 Zstd辞書|通常圧縮比較済み、辞書版は保留|
|28 内容アドレス|GIS既存SHA-256を再利用|
|29 スナップショット|GIS既存publish/exportを実行し確認|
|30 人気順配置|未実装、実アクセス分布の評価が必要|

## OSS16候補
SQLite FTS5（比較実行、RTreeとB木採用）、libpostal（未実行）、MARISA Trie（比較実行、キーのみの圧縮候補）、RapidFuzz（比較実行、任意候補）、ICU（未実行）、CRoaring（未実行）、Tantivy（未実行）、H3（未実行）、S2 Geometry（未実行）、DuckDB（未実行）、Apache Arrow（未実行）、Zstandard（通常圧縮比較）、OpenFst（未実行）、Pynini（未実行）、ONNX Runtime（未実行）、fastText（未実行）。既存の標準ライブラリ依存を増やさない。

## AI・推論10機能
|機能|状態|
|---|---|
|国判定|明示国と複数国検索、新規推論未実装|
|言語判定|Unicode正規化のみ、分類モデル未実装|
|住所解析|既存 addressing を維持|
|順位付け|既存 address_ranker を維持、新索引は決定的候補順|
|誤記|限定編集距離1、候補上限超過で保留|
|転写|既存規則と原典ASCII名、未観測転写は生成しない|
|翻訳|既存 safe_translation 維持|
|同一性|同一原典IDの別名のみ|
|欠落補完|候補提示、未観測番地の補完は未実装|
|信頼度|候補専用フラグ、既存検証を維持、確率校正は未実施|

## 検証
機械可読実測は fast-search-results.json。実データ4国、40,282地名・96,407別名、320の完全一致クエリを線形探索と比較。同一候補集合320/320。正確性は原典候補再現性であり、現地住所精度ではない。原典圧縮2,034,245Bに対し派生DB12,668,928B。速度のため容量増。RSSは同一プロセスで双方実行した最大値で方式別ではない。FR/LUの既存索引345,620原典行・300クエリで結果一致、SQL集約案はp95約0.54→0.69msなので不採用。既存PostalPicker試験8個と新規試験2個を実行。GIS KEの6953候補を検証。OSSのキー単独比較でMARISAは小型だが別名から原典までの対応や空間索引は含まない。
7段階は10万、100万、1000万の合成キーのみ実行。1億、10億、30億、100億は未実行。現環境の容量制約を超える。世界250地域の住所網羅、国別AI、分散処理、既存APIへの統合、実地住所正解率については未検証。200問は研究課題として登録し、解答済みと扱わない。
