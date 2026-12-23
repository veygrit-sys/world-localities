"""Verify all pinned gaps, source limits, and independent country operations."""
import json
from pathlib import Path
import tempfile
import unittest
from localities import country
from localities.geonames_supplement import CODES, ROOT, country_paths, search, verified_rows

REPOSITORY = ROOT.parents[1]

class GeoNamesSupplementTests(unittest.TestCase):
    def test_all_ten_pinned_sources_replay_and_preserve_scope(self):
        register = json.loads((ROOT / "gap-register-20261223.json").read_text())
        self.assertEqual({e["code"] for e in register["entries"]}, set(CODES))
        self.assertEqual(register["before"], {"format_only": 7, "partial_observations": 3, "source_layers_available": 240})
        self.assertEqual(register["after"], {"partial_observations": 1, "source_layers_available": 249})
        queue = json.loads((ROOT / "hierarchy-review-queue-20261223.json").read_text())
        self.assertEqual({e["code"] for e in queue["entries"]}, set(register["remaining_hierarchy_review_codes"]))
        self.assertTrue(all(e["status"] == "review_needed" and not e["national_completeness_verified"] for e in queue["entries"]))
        for entry in register["entries"]:
            code = entry["code"]
            with self.subTest(code=code):
                report = country.verify_country(code, REPOSITORY)
                self.assertEqual(report["status"], "passed", report)
                self.assertFalse(report["national_completeness_verified"])
                self.assertFalse(report["deliverability_verified"])
                self.assertFalse(entry["national_completeness_verified"])
                observed = next(l for l in report["layers"] if l["id"] == "geonames-gap-snapshot")
                self.assertEqual(observed["rows"], entry["counts"]["projected_rows"])
                self.assertEqual(country.inspect_country(code, REPOSITORY)["inventory_state"], entry["after"])

    def test_antarctic_stations_are_never_address_candidates(self):
        rows, summary = verified_rows(*country_paths("AQ"), "AQ")
        self.assertGreater(summary["counts"]["station_references"], 0)
        self.assertTrue(all(r["address_candidate"] == "0" for r in rows))
        self.assertEqual(search("AQ", candidates_only=True)["matching_rows"], 0)

    def test_query_country_isolation_and_real_names(self):
        for code, name in [("CD", "Kinshasa"), ("CR", "San José"), ("CU", "Havana"),
                           ("NG", "Abuja"), ("MA", "Rabat"), ("MG", "Antananarivo"),
                           ("BM", "Hamilton"), ("GL", "Nuuk"), ("PM", "Saint-Pierre")]:
            with self.subTest(code=code):
                result = search(code, text=name, limit=3)
                self.assertGreater(result["matching_rows"], 0, (code, name))
                self.assertTrue(all(r["country_code"] == code for r in result["records"]))
                self.assertLessEqual(len(result["records"]), 3)
                self.assertFalse(result["deliverability_verified"])

    def test_tampered_archive_and_wrong_country_fail(self):
        archive, metadata = country_paths("BM")
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "BM.zip"
            payload = archive.read_bytes()
            bad.write_bytes(payload[:-1] + bytes([payload[-1] ^ 1]))
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                verified_rows(bad, metadata, "BM")
            with self.assertRaisesRegex(ValueError, "provenance"):
                verified_rows(archive, metadata, "GL")
            wrong = Path(tmp) / "metadata.json"
            meta = json.loads(metadata.read_text())
            meta["counts"]["projected_rows"] += 1
            wrong.write_text(json.dumps(meta))
            with self.assertRaisesRegex(ValueError, "replay differs"):
                verified_rows(archive, wrong, "BM")

    def test_country_restore_includes_pinned_source(self):
        archive, metadata = country_paths("PM")
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "restored"
            self.assertEqual(country.restore_country("PM", output, REPOSITORY)["status"], "passed")
            for source in (archive, metadata):
                self.assertEqual((output / source.relative_to(REPOSITORY)).read_bytes(), source.read_bytes())

if __name__ == "__main__":
    unittest.main()
