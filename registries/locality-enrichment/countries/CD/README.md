# Democratic Republic of the Congo (CD / COD)

## Civil administrative hierarchy and health hierarchy are distinct
The Institut Géographique du Congo hierarchy submitted to UNGEGN in 2021 distinguishes province, territory/city, sector/chiefdom/rural or urban commune, groupement/incorporated groupement/quartier, and village/street. The current COD-AB resource instead has levels 0–4 covering 1 country, 26 provinces, 165 humanitarian territory/city units (metadata says 145 territories and 20 cities), 519 health zones, and 9,566 health areas. All XLSX type fields are blank despite the metadata's type statement. XLSX releases generic COD dot P-codes with CD+digits source IDs; GRID3 December 2026 has its own opaque UID namespace.

## Source-specific payloads
- GRID3 Settlement Names v10.0, all 26 provinces: 136,755 records checked against exact source OID roster. 125,726 named publicly relevant locality points admitted. Excluded three IPIS records due to different licensing; 11,026 other records in camp/farm/mine/other uncertain categories excluded. Six allowed source types are retained without translating or inferring official status. 26 province shards permit scoped queries. Verified 125,726 exact GRID3 zone UID/name tuples; 125,554 exact unique area UID/name tuples, 140 ambiguous area UIDs, 32 missing UIDs. 118,021 unique normalized OCHA province+zone name candidates, 115,426 unique province+zone+area candidates. Not P-code equality or geometric assignment. No civil assignment attributed from a health zone or health area.
- RGC 2017 Localite_p: 30,259 historical locality points admitted from 30,272 source rows, 13 excluded (12 missing/undecodable primary names, one extreme coordinate sentinel). World Mercator WGS84 ellipsoid inverted to WGS84 coordinates; original source record number, P-code, groupement code, source province/territory/collectivity/groupement and name retained. 9,778 have groupement labels.
- Comparison: 5,378 unique exact-name+explicit-province+2 km RGC candidate links, including 2,953 historical groupement label candidates; 30 ambiguous near matches retained as ambiguity counts, not merged. 611 historical RGC rows match a CENI four-part civil name tuple. No current official point assignment is asserted.
- 2015 Ministry of Budget historical fiscal geographic taxonomy: 1,596 observations, source code 131300 conflicting labels (both retained), missing prefix parent 131100 (11 child observations), 2 children with ambiguous prefix parent, type/code conflicts 060400 and 060401. No fabricated corrections.
- CENI corrected 2024 cartography: 118 unique Groupement/Quartier administrative-name tuples across Masi-Manimba and Yakoma. No voting places or individual political data retained. Not national coverage.

```bash
python -m localities.drc_localities verify
python -m localities.drc_localities search --province Haut-Lomami --health-zone Kayamba --name Mpungue
python -m localities.drc_localities search-rgc --province Kwilu --territory Bagata --name Mpene
python -m localities country verify --country CD
```
Name lookup requires province; RGC civil lookup requires province and territory. Result status distinguishes unique source candidates and ambiguity. Separate source-license data files and their checksums, exact download URLs, source versions, metadata mismatches and coverage limitations are in metadata.json. The current legal ADM4 polygon coverage remains unresolved; geoBoundaries provides ADM1/2 only in verified endpoint metadata. Source ZIP polygons not acquired (333 MB); spatial join is not claimed.

### Reproduction
The source receipt metadata pins URL, byte size/hash and source version. The intake-only builder uses openpyxl (not a runtime dependency), with explicit opt-in:
```bash
PYTHONPATH=. python scripts/build_drc_priority.py --source-dir /path/to/pinned-source-cache --apply
```
Cache inputs: `cod-ab.json` (HDX package_show), `cod_admin_boundaries.xlsx`, GRID3 ArcGIS search results `settlements-arcgis.json`, `zones-arcgis.json`, `areas-arcgis.json`, ordered source OID roster `settlement-ids.json`, `settlement-pages/0000.json.gz` ... `0068.json.gz` (2,000 source FeatureServer features per page, final 755; source fields and WGS84 geometry), `zones-attrs.json`, `areas-attrs.json` (source attribute-only lists), `nomenclature.pdf` and `geo-2015.txt` (pdftotext -f 56 -l 74 -layout), `ceni-2024.pdf` and `ceni-2024.txt` (pdftotext -layout), `rgc-localite.zip`. Retain each upstream snapshot; do not substitute a different source vintage to rebuild a pinned release. Offline validation uses the published data and checks all recorded point conversions/candidate links without network access.
