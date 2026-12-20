"""Regression tests against the pinned source inventory. No upstream access."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from localities.country import ROOT
from localities.update_check import CATALOGS, _catalogs, _dependants, _validate_counts, update_check

BA = "official-ba-postal-directory-20261118"
FR = set("FR BL GF GP MF MQ NC PF PM RE TF WF YT".split())


class LocalityUpdateTest(unittest.TestCase):
    def test_inherited_templates_and_p1_actions(self):
        report = update_check(countries=["FR"])
        self.assertEqual(set(report["affected"]), FR)
        self.assertTrue(all(row["template"] == "FR" for row in report["affected"].values()))
        self.assertEqual(report["summary"]["with_lookup_rows"], 139)
        self.assertEqual({k: len(v) for k, v in report["p1"].items()},
                         {"retry_source": 9, "permission_review": 2, "extraction_review": 1})
        permissions = update_check(resume="permission_review")
        self.assertEqual(set(permissions["affected"]), {"NG", "VN"})
        self.assertEqual(set(permissions["p1"]), {"permission_review"})
        self.assertEqual(permissions["acquisition"], "not_attempted")

    def test_shared_input(self):
        report = update_check(paths=["registries/north-america/admin-seeds.json"], verify=True)
        self.assertEqual(report["locality_countries"], ["BM", "GL", "PM"])
        for result in report["verification"]["countries"].values():
            self.assertEqual(result["status"], "passed")
            self.assertFalse(result["deliverability_verified"])
        shared = update_check(sources=["geonames-postal-20261118"])
        self.assertEqual(len(shared["affected"]), 124)
        self.assertEqual(shared["locality_countries"], [])

    def test_legacy_pdf_is_replayed_but_excluded(self):
        report = update_check(sources=[BA, BA], verify=True)
        self.assertEqual(set(report["affected"]), {"BA"})
        result = report["verification"]["postal"]
        self.assertEqual(result["source_ids"], [BA])
        self.assertEqual(result["source_rows"], 556)
        self.assertEqual(result["lookup_source_rows"], 0)
        self.assertEqual(result["all_contributors_replayed"], ["BA"])

    def test_snapshot_diff(self):
        with TemporaryDirectory() as folder:
            base = Path(folder)
            for path in CATALOGS:
                (base / path).parent.mkdir(exist_ok=True)
                shutil.copyfile(ROOT / path, base / path)
            self.assertEqual(update_check(baseline=base)["affected"], {})
            path = base / "addressing/profiles.json"
            previous = json.loads(path.read_text(encoding="utf-8"))
            previous["profiles"]["FR"]["address_template"] += " old variant"
            previous["profiles"]["JP_ja"]["address_template"] += " old variant"
            path.write_text(json.dumps(previous), encoding="utf-8")
            self.assertEqual(set(update_check(baseline=base)["affected"]), FR | {"JP"})
            path = base / "postal/sources.json"
            manifest = json.loads(path.read_text(encoding="utf-8"))
            next(s for s in manifest["sources"] if s["id"] == BA)["licence"] = "former terms"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            self.assertEqual(update_check(baseline=base)["postal_sources"], [BA])

    def test_no_silent_skips(self):
        data = _catalogs(ROOT)
        data["postal"]["BA"]["lookup_source_rows"] = 556
        with self.assertRaisesRegex(ValueError, "lookup count"):
            _validate_counts(data)
        with self.assertRaisesRegex(ValueError, "unknown"):
            update_check(sources=["unknown"])
        with self.assertRaisesRegex(ValueError, "specify"):
            update_check(verify=True)
        self.assertEqual(len(update_check(paths=["localities/postal.py"])["affected"]), 250)
        data["addresses"]["profiles"]["PM"]["use_country"] = "GF"
        self.assertIn("PM", _dependants(["FR"], data["addresses"]))
