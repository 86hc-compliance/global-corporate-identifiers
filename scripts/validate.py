#!/usr/bin/env python3
"""Validate schemas, FKs, regexes, checksums, anti-confusion rules, URLs, PII, and coverage (Gates A–H)."""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_DIR = ROOT / "schema"
DATA_DIR = ROOT / "data"
ID_DIR = DATA_DIR / "identifiers"
REG_DIR = DATA_DIR / "registries"

sys.path.insert(0, str(ROOT / "examples"))
from validate_identifier import CHECKSUM_REGISTRY, normalize_value, run_checksum  # noqa: E402

FORBIDDEN_HOSTS = {
    "example.com", "www.example.com", "example.org", "www.example.org", "localhost", "127.0.0.1",
}
ALL_TIER_HOST_SUFFIX_BANS = (".r2.dev",)
ALLOWED_ARCHIVE_HOSTS = {"web.archive.org", "perma.cc", "archive.ph", "archive.today"}

APP61_CODES = {
    "AE", "AR", "AT", "AU", "BE", "BG", "BM", "BR", "CA", "CH", "CL", "CN", "CY", "CZ", "DE",
    "DK", "EE", "ES", "FI", "FR", "GB", "GG", "GR", "HK", "HR", "HU", "ID", "IE", "IL", "IM",
    "IN", "IT", "JE", "JP", "KR", "KY", "LT", "LU", "LV", "MT", "MX", "MY", "NL", "NO", "NZ",
    "PH", "PL", "PT", "RO", "SA", "SE", "SG", "SI", "SK", "TH", "TR", "TW", "US", "VG", "VN", "ZA",
}
EU27_CODES = {
    "AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GR", "HR", "HU",
    "IE", "IT", "LT", "LU", "LV", "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK",
}
OECD38_CODES = {
    "AU", "AT", "BE", "CA", "CH", "CL", "CO", "CR", "CZ", "DE", "DK", "EE", "ES", "FI",
    "FR", "GB", "GR", "HU", "IE", "IL", "IS", "IT", "JP", "KR", "LT", "LU", "LV", "MX",
    "NL", "NO", "NZ", "PL", "PT", "SE", "SI", "SK", "TR", "US",
}
G20_CODES = {
    "AR", "AU", "BR", "CA", "CN", "DE", "EU", "FR", "GB", "ID", "IN", "IT", "JP", "KR",
    "MX", "RU", "SA", "TR", "US", "ZA",
}
ASEAN10_CODES = {"BN", "ID", "KH", "LA", "MM", "MY", "PH", "SG", "TH", "VN"}
GCC6_CODES = {"AE", "BH", "KW", "OM", "QA", "SA"}
REQUIRED_SUBDIVS = {"EU", "AE-DIFC", "AE-ADGM", "US-DE", "US-WY", "US-CA", "US-NY"}
TARGET_100 = (
    APP61_CODES | {"RU", "CO", "CR", "IS", "MO", "BN", "KH", "LA", "MM", "BH", "KW", "OM", "QA",
                     "MU", "SC", "PA", "BS", "BZ", "BB", "GI", "LI", "MC", "AI", "CW", "MH",
                     "EG", "KE", "KZ", "NG", "PE", "UA", "UY"} | REQUIRED_SUBDIVS
)

