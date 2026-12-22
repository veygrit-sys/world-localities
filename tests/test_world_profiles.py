"""Offline regression tests for the World-Profiles reference bridge."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from localities.country import ROOT, load_modules
from localities.world_profiles import _template_source, _validate_layers, export_references


class ProfileRefsTest(unittest.TestCase):
    def test_catalogs(self):
        refs = export_references()["profiles"]
        self.assertEqual(len(refs), 250)
        self.assertIn("NA", refs)
        self.assertIn("XK", refs)
        self.assertNotIn("XC", refs)
        self.assertEqual(refs["AX"]["address_template_source"], "FI")
        self.assertTrue(refs["AX"]["address_template_inherited"])
        modules = load_modules()
        postal = json.loads((ROOT / "postal/catalog.json").read_text(encoding="utf-8"))
        for country in modules["countries"]:
            self.assertEqual(refs[country["code"]]["layers"], country["layers"])
        for row in postal["countries"]:
            ref = refs[row["country_code"]]
            self.assertEqual(ref["distinct_codes"], row["distinct_codes"])
            self.assertEqual(ref["postal_collection_status"], row["collection_status"])
            self.assertEqual(ref["postal_system_status"], row["postal_system_status"])
            self.assertNotIn("deliverable", ref)

    def test_invalid_references(self):
        profiles = {"AX": {"country_code": "AX", "use_country": "FI"}}
        with self.assertRaisesRegex(ValueError, "missing"):
            _template_source("AX", profiles)
        profiles["FI"] = {"country_code": "FI", "use_country": "AX"}
        with self.assertRaisesRegex(ValueError, "cyclic"):
            _template_source("AX", profiles)
        modules = load_modules()
        bermuda = next(row for row in modules["countries"] if row["code"] == "BM")
        shared = next(layer for layer in bermuda["layers"] if layer["kind"] == "shared_records")
        shared["selector"]["value"] = "GB"
        with self.assertRaisesRegex(ValueError, "selector"):
            _validate_layers("BM", bermuda["layers"], modules["registries"])

    def test_snapshot(self):
        refs = export_references()["profiles"]
        profiles = {
            key: {"iso3": key + "A", "fields": {}, "links": {}, "extensions": {}}
            for key in refs
        }
        keys = ("inventory_state", "address_template_source", "postal_collection_status", "distinct_codes")
        local = {k: refs["AX"][k] for k in keys}
        profiles["AX"]["links"]["localities"] = local
        snapshot = {"schema": "world-profiles/v1", "profiles": profiles}
        with TemporaryDirectory() as directory:
            path = Path(directory) / "snapshot.json"

            def run():
                path.write_text(json.dumps(snapshot), encoding="utf-8")
                return export_references(world_profiles=path)["profiles"]

            self.assertEqual(run()["AX"]["iso3"], "AXA")
            local["address_template_source"] = "AX"
            with self.assertRaisesRegex(ValueError, "link mismatch"):
                run()
            local["address_template_source"] = "FI"
            profiles["NA"]["iso3"] = profiles["AX"]["iso3"]
            with self.assertRaisesRegex(ValueError, "duplicate iso3"):
                run()
            del profiles["NA"]
            with self.assertRaisesRegex(ValueError, "scope mismatch"):
                run()
            snapshot["schema"] = "unknown"
            with self.assertRaisesRegex(ValueError, "expected world-profiles"):
                run()
            path.write_text('{"schema": "a", "schema": "b"}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
                export_references(world_profiles=path)
