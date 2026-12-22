"""Emit a verified snapshot manifest for the pinned D.C. MAR address points."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parents[1] / "localities/open_reference"
CITY = Path("us/citywide")
CATALOG_SHA256 = "dcd4730c9e70e29afd7cc033bc045c6f83af01739029a3c59a9340369b652722"


def checked_bytes(path, size, digest):
    with path.open("rb") as stream:
        data = stream.read(size + 1)
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"size or SHA-256 mismatch: {path}")
    return data


def manifest(root):
    catalog_path = CITY / "citywide.json"
    catalog = json.loads(checked_bytes(root / catalog_path, 4311, CATALOG_SHA256))
    shards = catalog.pop("shards")
    if [s["file"] for s in shards] != [f"points-{i:02d}.csv.gz" for i in range(1, 9)]:
        raise ValueError("unexpected shard list")
    day = catalog["retrieved_utc"]
    source = catalog["source_id"]
    files = []
    for shard in shards:
        path = CITY / shard["file"]
        data = checked_bytes(root / path, shard["bytes"], shard["sha256"])
        csv = gzip.decompress(data)
        if hashlib.sha256(csv).hexdigest() != shard["csv_sha256"]:
            raise ValueError(f"CSV SHA-256 mismatch: {path}")
        files.append({
            "path": path.as_posix(),
            "byte_size": shard["bytes"],
            "sha256": shard["sha256"],
            "hash_scope": "file",
            "csv_sha256": shard["csv_sha256"],
            "rows": shard["rows"],
            "first_mar_id": shard["first_mar_id"],
            "last_mar_id": shard["last_mar_id"],
            "source_id": source,
            "source_version": f"sha256:{CATALOG_SHA256}",
            "source_url": catalog["sources"]["all.csv"]["url"],
            "retrieved_at": day,
            "retrieved_precision": "day",
            "retrieved_timezone": "UTC",
            "region": "US-DC",
            "layer": "address-points",
            "crs": "OGC:CRS84",
            "axis_order": "lon,lat",
            "coordinate_columns": {"lon": "LONGITUDE", "lat": "LATITUDE"},
            "license": catalog["license"],
            "quality_status": "verified",
        })
    return {
        "schema_version": 1,
        "release_id": f"{source}-{day.replace('-', '')}-{CATALOG_SHA256[:12]}-v1",
        "catalog_path": catalog_path.as_posix(),
        "catalog_sha256": CATALOG_SHA256,
        "provenance": catalog,
        "files": files,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT,
                        help="reference root containing us/citywide")
    args = parser.parse_args()
    try:
        result = manifest(args.root)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
