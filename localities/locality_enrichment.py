"""Source-separated locality refresh and independent settlement observations."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import heapq
import io
import json
import math
from pathlib import Path
import re
import unicodedata
import zipfile

from . import country, geonames
ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "registries/locality-enrichment"
MISSING = {"missing_code", "missing_reference", "ambiguous_code", "country_scope_only"}
PUBLIC_PLACES = {"city", "town", "village", "hamlet", "suburb", "neighbourhood", "quarter", "locality", "borough"}
RAW_FIELDS = list(geonames.RAW)
CHANGE_FIELDS = ("name", "asciiname", "alternatenames", "latitude", "longitude", "feature_class", "feature_code", "cc2",
                 "admin1_code", "admin2_code", "admin3_code", "admin4_code", "population", "elevation", "dem", "timezone", "modification_date")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def stable_json(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def write_payload(path, value):
    plain = stable_json(value)
    compressed = gzip.compress(plain, compresslevel=9, mtime=0)
    path.write_bytes(compressed)
    return {"bytes": len(compressed), "sha256": digest(compressed), "projection_sha256": digest(plain)}


def read_payload(path, info):
    raw = path.read_bytes()
    if len(raw) != info["bytes"] or digest(raw) != info["sha256"]:
        raise ValueError("enrichment payload checksum mismatch: " + path.name)
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
        plain = stream.read(250_000_001)
    if len(plain) > 250_000_000 or digest(plain) != info["projection_sha256"]:
        raise ValueError("enrichment projection checksum mismatch")
    return json.loads(plain)


def primary_layer(code, root=ROOT):
    return next(l for l in country._country(code, root)["layers"]
                if l["kind"] in {"gazetteer_directory", "geonames_snapshot"})


def baseline_rows(code, root=ROOT):
    layer = primary_layer(code, root)
    meta = json.loads((root / layer["metadata"]).read_text())
    if layer["kind"] == "geonames_snapshot":
        from .geonames_supplement import verified_rows
        rows, _ = verified_rows(root / layer["data"], root / layer["metadata"], code)
    else:
        rows = []
        folder = root / layer["data"]
        registry = root / "registries" / layer["registry"]
        for name, info in meta["files"].items():
            if not name.startswith("entities") or not name.endswith(".csv.gz"):
                continue
            raw = country._managed_bytes(registry, (folder / name).relative_to(registry).as_posix())
            country._verify_bytes(raw, info, name)
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                rows.extend(csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8", newline="")))
    result = {r["geonameid"]: r for r in rows if r["country_code"] == code and r["feature_class"] in {"A", "P"}}
    if len(result) != len(rows):
        raise ValueError("nonunique or unexpected baseline rows")
    return result, layer["metadata"], digest((root / layer["metadata"]).read_bytes())


def latest_rows(archive, code):
    with zipfile.ZipFile(archive) as z:
        if sorted(z.namelist()) != sorted([code + ".txt", "readme.txt"]):
            raise ValueError("unexpected country archive")
        if "Creative Commons Attribution 4.0 License" not in z.read("readme.txt").decode("utf-8"):
            raise ValueError("unexpected GeoNames licence")
    source_count = 0
    raw = []
    for row in geonames.source_rows(archive, code):
        source_count += 1
        if row["country_code"] != code:
            raise ValueError("cross-country source record")
        if row["feature_class"] in {"A", "P"}:
            raw.append(row)
    result = geonames.build_rows(raw, code)
    return {row["geonameid"]: row for row in result}, source_count


def compute_delta(old, new):
    changes, parent_evidence, absent = [], {}, []
    summary = Counter()
    for ident, before in old.items():
        if ident not in new:
            absent.append(ident)
    for ident, after in new.items():
        before = old.get(ident)
        fields = [k for k in CHANGE_FIELDS if before and before[k] != after[k]]
        parent_changed = bool(before and (before["parent_id"], before["parent_relation"]) !=
                              (after["parent_id"], after["parent_relation"]))
        state_changed = bool(before and (before["state_id"], before["state_relation"]) != (after["state_id"], after["state_relation"]))
        if before and not fields and not parent_changed and not state_changed:
            continue
        is_new = before is None
        improved = bool(before and before["parent_relation"] in MISSING and after["parent_relation"] == "source_admin_code")
        regressed = bool(before and before["parent_relation"] == "source_admin_code" and after["parent_relation"] in MISSING)
        candidate = {"id": ident, "row": after, "new_id": is_new, "changed_fields": fields,
                     "parent_changed": parent_changed, "state_changed": state_changed, "parent_improved": improved, "parent_regressed": regressed}
        changes.append(candidate)
        if is_new:
            summary["new_ids"] += 1
            summary["new_locality_ids"] += after["feature_class"] == "P"
        else:
            summary["changed_existing_ids"] += 1
            summary["name_updates"] += bool({"name", "asciiname", "alternatenames"} & set(fields))
            summary["coordinate_updates"] += bool({"latitude", "longitude"} & set(fields))
            summary["parent_improved"] += improved
            summary["parent_regressed"] += regressed
        for ref in (after["parent_id"], after["state_id"]):
            if ref.startswith("gn:"):
                key = ref[3:]
                parent = new.get(key)
                if not parent:
                    raise ValueError("dangling current parent/state reference")
                parent_evidence[key] = {k: parent[k] for k in RAW_FIELDS}
    return {"observations": sorted(changes, key=lambda x: int(x["id"])),
            "parent_evidence": parent_evidence, "absent_ids": sorted(absent, key=int)}, {
        "baseline_rows": len(old), "latest_rows": len(new), "source_absent_ids_retained_in_baseline": len(absent),
        "baseline_unresolved_parent_rows": sum(r["parent_relation"] in MISSING for r in old.values()),
        "latest_unresolved_parent_rows": sum(r["parent_relation"] in MISSING for r in new.values()),
        **{k: summary[k] for k in ("new_ids", "new_locality_ids", "changed_existing_ids",
                                   "name_updates","coordinate_updates","parent_improved","parent_regressed")}}



def iter_baseline(code, root=ROOT):
    """Yield a verified country gazetteer in ID order without keeping it in memory."""
    layer = primary_layer(code, root)
    if layer["kind"] == "geonames_snapshot":
        from .geonames_supplement import verified_rows
        yield from verified_rows(root/layer["data"],root/layer["metadata"],code)[0]
        return
    meta = json.loads((root/layer["metadata"]).read_text())
    folder = root/layer["data"]
    registry = root/"registries"/layer["registry"]
    previous = 0
    for name, info in sorted(meta["files"].items()):
        if not name.startswith("entities") or not name.endswith(".csv.gz"):
            continue
        raw = country._managed_bytes(registry, (folder/name).relative_to(registry).as_posix())
        country._verify_bytes(raw, info, name)
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
            for row in csv.DictReader(io.TextIOWrapper(stream,encoding="utf-8",newline="")):
                ident = int(row["geonameid"])
                if ident <= previous or row["country_code"] != code or row["feature_class"] not in {"A","P"}:
                    raise ValueError("baseline ordering or source identity invalid")
                previous = ident
                yield row


def streaming_delta(archive, code, root=ROOT, batch_size=4000):
    """Two-pass country replay with only its administrative index and one P batch in RAM."""
    with zipfile.ZipFile(archive) as z:
        if sorted(z.namelist()) != sorted([code+".txt","readme.txt"]) or "Creative Commons Attribution 4.0 License" not in z.read("readme.txt").decode("utf-8"):
            raise ValueError("unexpected source archive or licence")
    admins, raw_count, previous = [],0,0
    for row in geonames.source_rows(archive,code):
        ident=int(row["geonameid"])
        if row["country_code"]!=code or ident<=previous:
            raise ValueError("source ordering or country mismatch")
        previous=ident
        raw_count+=1
        if row["feature_class"]=="A":
            admins.append(row)
    derived_admins=geonames.build_rows(admins,code)
    admin_by_id={r["geonameid"]:r for r in derived_admins}
    def places():
        batch=[]
        for row in geonames.source_rows(archive,code):
            if row["feature_class"]!="P":
                continue
            batch.append(row)
            if len(batch)>=batch_size:
                yield from (r for r in geonames.build_rows(admins+batch,code) if r["feature_class"]=="P")
                batch=[]
        if batch:
            yield from (r for r in geonames.build_rows(admins+batch,code) if r["feature_class"]=="P")
    latest=heapq.merge(derived_admins,places(),key=lambda r:int(r["geonameid"]))
    baseline=iter(iter_baseline(code,root))
    old=next(baseline,None)
    result={"observations":[],"parent_evidence":{},"absent_ids":[]}
    counts=Counter()
    for row in latest:
        ident=int(row["geonameid"])
        counts["latest_rows"]+=1
        counts["latest_unresolved_parent_rows"]+=row["parent_relation"] in MISSING
        while old is not None and int(old["geonameid"]) < ident:
            counts["baseline_rows"]+=1
            counts["baseline_unresolved_parent_rows"]+=old["parent_relation"] in MISSING
            result["absent_ids"].append(old["geonameid"])
            old=next(baseline,None)
        before=old if old is not None and int(old["geonameid"])==ident else None
        if before:
            counts["baseline_rows"]+=1
            counts["baseline_unresolved_parent_rows"]+=before["parent_relation"] in MISSING
            old=next(baseline,None)
        fields=[k for k in CHANGE_FIELDS if before and before[k]!=row[k]]
        parent_changed=bool(before and (before["parent_id"],before["parent_relation"])!=(row["parent_id"],row["parent_relation"]))
        state_changed=bool(before and (before["state_id"],before["state_relation"])!=(row["state_id"],row["state_relation"]))
        if before and not fields and not parent_changed and not state_changed:
            continue
        improved=bool(before and before["parent_relation"] in MISSING and row["parent_relation"]=="source_admin_code")
        regressed=bool(before and before["parent_relation"]=="source_admin_code" and row["parent_relation"] in MISSING)
        result["observations"].append({"id":row["geonameid"],"row":row,"new_id":before is None,
            "changed_fields":fields,"parent_changed":parent_changed,"state_changed":state_changed,
            "parent_improved":improved,"parent_regressed":regressed})
        counts["new_ids"]+=before is None
        counts["new_locality_ids"]+=before is None and row["feature_class"]=="P"
        counts["changed_existing_ids"]+=before is not None
        counts["name_updates"]+=bool({"name","asciiname","alternatenames"} & set(fields))
        counts["coordinate_updates"]+=bool({"latitude","longitude"} & set(fields))
        counts["parent_improved"]+=improved
        counts["parent_regressed"]+=regressed
        for ref in (row["parent_id"],row["state_id"]):
            if ref.startswith("gn:"):
                p=admin_by_id[ref[3:]]
                result["parent_evidence"][ref[3:]]={k:p[k] for k in RAW_FIELDS}
    while old is not None:
        counts["baseline_rows"]+=1
        counts["baseline_unresolved_parent_rows"]+=old["parent_relation"] in MISSING
        result["absent_ids"].append(old["geonameid"])
        old=next(baseline,None)
    counts["source_absent_ids_retained_in_baseline"]=len(result["absent_ids"])
    keys=("baseline_rows","latest_rows","source_absent_ids_retained_in_baseline","baseline_unresolved_parent_rows","latest_unresolved_parent_rows",
          "new_ids","new_locality_ids","changed_existing_ids","name_updates","coordinate_updates","parent_improved","parent_regressed")
    return result,{k:counts[k] for k in keys},raw_count


def normalized(name):
    return " ".join(unicodedata.normalize("NFKC", name).casefold().split())


def distance(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    value = math.sin((lat1-lat2)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon1-lon2)/2)**2
    return 6371008.8 * 2 * math.asin(min(1.0, math.sqrt(value)))


def hot_points(archive, alpha3):
    """Read HOT GDAL GeoJSON export linewise; never convert polygons into fake points."""
    points, counts = {}, Counter()
    with zipfile.ZipFile(archive) as z:
        readme = z.read("README.txt").decode("utf-8")
        if ("Open Database License (ODC-ODbL)" not in readme or
                not re.search(r"Country \(ISO3\):\s+" + re.escape(alpha3) + r"\b", readme)):
            raise ValueError("HOT licence or source scope mismatch")
        expected = int(re.search(r"Features:\s+([\d,]+)", readme)[1].replace(",", ""))
        member = z.getinfo("populated_places.geojson")
        if member.file_size > 3_000_000_000:
            raise ValueError("HOT expanded source exceeds intake limit")
        with z.open(member) as raw:
            for line in raw:
                line = line.strip()
                if not line.startswith(b'{ "type": "Feature",'):
                    continue
                feature = json.loads(line.rstrip(b","))
                counts["raw_features"] += 1
                p, g = feature["properties"], feature.get("geometry")
                if not g or g.get("type") != "Point":
                    counts["nonpoint_excluded"] += 1
                    continue
                if p.get("place") not in PUBLIC_PLACES or not isinstance(p.get("name"), str) or not p["name"].strip():
                    counts["non_public_or_unnamed_excluded"] += 1
                    continue
                if p.get("adm0_pcode") != alpha3:
                    counts["scope_mismatch_excluded"] += 1
                    continue
                ident = p.get("id", "")
                lon, lat = g["coordinates"][:2]
                if not re.fullmatch(r"node/[1-9][0-9]*", ident) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    counts["invalid_excluded"] += 1
                    continue
                record = {"osm_id": ident, "name": p["name"], "name_en": p.get("name_en"),
                          "name_ar": p.get("name_ar"), "place": p["place"], "latitude": lat, "longitude": lon,
                          "source_adm0_pcode": alpha3, "source_adm1_pcode": p.get("adm1_pcode"),
                          "source_adm1_name": p.get("adm1_name"), "source_adm2_pcode": p.get("adm2_pcode"),
                          "source_adm2_name": p.get("adm2_name")}
                if ident in points and points[ident] != record:
                    raise ValueError("conflicting duplicate OSM identity")
                points[ident] = record
                counts["accepted_source_rows"] += 1
        if counts["raw_features"] != expected:
            raise ValueError("HOT source feature count differs from README")
    counts["named_public_points"] = len(points)
    counts["duplicate_identical_points"] = counts["accepted_source_rows"] - len(points)
    return sorted(points.values(), key=lambda r: int(r["osm_id"].split("/")[1])), dict(counts), readme


def corroborate(points, geonames_rows):
    """Exact normalized label and <=2 km, unique candidate only; never merge identities."""
    index = defaultdict(set)
    coords = {}
    wanted = {normalized(n) for p in points for n in (p["name"],p["name_en"],p["name_ar"]) if n}
    for ident, row in (geonames_rows.items() if isinstance(geonames_rows,dict) else geonames_rows):
        if row["feature_class"] != "P":
            continue
        for name in [row["name"], row["asciiname"], *row["alternatenames"].split(",")]:
            if name.strip() and (key := normalized(name)) in wanted:
                index[key].add(ident)
                coords[ident] = (float(row["latitude"]),float(row["longitude"]))
    candidates, summary = [], Counter()
    for p in points:
        ids = set()
        for name in (p["name"], p["name_en"], p["name_ar"]):
            if name:
                ids.update(index.get(normalized(name), ()))
        near = []
        for ident in ids:
            d = distance((p["latitude"], p["longitude"]), coords[ident])
            if d <= 2000:
                near.append((ident, round(d, 1)))
        if len(near) == 1:
            summary["unique_name_near_candidates"] += 1
            candidates.append({"osm_id": p["osm_id"], "geonames_id": near[0][0], "distance_m": near[0][1]})
        elif near:
            summary["ambiguous_candidates"] += 1
        else:
            summary["no_name_near_candidate"] += 1
    return candidates, {k: summary[k] for k in ("unique_name_near_candidates", "ambiguous_candidates", "no_name_near_candidate")}


def latest_iter(code, delta, root=ROOT):
    excluded = set(delta["absent_ids"]) | {x["id"] for x in delta["observations"]}
    for row in iter_baseline(code, root):
        if row["geonameid"] not in excluded:
            yield row["geonameid"], row
    for item in delta["observations"]:
        yield item["id"],item["row"]


def verify_overlay(folder, metadata, code, root=ROOT):
    meta = json.loads(Path(metadata).read_text())
    if (meta["code"] != code or meta["schema_version"] != 1 or
            meta["national_completeness_verified"] is not False or meta["deliverability_verified"] is not False):
        raise ValueError("enrichment identity or quality scope invalid")
    folder = Path(folder)
    layer = primary_layer(code, root)
    baseline_meta = layer["metadata"]
    before_sha = digest((root / baseline_meta).read_bytes())
    if before_sha != meta["baseline_metadata_sha256"] or baseline_meta != meta["baseline_metadata"]:
        raise ValueError("baseline metadata changed")
    delta = read_payload(folder / "geonames-delta.json.gz", meta["files"]["geonames-delta.json.gz"])
    interest = {x["id"] for x in delta["observations"]} | set(delta["absent_ids"])
    baseline = {}
    baseline_count=0
    baseline_unresolved=0
    for row in iter_baseline(code,root):
        baseline_count+=1
        baseline_unresolved+=row["parent_relation"] in MISSING
        if row["geonameid"] in interest:
            baseline[row["geonameid"]]=row
    if baseline_count != meta["geonames"]["baseline_rows"]:
        raise ValueError("baseline count differs")
    counts = Counter()
    unresolved_delta=0
    seen = set()
    for item in delta["observations"]:
        ident, row = item["id"], item["row"]
        if (ident in seen or row["geonameid"] != ident or row["id"] != "gn:" + ident or
            row["country_code"] != code or row["feature_class"] not in {"A","P"} or
            not (-90 <= float(row["latitude"]) <= 90 and -180 <= float(row["longitude"]) <= 180)):
            raise ValueError("invalid delta identity or coordinates")
        seen.add(ident)
        before = baseline.get(ident)
        unresolved_delta += int(row["parent_relation"] in MISSING) - int(bool(before and before["parent_relation"] in MISSING))
        if item["new_id"] != (before is None):
            raise ValueError("delta membership differs from baseline")
        if before:
            fields = [k for k in CHANGE_FIELDS if before[k] != row[k]]
            if fields != item["changed_fields"]:
                raise ValueError("declared delta fields differ")
            parent_changed = (before["parent_id"], before["parent_relation"]) != (row["parent_id"], row["parent_relation"])
            state_changed = (before["state_id"], before["state_relation"]) != (row["state_id"], row["state_relation"])
            if state_changed != item["state_changed"]:
                raise ValueError("delta state changed flag differs")
            if parent_changed != item["parent_changed"]:
                raise ValueError("delta parent changed flag differs")
            improved = before["parent_relation"] in MISSING and row["parent_relation"] == "source_admin_code"
            regressed = before["parent_relation"] == "source_admin_code" and row["parent_relation"] in MISSING
            if (improved,regressed) != (item["parent_improved"],item["parent_regressed"]):
                raise ValueError("delta parent quality flags differ")
            counts["changed_existing_ids"] += 1
            counts["parent_improved"] += improved
            counts["parent_regressed"] += regressed
            counts["name_updates"] += bool({"name","asciiname","alternatenames"} & set(fields))
            counts["coordinate_updates"] += bool({"latitude","longitude"} & set(fields))
        else:
            counts["new_ids"] += 1
            counts["new_locality_ids"] += row["feature_class"] == "P"
        for ref in (row["parent_id"], row["state_id"]):
            if ref.startswith("gn:"):
                p = delta["parent_evidence"].get(ref[3:])
                if not p or p["country_code"] != code:
                    raise ValueError("missing same-country parent evidence")
                # Parent/state code consistency, not a legal crosswalk.
                level = geonames.level(p)
                if ref == row["id"] and row["state_relation"] == "self_is_adm1" and level == 1:
                    continue
                if not level or level > 4 or not geonames.code_key(row, level) or geonames.code_key(row, level) != geonames.code_key(p, level):
                    raise ValueError("parent evidence code tuple differs")
    absent = delta["absent_ids"]
    if len(set(absent)) != len(absent) or any(i not in baseline or i in seen for i in absent):
        raise ValueError("invalid absent-source identity")
    if len(absent) != meta["geonames"]["source_absent_ids_retained_in_baseline"]:
        raise ValueError("absent-source count differs")
    unresolved_delta -= sum(baseline[i]["parent_relation"] in MISSING for i in absent)
    if baseline_unresolved!=meta["geonames"]["baseline_unresolved_parent_rows"] or baseline_unresolved+unresolved_delta!=meta["geonames"]["latest_unresolved_parent_rows"]:
        raise ValueError("unresolved parent counts differ")
    if meta["geonames"]["latest_rows"] != baseline_count - len(absent) + counts["new_ids"]:
        raise ValueError("latest identity arithmetic differs")
    for k in ("new_ids","new_locality_ids","changed_existing_ids","parent_improved","parent_regressed","name_updates","coordinate_updates"):
        if counts[k] != meta["geonames"][k]:
            raise ValueError("delta summary mismatch: " + k)
    hot_count = 0
    if "hotosm-points.json.gz" in meta["files"]:
        hot = read_payload(folder / "hotosm-points.json.gz", meta["files"]["hotosm-points.json.gz"])
        point_ids = set()
        for point in hot["points"]:
            if (point["osm_id"] in point_ids or not re.fullmatch(r"node/[1-9][0-9]*",point["osm_id"]) or
                point["source_adm0_pcode"] != meta["hotosm"]["alpha3"] or
                point["place"] not in PUBLIC_PLACES or not point["name"].strip() or
                not (-90 <= point["latitude"] <= 90 and -180 <= point["longitude"] <= 180)):
                raise ValueError("invalid HOT point")
            point_ids.add(point["osm_id"])
        hot_count = len(point_ids)
        if hot_count != meta["hotosm"]["counts"]["named_public_points"]:
            raise ValueError("HOT count mismatch")
        links, summary = corroborate(hot["points"], latest_iter(code,delta,root))
        if links != hot["candidates"] or summary != meta["hotosm"]["corroboration"]:
            raise ValueError("HOT cross-source candidate replay differs")
    for filename, info in meta["files"].items():
        if filename.endswith(".zip"):
            raw = (folder / filename).read_bytes()
            if len(raw) != info["bytes"] or digest(raw) != info["sha256"]:
                raise ValueError("retained source ZIP checksum differs")
            if filename == "EH.zip":
                new, source_count = latest_rows(folder/filename,code)
                old,_,_ = baseline_rows(code,root)
                replay, stats = compute_delta(old,new)
                if replay != delta or source_count!=meta["geonames"]["raw_source_rows"] or any(meta["geonames"][k]!=v for k,v in stats.items()):
                    raise ValueError("EH GeoNames source replay differs")
            if filename == "EH-hotosm.zip":
                points, counts, _ = hot_points(folder / filename, meta["hotosm"]["alpha3"])
                if points != hot["points"] or counts != meta["hotosm"]["counts"]:
                    raise ValueError("EH HOT source replay differs")
    result = {"rows": len(seen), "hotosm_points": hot_count, "scope": "pinned source-qualified differences and candidates; not official or deliverable addresses"}
    if "priority_sources" in meta:
        from .priority_sources import verify_priority
        result["priority_sources"] = verify_priority(folder,meta)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "search"))
    parser.add_argument("--country", required=True)
    parser.add_argument("--text", default="")
    args = parser.parse_args()
    if not re.fullmatch("[A-Z]{2}",args.country):
        parser.error("invalid country")
    folder = REGISTRY / "countries" / args.country
    meta = folder / "metadata.json"
    report = verify_overlay(folder, meta, args.country)
    if args.command == "search":
        m = json.loads(meta.read_text())
        delta = read_payload(folder/"geonames-delta.json.gz",m["files"]["geonames-delta.json.gz"])
        needle = normalized(args.text)
        matching = [x["row"] for x in delta["observations"] if needle in normalized(x["row"]["name"])]
        hot = []
        if "hotosm-points.json.gz" in m["files"]:
            hot = [x for x in read_payload(folder/"hotosm-points.json.gz",m["files"]["hotosm-points.json.gz"])["points"] if needle in normalized(x["name"])]
        report.update(geonames_delta_matches=len(matching),geonames_delta=matching[:20],hotosm_matches=len(hot),hotosm=hot[:20])
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
