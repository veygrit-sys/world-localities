"""Offline, source-qualified GeoNames intake for gaps in the country catalog."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import zipfile

from . import geonames
from .query import matching_rows, page

ROOT = Path(__file__).resolve().parents[1] / "registries/geonames-supplement"
CODES = ("AQ", "BM", "CD", "CR", "CU", "GL", "MA", "MG", "NG", "PM")
UNRESOLVED = {"missing_code", "missing_reference", "ambiguous_code"}
STATION_CODES = {"STNB", "STNM"}


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def build_snapshot(archive: Path, code: str):
    if code not in CODES:
        raise ValueError("country is outside this supplement")
    # Never extract ZIP paths. The shared reader bounds the country member.
    with zipfile.ZipFile(archive) as z:
        if sorted(z.namelist()) != sorted(["readme.txt", code + ".txt"]):
            raise ValueError("unexpected GeoNames ZIP members")
        if z.getinfo("readme.txt").file_size > 100_000:
            raise ValueError("oversized licence document")
        if "Creative Commons Attribution 4.0 License" not in z.read("readme.txt").decode("utf-8"):
            raise ValueError("GeoNames licence differs from expected licence")
    seen, classes, selected, stations = set(), Counter(), [], []
    for row in geonames.source_rows(archive, code):
        ident = row["geonameid"]
        if (row["country_code"] != code or not re.fullmatch(r"[1-9][0-9]*", ident)
                or ident in seen):
            raise ValueError("source identity/country mismatch or duplicate ID")
        seen.add(ident)
        classes[row["feature_class"]] += 1
        if row["feature_class"] in {"A", "P"}:
            selected.append(row)
        elif code == "AQ" and row["feature_class"] == "S" and row["feature_code"] in STATION_CODES:
            if not row["name"] or not (-90 <= float(row["latitude"]) <= 90 and
                                      -180 <= float(row["longitude"]) <= 180):
                raise ValueError("invalid Antarctic station")
            date.fromisoformat(row["modification_date"])
            stations.append(row)

    rows = geonames.build_rows(selected, code)
    if code == "AQ":
        # The gazetteer P class includes named bases; it is not a delivery address.
        for row in rows:
            row["address_candidate"] = "0"
            flags = json.loads(row["quality_flags_json"])
            row["quality_flags_json"] = geonames.jdump(sorted(set(flags + ["antarctic_reference_only"])))
        for row in stations:
            rows.append(dict(
                id="gn:" + row["geonameid"], kind="station_reference", admin_level="",
                parent_id="", parent_relation="not_assigned_for_other_feature",
                parent_candidates_json="[]", state_id="", state_relation="not_applicable",
                state_candidates_json="[]", address_candidate="0",
                quality_flags_json=geonames.jdump(["antarctic_reference_only", "operational_status_not_verified"]),
                **row,
            ))
    rows.sort(key=lambda r: int(r["geonameid"]))
    if not rows or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("empty or duplicate projection")
    by_id = {r["id"]: r for r in rows}
    for r in rows:
        if r["parent_relation"] == "source_admin_code":
            parent = by_id.get(r["parent_id"])
            if not parent or parent["country_code"] != code:
                raise ValueError("dangling or cross-country parent")
            if r["admin_level"] and int(parent["admin_level"]) >= int(r["admin_level"]):
                raise ValueError("non-decreasing administrative parent")
    counts = {
        "raw_rows": len(seen),
        "projected_rows": len(rows),
        "admin_rows": sum(r["kind"] == "admin_subdivision" for r in rows),
        "locality_rows": sum(r["kind"] == "locality" for r in rows),
        "other_admin_rows": sum(r["kind"] == "other_admin_feature" for r in rows),
        "station_references": len(stations),
        "address_candidates": sum(r["address_candidate"] == "1" for r in rows),
        "unresolved_parents": sum(r["parent_relation"] in UNRESOLVED for r in rows),
        "country_scope_only": sum(r["parent_relation"] == "country_scope_only" for r in rows),
        "localities_without_adm1": sum(r["kind"] == "locality" and not r["state_id"] for r in rows),
        "alternate_country_code_rows": sum(bool(r["cc2"]) for r in rows),
    }
    return rows, {"counts": counts, "raw_feature_class_counts": dict(sorted(classes.items())),
                  "admin_level_counts": dict(sorted(Counter(r["admin_level"] for r in rows if r["admin_level"]).items())),
                  "parent_relation_counts": dict(sorted(Counter(r["parent_relation"] for r in rows).items())),
                  "projection_sha256": _sha(geonames.csv_bytes(rows)),
                  "source_modified_min": min(r["modification_date"] for r in rows),
                  "source_modified_max": max(r["modification_date"] for r in rows)}


def verified_rows(archive: Path, metadata: Path, code: str):
    meta = json.loads(metadata.read_text(encoding="utf-8"))
    if (meta.get("schema_version") != 1 or meta.get("country") != code
            or meta.get("source") != "GeoNames" or meta.get("license") != "CC-BY-4.0"
            or meta["source_file"]["url"] != geonames.SOURCE_URL + code + ".zip"
            or meta["national_completeness_verified"] is not False
            or meta["deliverability_verified"] is not False
            or meta["current_official_hierarchy_verified"] is not False):
        raise ValueError("snapshot provenance or verification scope mismatch")
    payload = archive.read_bytes()
    if len(payload) != meta["source_file"]["bytes"] or _sha(payload) != meta["source_file"]["sha256"]:
        raise ValueError("GeoNames ZIP checksum mismatch")
    rows, summary = build_snapshot(archive, code)
    if any(meta.get(key) != value for key, value in summary.items()):
        raise ValueError("GeoNames snapshot replay differs from pinned summary")
    return rows, summary


def country_paths(code, root=ROOT):
    if code not in CODES:
        raise ValueError("country is outside this supplement")
    folder = Path(root) / "countries" / code
    return folder / (code + ".zip"), folder / "metadata.json"


def search(code, *, text=None, kind=None, level=None, offset=0, limit=20, candidates_only=False, root=ROOT):
    rows, _ = verified_rows(*country_paths(code, root), code)
    # Source references are the default; the original address-candidate mask is optional.
    if candidates_only:
        rows = [r for r in rows if r["address_candidate"] == "1"]
    count, matches = page(matching_rows(rows, text=text, kind=kind, level=level, include_other=True),
                          offset, limit)
    return {"country": code, "source": "GeoNames (CC BY 4.0)", "matching_rows": count,
            "records": matches, "national_completeness_verified": False, "deliverability_verified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("--country", choices=CODES)
    lookup = commands.add_parser("search")
    lookup.add_argument("--country", required=True, choices=CODES)
    lookup.add_argument("--text")
    lookup.add_argument("--kind", choices=("admin_subdivision", "locality", "other_admin_feature", "station_reference"))
    lookup.add_argument("--level", type=int, choices=range(1, 6))
    lookup.add_argument("--offset", type=int, default=0)
    lookup.add_argument("--limit", type=int, default=20)
    lookup.add_argument("--candidates-only", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "verify":
            results = {}
            for code in (args.country,) if args.country else CODES:
                _, summary = verified_rows(*country_paths(code), code)
                results[code] = summary["counts"]
            result = {"status": "passed", "countries": results,
                      "national_completeness_verified": False, "deliverability_verified": False}
        else:
            result = search(args.country, text=args.text, kind=args.kind, level=args.level,
                            offset=args.offset, limit=args.limit, candidates_only=args.candidates_only)
    except (ValueError, OSError, KeyError, zipfile.BadZipFile) as error:
        parser.exit(2, str(error) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
