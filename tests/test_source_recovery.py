"""A failed source must remain visible without hiding the other attempts."""
import errno
from http.client import IncompleteRead
import io
import json
import socket
import ssl
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch
from urllib.error import HTTPError, URLError

from scripts import crown_four_localities as crown, europe_microstates as micro
from scripts.source_recovery import download_europe, load_inventory, select_entries, verify_saved_snapshots


class SourceRecovery(unittest.TestCase):
    def test_saved_raw_sources_and_compressed_indexes_replay(self):
        report = verify_saved_snapshots()
        self.assertEqual(report["microstates"]["records"], 63870)
        self.assertEqual(report["crown"]["records"], 27104)

    def test_review_keeps_every_historical_deferred_postal_decision(self):
        doc = load_inventory()
        refs = [ref for entry in doc["entries"] for ref in entry["previous_decisions"]]
        self.assertEqual(len(refs), 38)
        self.assertEqual(len({(ref["path"], ref["key"], ref["index"]) for ref in refs}), 38)

    def test_country_filter_keeps_permission_blocker(self):
        selected = select_entries(load_inventory(), country="VN", status="permission_review")
        self.assertEqual(len(selected), 1)
        self.assertFalse(selected[0]["commercial_use_cleared"])
        self.assertEqual(select_entries(load_inventory(), country="VN", status="recovered"), [])

    def test_failure_is_reported_and_every_other_source_is_attempted(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            def acquire(source, root):
                if source == "AD":
                    raise OSError("temporary upstream failure")
                return {"country": source, "sha256": "a" * 64}
            with patch.object(micro, "download", side_effect=acquire) as call:
                report = download_europe("microstates", directory, directory / "report.json")
            self.assertEqual([item.args[0] for item in call.call_args_list], list(micro.CODES))
            self.assertEqual(report["failed"], 1)
            self.assertEqual(report["successful"], 5)
            self.assertTrue(report["completed"])
            self.assertFalse(report["index_built"])
            self.assertEqual(report, json.loads((directory / "report.json").read_text()))
            self.assertEqual(report["results"][0]["status"], "failed")

    def test_report_records_partial_progress_if_interrupted(self):
        with TemporaryDirectory() as tmp:
            report_path = Path(tmp) / "report.json"
            with patch.object(crown, "download", side_effect=[{"source_id": "guernsey-jersey"},
                                                               KeyboardInterrupt()]):
                with self.assertRaises(KeyboardInterrupt):
                    download_europe("crown", Path(tmp), report_path)
            self.assertFalse(json.loads(report_path.read_text())["completed"])
            self.assertEqual(len(json.loads(report_path.read_text())["results"]), 1)

    @patch("scripts.source_recovery.time.sleep")
    def test_unreachable_retries_only_the_failed_source(self, sleep):
        first, second = crown.EXTRACTS
        error = URLError(OSError(errno.ENETUNREACH, "Network is unreachable"))
        with TemporaryDirectory() as tmp, patch.object(
            crown, "download", side_effect=[{"source_id": first}, error, {"source_id": second}]
        ) as download:
            report = download_europe("crown", tmp, Path(tmp) / "report.json")
            self.assertEqual([c.args[0] for c in download.call_args_list], [first, second, second])
            self.assertEqual([r["attempts"] for r in report["results"]], [1, 2])
            self.assertEqual(report["results"][1]["failures"][0]["category"], "transfer")
            self.assertEqual((report["successful"], report["failed"]), (2, 0))
            self.assertEqual(report, json.loads((Path(tmp) / "report.json").read_text()))
        sleep.assert_called_once_with(2)

    @patch("scripts.source_recovery.time.sleep")
    def test_transient_errors_exhaust_budget_and_keep_remaining_sources(self, sleep):
        errors = [TimeoutError(), URLError(socket.gaierror(socket.EAI_AGAIN, "DNS")), TimeoutError()]
        with TemporaryDirectory() as tmp, patch.object(crown, "download", side_effect=errors + [{}]):
            report = download_europe("crown", tmp, Path(tmp) / "report.json")
            self.assertEqual((report["successful"], report["failed"]), (1, 1))
            self.assertEqual(report["results"][0]["attempts"], 3)
            self.assertEqual(report["results"][0]["status"], "failed")
            self.assertIsNone(report["results"][0]["retry_in_seconds"])
            self.assertFalse(report["deliverability_verified"])
        self.assertEqual(sleep.call_args_list, [call(2), call(5)])

    @patch("scripts.source_recovery.time.sleep")
    def test_http_hold_and_validation_are_not_bypassed(self, sleep):
        def http(code, hold):
            return HTTPError("https://example.invalid/", code, "unavailable", {"Retry-After": hold}, io.BytesIO())

        failures = [http(429, "8"), {}, http(503, "600"), http(403, "1"),
                    ValueError("redirect refused"), URLError(ssl.SSLCertVerificationError()),
                    PermissionError("local write denied")]
        with TemporaryDirectory() as tmp, patch.object(micro, "download", side_effect=failures):
            report = download_europe("microstates", tmp, Path(tmp) / "report.json")
            self.assertEqual(report["failed"], 5)
            self.assertEqual([r["category"] for r in report["results"][1:]],
                             ["http", "http", "validation", "transfer", "local_io"])
            self.assertEqual(report["results"][1]["http_status"], 503)
        sleep.assert_called_once_with(8)

    @patch("scripts.source_recovery.time.sleep")
    def test_truncated_stream_restarts_clean_and_bad_redirect_stays_failed(self, sleep):
        first, second = crown.EXTRACTS

        class Response(io.BytesIO):
            status = 200

            def geturl(self):
                return crown.EXTRACTS[first]

        class Interrupted(Response):
            def read(self, size):
                data = super().read(size)
                if not data:
                    raise IncompleteRead(b"")
                return data

        streams = [Interrupted(b"discard"), Response(b"complete"), Response(b"wrong region")]
        with TemporaryDirectory() as tmp, patch.object(crown, "urlopen", side_effect=streams) as request:
            directory = Path(tmp)
            report = download_europe("crown", directory, directory / "report.json")
            self.assertEqual(request.call_count, 3)
            self.assertEqual((directory / (first + "-latest.osm.pbf")).read_bytes(), b"complete")
            self.assertEqual(report["results"][0]["pin"]["bytes"], 8)
            self.assertEqual(report["results"][1]["category"], "validation")
            self.assertFalse((directory / (second + "-source-pin.json")).exists())
            self.assertFalse(list(directory.glob("*.partial")))
        sleep.assert_called_once_with(2)

    def test_existing_receipt_is_not_overwritten(self):
        with TemporaryDirectory() as tmp:
            report = Path(tmp) / "report.json"
            report.write_text("previous snapshot")
            with patch.object(crown, "download") as call:
                with self.assertRaises(ValueError):
                    download_europe("crown", Path(tmp), report)
            call.assert_not_called()
            self.assertEqual(report.read_text(), "previous snapshot")


if __name__ == "__main__":
    unittest.main()