FORBIDDEN_HK_TERMS = ("营业执照", "工商局", "市场监管局", "法人代表", "法定代表人", "底册", "存盘", "存盤", "年检", "商登号", "公注处", "破管署", "CRN")
FORBIDDEN_TC_TERMS = ("紐西蘭", "義大利", "沙烏地", "幾內亞", "快取", "列印", "線上", "資訊", "軟體", "硬體", "網路", "數位", "專案", "帳號", "賬戶", "隱私", "身分證", "洗錢防制", "最佳化", "行銷", "週年", "恆誠", "匯豐", "税務", "啓", "説", "閲", "鋭")
FORBIDDEN_TRUNCATED_NAMES = (
    "奥地欧盟", "比利欧盟", "保加欧盟", "爱沙欧盟", "西班欧盟", "葡萄欧盟", "罗马欧盟",
    "斯洛欧盟", "克罗欧盟", "意大欧盟", "立陶欧盟", "拉脱欧盟", "匈牙欧盟",
    "根西島公", "库拉索工", "巴拿马公", "塞舌尔金", "尼日税号", "乌克税号", "乌拉税号", "卡塔税务",
)
REAL_ENTITY_BANS = (
    "66820292", "7707083893", "552032534", "55203253400018", "FR40552032534",
    "2208162517", "556016-0680", "SE556016068001", "DE129273398", "5260250995",
    "PL5260250995", "094014201", "EL094014201", "0403170701", "BE0403170701",
    "51824753556", "004085616", "CHE-105.847.292", "8700110005901", "9100001201000",
)  # Never place real entity IDs (HC Business BRN or known public corporates) as synthetic examples.


def build_format_checker() -> FormatChecker:
    checker = FormatChecker()

    @checker.checks("date", ValueError)
    def check_date(value: Any) -> bool:
        if not isinstance(value, str):
            return True
        if len(value) != 10:
            raise ValueError("date must be YYYY-MM-DD")
        datetime.date.fromisoformat(value)
        return True

    @checker.checks("uri", ValueError)
    def check_uri(value: Any) -> bool:
        if not isinstance(value, str):
            return True
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("uri must use http or https scheme with non-empty host")
        return True

    return checker


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def validate_schema(data: Any, schema_path: Path, label: str, checker: FormatChecker, errors: list[str]) -> None:
    schema = load_json(schema_path)
    Draft202012Validator.check_schema(schema)
    v = Draft202012Validator(schema, format_checker=checker)
    for err in sorted(v.iter_errors(data), key=lambda e: list(e.absolute_path)):
        p = ".".join(str(x) for x in err.absolute_path) or "<root>"
        errors.append(f"[GATE-A SCHEMA] {label} at {p}: {err.message}")


def check_url_hygiene(url: str | None, label: str, errors: list[str]) -> None:
    if not url:
        return
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host in FORBIDDEN_HOSTS:
        errors.append(f"[GATE-E URL] {label}: forbidden placeholder host '{host}' ({url})")
    if any(host.endswith(sfx) for sfx in ALL_TIER_HOST_SUFFIX_BANS):
        errors.append(f"[GATE-E URL] {label}: anonymous object-storage host '{host}' banned ({url})")
    if host == "wikipedia.org" or host.endswith(".wikipedia.org"):
        errors.append(f"[GATE-E URL] {label}: Wikipedia not permitted ({url})")
    if host in {"un.org", "www.un.org"} and parsed.path.strip("/") == "":
        errors.append(f"[GATE-E URL] {label}: bare un.org homepage not permitted")


def check_archive_url(url: str | None, label: str, errors: list[str]) -> None:
    if not url:
        return
    host = (urlparse(url).hostname or "").lower()
    if host not in ALLOWED_ARCHIVE_HOSTS:
        errors.append(f"[GATE-E ARCHIVE] {label}: host '{host}' not in {sorted(ALLOWED_ARCHIVE_HOSTS)}")


