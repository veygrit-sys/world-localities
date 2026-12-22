# ワシントン D.C. の住所点を版固定で配布する

リポジトリの直下から Python 3 の標準ライブラリだけで実行できる。ネットワーク接続は不要。

```sh
python3 scripts/dc_snapshot_manifest.py > manifest.json
```

入力の既定値はリポジトリ内の `localities/open_reference`。別の場所に置いた場合は `--root /path/to/open_reference` で直下に `us/citywide` があるディレクトリを指定する。
`manifest.json` の各 `files[].path` はこのルートを基準とする。配布時はこの相対パスを保ち、gzip 8 個と生成したマニフェストを一緒に渡す。

対象は [District of Columbia, Office of the Chief Technology Officer (OCTO) の Master Address Repository](https://opendata.dc.gov/datasets/DCGIS::address-points)（[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)）。2026-11-21 UTC に取得した全量から有効な住所点 141,189 件を抽出し、MAR ID 順に分割・圧縮した版を使用する。取得日は UTC の日単位で記録し、出典、選択条件、原資料のハッシュは `provenance` に残す。CSV の座標は列名で取り出し、OGC:CRS84 の経度・緯度の順に `LONGITUDE`、`LATITUDE` を使う。CSV の列順とデータは変更しない。

版 ID は `us-dc-mar-20261121-dcd4730c9e70-v1`。固定した `citywide.json` と各 gzip のバイト数・SHA-256、展開した各 CSV の SHA-256 が一致した場合にのみ出力する。失敗時は終了コードが非ゼロになる。元ファイルの改行や圧縮形式を変更せずに再確認すること。新版への移行時は出典、ライセンス、件数、列定義を確認し、別の版 ID で配布する。
