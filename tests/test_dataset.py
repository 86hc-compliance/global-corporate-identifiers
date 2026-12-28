#!/usr/bin/env python3
"""Unit tests for global-corporate-identifiers v1.0.0: schema, checksums, scenarios, JS parity, bundles, and Gate F."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sqlite3
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "examples"))
sys.path.insert(0, str(ROOT / "scripts"))

import archive_urls  # noqa: E402
from validate_identifier import CHECKSUM_REGISTRY, normalize_value, run_checksum, validate_identifier  # noqa: E402

DB_PATH = ROOT / "dist" / "corporate_identifiers.sqlite"
JSON_BUNDLE = ROOT / "dist" / "corporate_identifiers_full.json"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class TestIntegrityAndArtifacts(unittest.TestCase):
    def test_validate_script_passes(self) -> None:
        proc = subprocess.run([sys.executable, str(ROOT / "scripts" / "validate.py")], capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)

    def test_sqlite_foreign_keys_counts_and_views(self) -> None:
        conn = sqlite3.connect(str(DB_PATH))
        try:
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM jurisdictions").fetchone()[0], 256)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM v_kyb_jurisdiction_profiles").fetchone()[0], 100)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM v_jurisdiction_coverage WHERE coverage_status='covered'").fetchone()[0], 100)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM v_jurisdiction_coverage WHERE coverage_status='pending_research'").fetchone()[0], 156)
            self.assertGreaterEqual(conn.execute("SELECT COUNT(*) FROM v_corporate_identifiers_full").fetchone()[0], 160)
            self.assertGreaterEqual(conn.execute("SELECT COUNT(*) FROM v_official_registries_full").fetchone()[0], 100)
        finally:
            conn.close()

    def test_csv_utf8_no_bom_and_lf(self) -> None:
        for name in ("jurisdictions.csv", "corporate_identifiers.csv", "official_registries.csv", "kyb_jurisdiction_profiles.csv"):
            p = ROOT / "dist" / name
            raw = p.read_bytes()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), f"{name} must not have UTF-8 BOM")
            self.assertNotIn(b"\r\n", raw, f"{name} must use LF line endings")
            with p.open("r", encoding="utf-8", newline="") as fh:
                rows = list(csv.reader(fh))
            self.assertGreater(len(rows), 50, f"{name} unexpectedly small")

    def test_sha256sums_and_datapackage(self) -> None:
        sha_lines = (ROOT / "dist" / "SHA256SUMS.txt").read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(sha_lines), 7)
        for line in sha_lines:
            digest, fname = line.split("  ", 1)
            self.assertEqual(_sha256(ROOT / "dist" / fname), digest, f"SHA mismatch for {fname}")
        dp = json.loads((ROOT / "datapackage.json").read_text(encoding="utf-8"))
        self.assertEqual(dp["profile"], "data-package")
        for res in dp["resources"]:
            target = ROOT / res["path"]
            self.assertTrue(target.is_file(), f"Dangling datapackage path: {res['path']}")
            self.assertEqual(target.stat().st_size, res["bytes"])
            self.assertEqual(f"sha256:{_sha256(target)}", res["hash"])

    def test_release_bundles_zero_dangling(self) -> None:
        for bname in ("huggingface", "kaggle"):
            bdir = ROOT / "build" / bname
            self.assertTrue(bdir.is_dir(), f"Missing build/{bname}; run scripts/package_release.py")
            dp = json.loads((bdir / "datapackage.json").read_text(encoding="utf-8"))
            for res in dp["resources"]:
                self.assertTrue((bdir / res["path"]).is_file(), f"Dangling path in {bname}: {res['path']}")

    def test_svgs_zero_left_accent_bars(self) -> None:
        for svg_name in ("global-overview.svg", "global-overview.zh-CN.svg", "global-overview.zh-HK.svg"):
            txt = (ROOT / "assets" / svg_name).read_text(encoding="utf-8")
            self.assertNotRegex(txt, r'border-left\s*:')
            self.assertNotRegex(txt, r'<rect[^>]*width="[2-6]"[^>]*height="(?:1[2-9]|[2-9]\d|\d{3})"')

    def test_archive_urls_safety_invariants(self) -> None:
        # 1. Valid CDX HTTP 200 snapshot with 14-digit timestamp -> exact https://web.archive.org URL
        with mock.patch.object(
            archive_urls,
            "_fetch_json_with_backoff",
            return_value=[["timestamp", "original"], ["20261201120000", "https://mc.gov.sa"]],
        ):
            snap = archive_urls.lookup_cdx_snapshot("https://mc.gov.sa")
            self.assertEqual(snap, "https://web.archive.org/web/20261201120000/https://mc.gov.sa")

        # 2. Availability API returning http:// with status 200 -> normalized to https://
        with mock.patch.object(
            archive_urls,
            "_fetch_json_with_backoff",
            return_value={
                "archived_snapshots": {
                    "closest": {
                        "available": True,
                        "status": "200",
                        "url": "http://web.archive.org/web/20261201120000/https://www.growth.gov.ae",
                    }
                }
            },
        ):
            snap = archive_urls.lookup_available_snapshot("https://www.growth.gov.ae")
            self.assertEqual(snap, "https://web.archive.org/web/20261201120000/https://www.growth.gov.ae")

        # 3. Non-200 or unavailable response -> MUST return None (never fabricate archive_url)
        with mock.patch.object(
            archive_urls,
            "_fetch_json_with_backoff",
            return_value={"archived_snapshots": {"closest": {"available": True, "status": "404", "url": "https://web.archive.org/web/20261201120000/https://x.invalid"}}},
        ):
            self.assertIsNone(archive_urls.lookup_available_snapshot("https://x.invalid"))

        with mock.patch.object(
            archive_urls,
            "_fetch_json_with_backoff",
            return_value={"archived_snapshots": {}},
        ):
            self.assertIsNone(archive_urls.lookup_available_snapshot("https://x.invalid"))


class TestChecksumsAndScenarios(unittest.TestCase):
    def test_all_registered_checksums_pass_and_reject_mutation(self) -> None:
        bundle = json.loads(JSON_BUNDLE.read_text(encoding="utf-8"))
        tested_algs: set[str] = set()
        for row in bundle["corporate_identifiers"]:
            alg = row["checksum_algorithm"]
            if alg in ("none", "not_applicable"):
                continue
            tested_algs.add(alg)
            for ex in row["synthetic_examples"]:
                norm = normalize_value(ex, row["input_normalization"])
                ok, _ = run_checksum(alg, norm)
                self.assertTrue(ok, f"{alg} failed valid example {ex} -> {norm}")
            for bad in row["invalid_examples"]:
                norm = normalize_value(bad, row["input_normalization"])
                if re.fullmatch(row["regex_pattern"], norm):
                    ok, _ = run_checksum(alg, norm)
                    self.assertFalse(ok, f"{alg} accepted invalid example {bad} -> {norm}")
        self.assertEqual(tested_algs, set(CHECKSUM_REGISTRY.keys()), "Every registered checksum must be exercised by data/")

    def test_flagship_statutory_scenarios(self) -> None:
        # HK UBI / CR anti-confusion
        r1 = validate_identifier("HK", "12345678", db_path=DB_PATH)
        self.assertTrue(r1["valid"])
        self.assertEqual(r1["matched_identifier"], "HK-BRN-UBI")

        r2 = validate_identifier("HK", "12345678-000", db_path=DB_PATH)
        self.assertTrue(r2["valid"])
        self.assertEqual(r2["code"], "VALID_NORMALIZED")
        self.assertEqual(r2["normalized_value"], "12345678")

        r3 = validate_identifier("HK", "2442486", db_path=DB_PATH)
        self.assertFalse(r3["valid"])
        self.assertEqual(r3["code"], "HK_LEGACY_CR_NOT_TIN")

        r4 = validate_identifier("HK", "F0012345", db_path=DB_PATH)
        self.assertFalse(r4["valid"])
        self.assertEqual(r4["code"], "HK_NON_HK_CR_NOT_TIN")

        # Offshore Line 9c exempt & BM conditional
        ky = validate_identifier("KY", "", category="tax_id_tin", db_path=DB_PATH)
        self.assertTrue(ky["valid"])
        self.assertEqual(ky["status"], "not_legally_required")

        vg = validate_identifier("VG", "", category="tax_id_tin", db_path=DB_PATH)
        self.assertTrue(vg["valid"])
        self.assertEqual(vg["status"], "not_legally_required")

        bm = validate_identifier("BM", "12345678", category="tax_id_tin", db_path=DB_PATH)
        self.assertTrue(bm["valid"])
        self.assertEqual(bm["w8bene_guidance"]["identifier_status"], "conditional_line9b_or_9c")

        # US & US-DE W-9 treatment
        us = validate_identifier("US", "20-1234567", db_path=DB_PATH)
        self.assertTrue(us["valid"])
        self.assertEqual(us["w8bene_guidance"]["default_treatment"], "form_w9_us_entity")
        self.assertFalse(validate_identifier("US", "00-1234567", db_path=DB_PATH)["valid"])

        de_us = validate_identifier("US-DE", "1234567", db_path=DB_PATH)
        self.assertTrue(de_us["valid"])
        self.assertEqual(de_us["w8bene_guidance"]["default_treatment"], "form_w9_us_entity")

        # EU27 VAT links to EU-VIES; EORI links to EU-EOS
        de_vat = validate_identifier("DE", "DE123456788", category="vat_gst", db_path=DB_PATH)
        self.assertTrue(de_vat["valid"])
        self.assertEqual(de_vat["official_registries"][0]["registry_id"], "EU-VIES")
        eu_eori = validate_identifier("EU", "DE123456789012345", category="tax_id_tin", db_path=DB_PATH)
        self.assertTrue(eu_eori["valid"])
        self.assertEqual(eu_eori["official_registries"][0]["registry_id"], "EU-EOS")

        # Regression checks for tightened checksums & formats
        self.assertTrue(validate_identifier("GB", "GB123456782001", category="vat_gst", db_path=DB_PATH)["valid"])
        self.assertFalse(validate_identifier("GB", "GB123456789001", category="vat_gst", db_path=DB_PATH)["valid"])
        self.assertFalse(validate_identifier("GB", "GB000123456", category="vat_gst", db_path=DB_PATH)["valid"])
        self.assertTrue(validate_identifier("GB", "R0000123", category="company_registration_number", db_path=DB_PATH)["valid"])
        self.assertTrue(validate_identifier("FR", "35600000000048", category="company_registration_number", db_path=DB_PATH)["valid"])
        self.assertTrue(validate_identifier("FR", "35600000000051", category="company_registration_number", db_path=DB_PATH)["valid"])
        self.assertFalse(validate_identifier("FR", "35600000000054", category="company_registration_number", db_path=DB_PATH)["valid"])
        self.assertFalse(validate_identifier("FR", "12345678300012", category="company_registration_number", db_path=DB_PATH)["valid"])
        self.assertTrue(validate_identifier("FR", "FR11123456782", category="vat_gst", db_path=DB_PATH)["valid"])
        self.assertFalse(validate_identifier("FR", "FR12123456782", category="vat_gst", db_path=DB_PATH)["valid"])
        self.assertTrue(validate_identifier("SE", "556000-0019", category="unified_id", db_path=DB_PATH)["valid"])
        self.assertFalse(validate_identifier("SE", "850101-1231", category="unified_id", db_path=DB_PATH)["valid"])
        self.assertTrue(validate_identifier("IT", "01234560587", category="unified_id", db_path=DB_PATH)["valid"])
        self.assertFalse(validate_identifier("IT", "01234567897", category="unified_id", db_path=DB_PATH)["valid"])
        self.assertTrue(validate_identifier("DE", "DE123456788-00001", category="unified_id", db_path=DB_PATH)["valid"])
        self.assertFalse(validate_identifier("DE", "DE123456789-00001", category="unified_id", db_path=DB_PATH)["valid"])
        self.assertTrue(validate_identifier("ES", "A12345674", category="unified_id", db_path=DB_PATH)["valid"])
        self.assertFalse(validate_identifier("ES", "A1234567E", category="unified_id", db_path=DB_PATH)["valid"])
        self.assertFalse(validate_identifier("ES", "N00123455", category="unified_id", db_path=DB_PATH)["valid"])

        # Uncovered jurisdiction returns pending_research
        pend = validate_identifier("FJ", "12345", db_path=DB_PATH)
        self.assertFalse(pend["valid"])
        self.assertEqual(pend["status"], "jurisdiction_pending_research")

    def test_nodejs_validator_parity(self) -> None:
        cases = [
            ("HK", "12345678-000", None),
            ("HK", "2442486", None),
            ("HK", "F0012345", None),
            ("DE", "DE123456788", "vat_gst"),
            ("DE", "DE123456788-00001", "unified_id"),
            ("DE", "DE123456789-00001", "unified_id"),
            ("KY", "", "tax_id_tin"),
            ("BR", "PLACEHOLDER", None),
            ("JP", "5000001234567", None),
            ("GB", "GB123456782001", "vat_gst"),
            ("GB", "GB123456789001", "vat_gst"),
            ("GB", "GB000123456", "vat_gst"),
            ("FR", "FR11123456782", "vat_gst"),
            ("FR", "35600000000051", "company_registration_number"),
            ("SE", "850101-1231", "unified_id"),
            ("IT", "01234567897", "unified_id"),
            ("ES", "A1234567E", "unified_id"),
            ("US", "00-1234567", None),
            ("RU", "7700000016", "tax_id_tin"),
            ("RU", "7700000015", "tax_id_tin"),
            ("TH", "0105560123454", "unified_id"),
            ("PE", "20123456786", "unified_id"),
            ("CO", "900123456-8", "tax_id_tin"),
            ("TR", "1234567890", "tax_id_tin"),
            ("KZ", "200140012345", "unified_id"),
            ("IS", "5501234520", "unified_id"),
            ("FJ", "12345", None),
        ]
        # Build expected BR alpha dynamically to avoid hardcoding wrong check digits
        bundle = json.loads(JSON_BUNDLE.read_text(encoding="utf-8"))
        br_row = next(r for r in bundle["corporate_identifiers"] if r["identifier_id"] == "BR-CNPJ")
        cases[7] = ("BR", br_row["synthetic_examples"][1], None)

        for jc, val, cat in cases:
            py_res = validate_identifier(jc, val, cat, db_path=DB_PATH)
            cmd = ["node", str(ROOT / "examples" / "validate_identifier.mjs"), "--jurisdiction", jc, "--id", val]
            if cat:
                cmd += ["--category", cat]
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=False)
            js_res = json.loads(proc.stdout)
            self.assertEqual(js_res["valid"], py_res["valid"], f"valid mismatch for {(jc, val, cat)}")
            self.assertEqual(js_res["status"], py_res["status"], f"status mismatch for {(jc, val, cat)}")
            self.assertEqual(js_res["code"], py_res["code"], f"code mismatch for {(jc, val, cat)}")
            self.assertEqual(js_res["normalized_value"], py_res["normalized_value"], f"norm mismatch for {(jc, val, cat)}")


if __name__ == "__main__":
    unittest.main()