def check_tc_text(text: str | None, label: str, errors: list[str]) -> None:
    if not text:
        return
    for bad in FORBIDDEN_TC_TERMS:
        if bad in text:
            errors.append(f"[GATE-F TC] {label}: forbidden Taiwan/variant term '{bad}' in '{text}'")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate global-corporate-identifiers dataset (Gates A–H).")
    parser.add_argument("--allow-partial", action="store_true", help="Skip exact 100-jurisdiction completeness gate during phased ingestion.")
    args = parser.parse_args()

    errors: list[str] = []
    checker = build_format_checker()

    jur_path = DATA_DIR / "jurisdictions.json"
    jurisdictions = load_json(jur_path)
    validate_schema(jurisdictions, SCHEMA_DIR / "jurisdictions.schema.json", "data/jurisdictions.json", checker, errors)

    id_files = sorted(ID_DIR.glob("*.json")) if ID_DIR.is_dir() else []
    reg_files = sorted(REG_DIR.glob("*.json")) if REG_DIR.is_dir() else []

    loaded_ids: list[tuple[str, list[dict[str, Any]]]] = []
    for f in id_files:
        rel = f"data/identifiers/{f.name}"
        d = load_json(f)
        validate_schema(d, SCHEMA_DIR / "corporate_identifiers.schema.json", rel, checker, errors)
        if isinstance(d, list):
            loaded_ids.append((rel, d))

    loaded_regs: list[tuple[str, list[dict[str, Any]]]] = []
    for f in reg_files:
        rel = f"data/registries/{f.name}"
        d = load_json(f)
        validate_schema(d, SCHEMA_DIR / "official_registries.schema.json", rel, checker, errors)
        if isinstance(d, list):
            loaded_regs.append((rel, d))

    if errors:
        print(f"Schema validation FAILED with {len(errors)} error(s):")
        for e in errors:
            print("  -", e)
        return 1

    # Gate A: PKs, self-FKs, URL & TC checks on jurisdictions
    jur_map: dict[str, dict[str, Any]] = {}
    for i, j in enumerate(jurisdictions):
        code = j["code"]
        if code in jur_map:
            errors.append(f"[GATE-A PK] data/jurisdictions.json[{i}]: duplicate code '{code}'")
        jur_map[code] = j
        check_url_hygiene(j.get("crs_oecd_tin_portal_url"), f"jurisdictions[{code}].crs_oecd_tin_portal_url", errors)
        check_tc_text(j.get("name_zh_hk"), f"jurisdictions[{code}].name_zh_hk", errors)

    for i, j in enumerate(jurisdictions):
        parent = j["parent_code"]
        if parent is not None:
            if parent == j["code"]:
                errors.append(f"[GATE-A FK] jurisdictions[{j['code']}]: self-parent forbidden")
            elif parent not in jur_map:
                errors.append(f"[GATE-A FK] jurisdictions[{j['code']}]: unknown parent_code '{parent}'")

    # Gate A/E/F: registries
    reg_map: dict[str, dict[str, Any]] = {}
    reg_jur_codes: set[str] = set()
    for rel, rows in loaded_regs:
        for i, r in enumerate(rows):
            rid = r["registry_id"]
            jc = r["jurisdiction_code"]
            if rid in reg_map:
                errors.append(f"[GATE-A PK] {rel}[{i}]: duplicate registry_id '{rid}'")
            if jc not in jur_map:
                errors.append(f"[GATE-A FK] {rel}[{i}]: unknown jurisdiction_code '{jc}'")
            reg_map[rid] = r
            reg_jur_codes.add(jc)
            check_url_hygiene(r.get("search_url"), f"{rel}[{rid}].search_url", errors)
            check_url_hygiene(r.get("api_docs_url"), f"{rel}[{rid}].api_docs_url", errors)
            check_url_hygiene(r.get("legal_source_url"), f"{rel}[{rid}].legal_source_url", errors)
            check_archive_url(r.get("archive_url"), f"{rel}[{rid}].archive_url", errors)
            check_tc_text(r.get("registry_name_zh_hk"), f"{rel}[{rid}].registry_name_zh_hk", errors)
            check_tc_text(r.get("governing_authority_zh_hk"), f"{rel}[{rid}].governing_authority_zh_hk", errors)
            if not (r.get("governing_authority_zh_cn") or "").strip():
                errors.append(f"[GATE-F I18N] {rel}[{rid}]: governing_authority_zh_cn must be non-empty")
            if not (r.get("governing_authority_zh_hk") or "").strip():
                errors.append(f"[GATE-F I18N] {rel}[{rid}]: governing_authority_zh_hk must be non-empty")
            if jc == "HK":
                hk_blob = " ".join(str(r.get(k) or "") for k in ("registry_name_en", "registry_name_zh_cn", "registry_name_zh_hk", "governing_authority_en", "governing_authority_zh_cn", "governing_authority_zh_hk"))
                for bad in FORBIDDEN_HK_TERMS:
                    if bad in hk_blob:
                        errors.append(f"[GATE-F HK] {rel}[{rid}]: forbidden HK term '{bad}'")

    # Gate A–F: corporate identifiers
    id_map: dict[str, dict[str, Any]] = {}
    id_jur_codes: set[str] = set()
    id_by_jur: dict[str, list[dict[str, Any]]] = {}
    alg_counts: Counter[str] = Counter()
    tier_counts: Counter[str] = Counter()
    cat_counts: Counter[str] = Counter()

    for rel, rows in loaded_ids:
        for i, row in enumerate(rows):
            iid = row["identifier_id"]
            jc = row["jurisdiction_code"]
            if iid in id_map:
                errors.append(f"[GATE-A PK] {rel}[{i}]: duplicate identifier_id '{iid}'")
            if jc not in jur_map:
                errors.append(f"[GATE-A FK] {rel}[{i}]: unknown jurisdiction_code '{jc}'")
            vrid = row.get("verification_registry_id")
            if vrid is not None and vrid not in reg_map:
                errors.append(f"[GATE-A FK] {rel}[{i}]: unknown verification_registry_id '{vrid}'")

            id_map[iid] = row
            id_jur_codes.add(jc)
            id_by_jur.setdefault(jc, []).append(row)
            alg = row["checksum_algorithm"]
            alg_counts[alg] += 1
            tier_counts[row["verification_tier"]] += 1
            cat_counts[row["identifier_category"]] += 1

            # Gate E: URLs
            check_url_hygiene(row.get("source_url"), f"{rel}[{iid}].source_url", errors)
            check_archive_url(row.get("archive_url"), f"{rel}[{iid}].archive_url", errors)

            # Gate F: TC & HK & truncation & synthetic PII guards
            check_tc_text(row.get("official_name_zh_hk"), f"{rel}[{iid}].official_name_zh_hk", errors)
            check_tc_text(row.get("issuing_authority_zh_hk"), f"{rel}[{iid}].issuing_authority_zh_hk", errors)
            if not (row.get("issuing_authority_zh_cn") or "").strip():
                errors.append(f"[GATE-F I18N] {rel}[{iid}]: issuing_authority_zh_cn must be non-empty")
            if not (row.get("issuing_authority_zh_hk") or "").strip():
                errors.append(f"[GATE-F I18N] {rel}[{iid}]: issuing_authority_zh_hk must be non-empty")
            for nk in ("official_name_zh_cn", "official_name_zh_hk"):
                nval = row.get(nk) or ""
                for trunc in FORBIDDEN_TRUNCATED_NAMES:
                    if trunc == "根西島公":
                        if nval == "根西島公" or nval.startswith("根西島公編號") or nval.endswith("根西島公"):
                            errors.append(f"[GATE-F TRUNC] {rel}[{iid}].{nk}: truncated name fragment '{trunc}' in '{nval}'")
                    elif trunc in nval:
                        errors.append(f"[GATE-F TRUNC] {rel}[{iid}].{nk}: truncated name fragment '{trunc}' in '{nval}'")
            if jc == "HK":
                hk_blob = " ".join(str(row.get(k) or "") for k in ("official_name_en", "official_name_zh_cn", "official_name_zh_hk", "abbreviation", "issuing_authority_zh_cn", "issuing_authority_zh_hk", "notes"))
                for bad in FORBIDDEN_HK_TERMS:
                    if bad in hk_blob:
                        errors.append(f"[GATE-F HK] {rel}[{iid}]: forbidden HK term '{bad}'")

            for ex in row["synthetic_examples"]:
                if ex in REAL_ENTITY_BANS:
                    errors.append(f"[GATE-F PII] {rel}[{iid}]: real entity identifier '{ex}' forbidden as synthetic example")

            # Gate C: checksum registry & evidence tier
            if alg not in ("none", "not_applicable"):
                if alg not in CHECKSUM_REGISTRY:
                    errors.append(f"[GATE-C CHECKSUM] {rel}[{iid}]: unregistered algorithm '{alg}'")
                if row["verification_tier"] == "secondary_reference":
                    errors.append(f"[GATE-C TIER] {rel}[{iid}]: checksum algorithm '{alg}' forbidden under secondary_reference")

            # Gate B: regex compilation + JS portability + length tightness + synthetic/invalid closed loop
            pat = row["regex_pattern"]
            if row["status"] != "not_issued":
                if row["length_min"] is not None and row["length_max"] is not None:
                    if row["length_min"] > row["length_max"]:
                        errors.append(f"[GATE-B LEN] {rel}[{iid}]: length_min > length_max")
                    m_fix = re.fullmatch(r"\^(?:([A-Z]{1,3}))?(?:\\d|\[[0-9]+\])\{(\d+)\}\$", pat)
                    if m_fix:
                        expected_len = len(m_fix.group(1) or "") + int(m_fix.group(2))
                        if row["length_min"] != expected_len or row["length_max"] != expected_len:
                            errors.append(f"[GATE-B LEN] {rel}[{iid}]: fixed-length regex '{pat}' expects [{expected_len},{expected_len}], got [{row['length_min']},{row['length_max']}]")
                if "(?P<" in pat or "\\A" in pat or "\\Z" in pat:
                    errors.append(f"[GATE-B REGEX] {rel}[{iid}]: Python-only regex syntax in '{pat}'")
                try:
                    compiled = re.compile(pat)
                except re.error as exc:
                    errors.append(f"[GATE-B REGEX] {rel}[{iid}]: invalid regex '{pat}': {exc}")
                    continue

                for ex in row["synthetic_examples"]:
                    norm = normalize_value(ex, row["input_normalization"])
                    if row["length_min"] is not None and not (row["length_min"] <= len(norm) <= row["length_max"]):
                        errors.append(f"[GATE-B EX] {rel}[{iid}]: synthetic '{ex}' -> '{norm}' len {len(norm)} outside [{row['length_min']},{row['length_max']}]")
                    if not compiled.fullmatch(norm):
                        errors.append(f"[GATE-B EX] {rel}[{iid}]: synthetic '{ex}' -> '{norm}' failed regex '{pat}'")
                    else:
                        ok, code_out = run_checksum(alg, norm)
                        if not ok:
                            errors.append(f"[GATE-B EX] {rel}[{iid}]: synthetic '{ex}' -> '{norm}' failed checksum {alg} ({code_out})")

                for bad_ex in row["invalid_examples"]:
                    norm = normalize_value(bad_ex, row["input_normalization"])
                    matches_re = bool(compiled.fullmatch(norm))
                    if matches_re:
                        ok, _ = run_checksum(alg, norm)
                        if ok:
                            errors.append(f"[GATE-B NEG] {rel}[{iid}]: invalid example '{bad_ex}' -> '{norm}' unexpectedly PASSED regex & checksum")

    # Gate D: Anti-confusion statutory invariants & TIN-to-registry coherence
    for iid, row in sorted(id_map.items()):
        vrid = row.get("verification_registry_id")
        if row["status"] == "not_issued" and vrid is not None:
            errors.append(f"[GATE-D REG] {iid}: status='not_issued' MUST have verification_registry_id=null (got '{vrid}')")
        if row["identifier_category"] == "tax_id_tin" and vrid is not None and vrid in reg_map:
            rscope = reg_map[vrid]["registry_scope"]
            if rscope not in ("tax_tin_verification", "unified_business_registry", "supranational_interconnection"):
                errors.append(f"[GATE-D REG] {iid}: tax_id_tin linked to incompatible registry '{vrid}' (scope='{rscope}')")

    if "HK-BRN-UBI" in id_map:
        hk_brn = id_map["HK-BRN-UBI"]
        if hk_brn["transition_effective_date"] != "2023-12-27":
            errors.append("[GATE-D HK] HK-BRN-UBI transition_effective_date must be '2023-12-27'")
        if hk_brn["w8bene_line9b_status"] != "primary_ftin_line9b":
            errors.append("[GATE-D HK] HK-BRN-UBI w8bene_line9b_status must be 'primary_ftin_line9b'")
    if "HK-CR-LEGACY" in id_map:
        hk_cr = id_map["HK-CR-LEGACY"]
        if hk_cr["transition_effective_date"] != "2023-12-26":
            errors.append("[GATE-D HK] HK-CR-LEGACY transition_effective_date must be '2023-12-26'")
        if hk_cr["status"] != "legacy_discontinued" or hk_cr["w8bene_line9b_status"] != "do_not_use_not_ftin":
            errors.append("[GATE-D HK] HK-CR-LEGACY must be legacy_discontinued and do_not_use_not_ftin")

    for jc in sorted(id_jur_codes):
        if jc in ("US", "US-DE", "US-WY", "US-CA", "US-NY"):
            if jur_map[jc]["w8bene_default_treatment"] != "form_w9_us_entity":
                errors.append(f"[GATE-D US] {jc} w8bene_default_treatment must be 'form_w9_us_entity'")
        elif jc != "EU":
            cats = {r["identifier_category"] for r in id_by_jur[jc]}
            if not ({"tax_id_tin", "unified_id"} & cats):
                errors.append(f"[GATE-D TIN] {jc} must declare at least one tax_id_tin or unified_id rule (use status='not_issued' if none issued)")

    # Gate G: 100-jurisdiction completeness
    if not args.allow_partial:
        missing_id = sorted(TARGET_100 - id_jur_codes)
        missing_reg = sorted(TARGET_100 - reg_jur_codes)
        extra_id = sorted(id_jur_codes - TARGET_100)
        if missing_id:
            errors.append(f"[GATE-G COVERAGE] missing identifier files for ({len(missing_id)}): {missing_id}")
        if missing_reg:
            errors.append(f"[GATE-G COVERAGE] missing registry files for ({len(missing_reg)}): {missing_reg}")
        if extra_id:
            errors.append(f"[GATE-G COVERAGE] unexpected covered jurisdictions outside v1.0.0 TARGET_100: {extra_id}")
        for name, grp in (("G20", G20_CODES), ("EU27", EU27_CODES), ("OECD38", OECD38_CODES), ("ASEAN10", ASEAN10_CODES), ("GCC6", GCC6_CODES), ("app61", APP61_CODES)):
            miss = sorted(grp - id_jur_codes)
            if miss:
                errors.append(f"[GATE-G BLOC] {name} incomplete, missing: {miss}")
        iso_count = sum(1 for j in jurisdictions if not j["is_subdivision"])
        if iso_count != 249 or len(jurisdictions) != 256:
            errors.append(f"[GATE-G MASTER] expected 249 ISO 3166-1 + 7 sub/EU = 256 jurisdictions, got iso={iso_count}, total={len(jurisdictions)}")

    # Gate F (static scan on README/DATA_DICTIONARY if present)
    for tc_doc in (ROOT / "README.zh-HK.md", ROOT / "platforms" / "data-gov-hk" / "DATA_DICTIONARY.zh-HK.md"):
        if tc_doc.is_file():
            check_tc_text(tc_doc.read_text(encoding="utf-8"), tc_doc.name, errors)

    if errors:
        print(f"Validation FAILED with {len(errors)} error(s):")
        for e in errors:
            print("  -", e)
        return 1

    real_algs = sum(v for k, v in alg_counts.items() if k not in ("none", "not_applicable"))
    print(f"Validation PASSED ({'partial' if args.allow_partial else 'full v1.0.0'} Gates A–G):")
    print(f"  - jurisdictions:          {len(jurisdictions)} ({len(id_jur_codes)} covered, {len(jurisdictions) - len(id_jur_codes)} pending_research)")
    print(f"  - corporate_identifiers:  {len(id_map)} rules across {len(loaded_ids)} files ({real_algs} with verified checksums)")
    print(f"  - official_registries:    {len(reg_map)} registries across {len(loaded_regs)} files")
    print(f"  - categories:             {dict(sorted(cat_counts.items()))}")
    print(f"  - verification_tiers:     {dict(sorted(tier_counts.items()))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
