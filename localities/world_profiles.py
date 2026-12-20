"""Read-only country references for World-Profiles. No address or delivery inference."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re

from .country import ADAPTERS, KINDS, ROOT, load_modules


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _read(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=_unique)
    if not isinstance(data, dict):
        raise ValueError(f"expected JSON object in {path}")
    return data


def _index(rows, key):
    result = _unique((row[key], row) for row in rows)
    if not all(re.fullmatch("[A-Z]{2}", code) for code in result):
        raise ValueError("invalid country code")
    return result


def _template_source(code, profiles):
    seen = set()
    while code not in seen:
        seen.add(code)
        row = profiles.get(code)
        if not isinstance(row, dict) or row.get("country_code") != code:
            raise ValueError(f"missing or mismatched address profile: {code}")
        if "use_country" not in row:
            template = row.get("address_template")
            if isinstance(template, str) and template.strip():
                return code
            raise ValueError(f"empty address template: {code}")
        if "address_template" in row or not re.fullmatch("[A-Z]{2}", row["use_country"]):
            raise ValueError(f"invalid address inheritance: {code}")
        code = row["use_country"]
    raise ValueError(f"cyclic address inheritance: {code}")


def _validate_layers(code, layers, registries):
    ids = set()
    formats = 0
    for layer in layers:
        if (layer["id"] in ids or layer["kind"] not in KINDS
                or layer["verifier"] not in ADAPTERS or layer["registry"] not in registries):
            raise ValueError(f"invalid layer for {code}")
        ids.add(layer["id"])
        selector = layer["selector"]
        if layer["kind"] == "address_format":
            formats += 1
            if (layer["data"] != "addressing/profiles.json"
                    or selector != {"collection": "profiles", "key": code}):
                raise ValueError(f"invalid format selector for {code}")
        elif selector["value" if layer["kind"] == "shared_records" else "country"] != code:
            raise ValueError(f"country selector mismatch for {code}")
    if formats != 1:
        raise ValueError(f"expected one address format for {code}")


def _cross_check(snapshot, references):
    profiles = snapshot.get("profiles")
    if snapshot.get("schema") != "world-profiles/v1" or not isinstance(profiles, dict):
        raise ValueError("expected world-profiles/v1")
    if profiles.keys() != references.keys():
        raise ValueError("profile scope mismatch: " + ", ".join(sorted(profiles.keys() ^ references.keys())))
    seen = set()
    for code, profile in profiles.items():
        if not isinstance(profile, dict) or not all(
            isinstance(profile.get(k), dict) for k in ("fields", "links", "extensions")
        ):
            raise ValueError(f"invalid profile for {code}")
        iso3 = profile["iso3"]
        if not isinstance(iso3, str) or not re.fullmatch("[A-Z]{3}", iso3) or iso3 in seen:
            raise ValueError(f"invalid or duplicate iso3 for {code}")
        seen.add(iso3)
        if "localities" in profile["links"]:
            local = profile["links"]["localities"]
            for key in ("inventory_state", "address_template_source", "postal_collection_status", "distinct_codes"):
                expected = references[code][key]
                if (not isinstance(local, dict) or type(local.get(key)) is not type(expected)
                        or local[key] != expected):
                    raise ValueError(f"localities link mismatch for {code}: {key}")
        references[code]["iso3"] = iso3


def export_references(root=ROOT, world_profiles=None):
    """Read all three catalogues once. Leave format overrides in the original profile."""
    root = Path(root)
    modules = load_modules(root)
    addresses = _read(root / "addressing/profiles.json")
    postal = _read(root / "postal/catalog.json")
    if addresses["schema_version"] != 1 or postal["schema_version"] != 1:
        raise ValueError("unsupported address or postal schema")
    countries = _index(modules["countries"], "code")
    records = _index(postal["countries"], "country_code")
    # A newly registered code is eligible only when included in the country inventory.
    inventory = root / "countries/catalog.json"
    if inventory.is_file():
        if countries.keys() != _index(_read(inventory)["countries"], "code").keys():
            raise ValueError("country module scope differs from inventory")
    elif len(countries) != 250:
        raise ValueError("unexpected standalone country scope")
    if (not countries or countries.keys() != records.keys()
            or not countries.keys() <= set(addresses["country_codes"])):
        raise ValueError("inconsistent country scope")
    if sum(r["distinct_codes"] for r in records.values()) != postal["summary"]["country_code_pairs"]:
        raise ValueError("postal observation totals disagree with catalogue")
    refs = {}
    for code, country in sorted(countries.items()):
        if country["inventory_state"] not in {"format_only", "partial_observations", "source_layers_available"}:
            raise ValueError(f"unexpected inventory state for {code}")
        _validate_layers(code, country["layers"], modules["registries"])
        source = _template_source(code, addresses["profiles"])
        record = records[code]
        count, rows = record["distinct_codes"], record["source_rows"]
        lookup = record["lookup_source_rows"]
        status = record["collection_status"]
        if (type(count) is not int or type(rows) is not int or not 0 <= count <= rows
                or type(lookup) is not int or not 0 <= lookup <= rows
                or status not in {"stored_source_observations", "pending_source"}
                or (status == "pending_source") != (rows == 0)):
            raise ValueError(f"inconsistent postal observations for {code}")
        refs[code] = {
            "inventory_state": country["inventory_state"],
            "layers": country["layers"],
            "address_template_source": source,
            "address_template_inherited": source != code,
            "postal_collection_status": status,
            "distinct_codes": count,
            "source_rows": rows,
            "lookup_source_rows": lookup,
            "postal_system_status": record["postal_system_status"],
            "national_completeness_verified": record["national_completeness_verified"],
        }
    if world_profiles is not None:
        _cross_check(_read(world_profiles), refs)
    return {
        "schema": "world-localities/profile-refs/v1",
        "scope": "Catalog references only. Deliverability and address existence are not evaluated.",
        "postal_snapshot": postal["snapshot_label"],
        "summary": {
            "countries": len(refs),
            "with_lookup_rows": sum(r["lookup_source_rows"] > 0 for r in refs.values()),
            "inventory": dict(Counter(r["inventory_state"] for r in refs.values())),
            "template_direct": sum(not r["address_template_inherited"] for r in refs.values()),
            "template_inherited": sum(r["address_template_inherited"] for r in refs.values()),
            "postal": dict(Counter(r["postal_collection_status"] for r in refs.values())),
        },
        "profiles": refs,
    }
