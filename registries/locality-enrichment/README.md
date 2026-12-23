# Locality density and source precision supplement — 2026-12-23

This registry covers the **88 collection codes in the existing source-quality queue, including Western Sahara (EH)**. It does not remove or overwrite legacy observations. Morocco (MA) and EH remain separate collection namespaces; source boundaries/codes do not express a legal position about sovereignty.

- `geonames-delta.json.gz`: new and altered GeoNames A/P observations, parent evidence and absent source IDs (retained in the earlier layer).
- `hotosm-points.json.gz`: independent HOT/OSM named public settlement points and conservative cross-source candidate links. Exact normalized name (including retained aliases) and within 2 km, single candidate; never an asserted identical entity. Named locality points without a match are candidates for investigation, not proven novel addresses. Source-supplied ADM codes are retained separately; no conflation with GeoNames admin codes.
- `metadata.json`: source URLs, retrieval date, byte count/digest, baseline metadata digest, counts and coverage limitations. EH also retains the actual two source archives for deterministic replay. Other source ZIPs were parsed during intake; published derived payload checksums and baseline evidence are verified offline.
- CR: factual historical canton code crosswalk; NG: source-separated OCHA COD-AB P-codes, GRID3 operational wards and Lagos named settlement points. See country metadata and NOTICE for terms.

```bash
python -m localities.locality_enrichment verify --country EH
python -m localities.locality_enrichment search --country EH --text Laayoune
python -m localities country inspect --country NG
python -m localities country verify --country CR
```

The original sources are not certified address or delivery registries. A rise in unresolved parent count is explicitly retained, not hidden. New/changed rows, corroboration, and OSM points are separate metrics, not summable as unique addresses. Large HOT files and contradictory OSM identities are recorded in the quality queue rather than accepted blindly. Full street, building, postal routing and authoritative border verification remain separate work.

## DRC (CD) — civil and health namespaces

[DRC source details](countries/CD/README.md): GRID3 v10 settlement names, OCHA COD-AB health / humanitarian hierarchy, RGC 2017 civil label observations, the 2015 Ministry of Budget geographic codes, CENI 2024 Groupement/Quartier observations and conservative cross-source candidates. Current civil ADM4 boundaries and authoritative village assignment are not claimed.
