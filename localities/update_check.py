"""Select affected locality layers, template dependants and postal inputs offline."""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from .country import ROOT, load_modules, verify_country
from .postal import load_sources, verify_postal_catalog, verify_postal_sources
from .world_profiles import _index, _read, _unique, export_references

RECOVERY = "docs/plans/source-recovery-20261124.json"
CATALOGS = {"countries/modules.json", "addressing/profiles.json", "postal/catalog.json", "postal/sources.json"}


def _catalogs(root):
    modules = load_modules(root)
    postal = _read(root / "postal/catalog.json")
    sources = load_sources(root)
    return {
        "countries": _index(modules["countries"], "code"),
        "registries": modules["registries"],
        "addresses": _read(root / "addressing/profiles.json"),
        "postal": _index(postal["countries"], "country_code"),
        "reports": _unique((s["id"], s) for s in postal["sources"]),
        "sources": {s["id"]: s for s in sources["sources"]},
        "summary": postal["summary"],
    }


def _validate_counts(data):
    """Reconcile both directions of the source-to-country map, including inactive archives."""
    if data["reports"].keys() != data["sources"].keys():
        raise ValueError("postal source manifest and catalogue differ")
    counts = defaultdict(dict)
    active = Counter()
    for key, report in data["reports"].items():
        source = data["sources"][key]
        if (any(report[k] != source[k] for k in ("path", "bytes", "sha256", "licence", "format"))
                or report["active_for_lookup"] is not source.get("active_for_lookup", True)
                or report["source_rows"] != sum(report["countries"].values())):
            raise ValueError(f"stale postal source report: {key}")
        for code, n in report["countries"].items():
            if code not in data["postal"] or type(n) is not int or n <= 0:
                raise ValueError(f"invalid source count for {key}: {code}")
            counts[code][key] = n
            if report["active_for_lookup"]:
                active[code] += n
    for code, row in data["postal"].items():
        if (counts[code] != row["source_counts"] or row["source_rows"] != sum(counts[code].values())
                or row["lookup_source_rows"] != active[code]):
            raise ValueError(f"postal source or lookup count mismatch: {code}")
    for key in ("source_rows", "lookup_source_rows"):
        if sum(r[key] for r in data["postal"].values()) != data["summary"][key]:
            raise ValueError(f"postal summary mismatch: {key}")


def _changed(old, new):
    return {key for key in old.keys() | new.keys() if old.get(key) != new.get(key)}


def _dependants(codes, addresses):
    children = defaultdict(set)
    for row in addresses["profiles"].values():
        if "use_country" in row:
            children[row["use_country"]].add(row["country_code"])
    result = set(codes)
    pending = list(result)
    while pending:
        for child in children[pending.pop()] - result:
            result.add(child)
            pending.append(child)
    return result


def _path_users(path, data):
    """A changed shared file can have many country-specific selectors."""
    for code, country in data["countries"].items():
        for layer in country["layers"]:
            if layer["kind"] == "address_format":
                continue
            if any(name in layer and (path == layer[name] or path.startswith(layer[name] + "/"))
                   for name in ("data", "metadata", "manifest")):
                yield code
                break


def _changes(previous, current):
    countries = _changed(previous["countries"], current["countries"])
    sources = _changed(previous["sources"], current["sources"]) | _changed(previous["reports"], current["reports"])
    old, new = previous["addresses"], current["addresses"]
    full = (previous["countries"].keys() != current["countries"].keys()
            or previous["registries"] != current["registries"]
            or old["country_codes"] != new["country_codes"] or old["source"] != new["source"])
    for section in ("profiles", "country_languages", "county_codes", "state_codes"):
        for key in _changed(old[section], new[section]):
            countries.add(key.split("_")[0])
    postal_changes = _changed(previous["postal"], current["postal"])
    for code in postal_changes:
        for data in (previous, current):
            sources.update(data["postal"].get(code, {}).get("source_counts", {}))
    return countries, sources, postal_changes, full


def _recovery(root, resume):
    queues = defaultdict(list)
    entries = _unique((e["id"], e) for e in _read(root / RECOVERY)["entries"])
    for key, entry in sorted(entries.items()):
        if entry["priority"] != "P1" or entry["status"] in {"recovered", "rejected_candidate"}:
            continue
        if resume and entry["status"] != resume:
            continue
        queues[entry["status"]].append({k: entry[k] for k in ("id", "country_codes", "next_action", "source_urls")})
    return dict(queues)


def update_check(root=ROOT, *, countries=(), sources=(), paths=(), baseline=None,
                 resume=None, world_profiles=None, full=False, verify=False):
    root = Path(root)
    refs = export_references(root, world_profiles)
    current = _catalogs(root)
    _validate_counts(current)
    previous = _catalogs(Path(baseline)) if baseline else current
    local, selected = set(countries), set(sources)
    if local - current["countries"].keys() or selected - current["sources"].keys():
        raise ValueError("unknown country or postal source")
    recovery = _recovery(root, resume)
    if resume:
        local.update(code for task in recovery.get(resume, []) for code in task["country_codes"])
    postal = set()
    if baseline:
        regions, inputs, postal, changed_scope = _changes(previous, current)
        if not regions <= current["countries"].keys():
            changed_scope = True
        local.update(regions)
        selected.update(inputs)
        full |= changed_scope
    for path in paths:
        if baseline and path in CATALOGS:
            continue
        hits = set()
        inputs = set()
        for data in (previous, current):
            hits.update(_path_users(path, data))
            inputs.update(key for key, s in data["sources"].items() if s["path"] == path)
        if path.endswith(".py") or not (hits or inputs):
            full = True  # Never silently skip unknown dependencies or shared transformation changes.
        local.update(hits)
        selected.update(inputs)
    if full:
        local.update(current["countries"])
        selected.update(current["sources"])
    # Follow old and new edges independently, including intermediate inheritance changes.
    local = (_dependants(local, previous["addresses"]) | _dependants(local, current["addresses"]))
    local &= current["countries"].keys()
    for key in selected:
        for data in (previous, current):
            postal.update(data["reports"].get(key, {}).get("countries", {}))
    removed = selected - current["sources"].keys()
    selected -= removed
    affected = (local | postal) & current["countries"].keys()
    if verify and not affected and not baseline:
        raise ValueError("specify a country, source, changed path, recovery queue or --all")
    replay = {}
    failed = False
    if verify:
        if selected:
            replay["postal"] = (verify_postal_catalog(root) if full else verify_postal_sources(selected, root))
        for code in sorted(local):
            report = verify_country(code, root)
            replay.setdefault("countries", {})[code] = report
            failed |= report["status"] == "failed"
    return {
        "schema": "world-localities/update-check/v1",
        "status": "failed" if failed else ("checked" if verify else "planned"),
        "full": full, "acquisition": "not_attempted",
        "summary": refs["summary"],
        "p1": recovery,
        "locality_countries": sorted(local),
        "postal_sources": sorted(selected),
        "removed_postal_sources": sorted(removed),
        "affected": {
            code: {
                "template": refs["profiles"][code]["address_template_source"],
                "source_rows": current["postal"][code]["source_rows"],
                "lookup_source_rows": current["postal"][code]["lookup_source_rows"],
                "lookup_delta": (current["postal"][code]["lookup_source_rows"]
                                 - previous["postal"].get(code, {}).get("lookup_source_rows", 0)
                                 if baseline else None),
            } for code in sorted(affected)
        },
        "verification": replay,
    }
