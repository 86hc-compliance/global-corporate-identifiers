#!/usr/bin/env python3
"""Compile raw JSON tables into SQLite (3 tables + 4 views), RFC 4180 CSVs, JSON bundle, SHA256SUMS, and datapackage.json."""

from __future__ import annotations

import csv
import hashlib
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
ID_DIR = DATA_DIR / "identifiers"
REG_DIR = DATA_DIR / "registries"
DIST_DIR = ROOT / "dist"

SCHEMA_VERSION = "1.0.0"

DDL = """
PRAGMA foreign_keys = ON;

CREATE TABLE jurisdictions (
    code                      TEXT PRIMARY KEY,
    alpha3                    TEXT,
    numeric_code              TEXT,
    name_en                   TEXT NOT NULL,
    name_zh_cn                TEXT NOT NULL,
    name_zh_hk                TEXT NOT NULL,
    parent_code               TEXT REFERENCES jurisdictions(code),
    jurisdiction_type         TEXT NOT NULL CHECK (jurisdiction_type IN (
                                'sovereign_state','special_administrative_region','dependent_territory',
                                'subnational_state','financial_free_zone','supranational_union'
                              )),
    is_subdivision            INTEGER NOT NULL CHECK (is_subdivision IN (0, 1)),
    region                    TEXT NOT NULL CHECK (region IN (
                                'APAC','Europe','Americas','MENA','Sub-Saharan Africa','Caribbean & Offshore','Antarctica'
                              )),
    blocs_json                TEXT NOT NULL,
    tax_transparency_regime   TEXT NOT NULL CHECK (tax_transparency_regime IN (
                                'standard_cit','territorial_tax','no_cit_offshore',
                                'mne_pillar2_cit_only','financial_free_zone_regime','not_applicable'
                              )),
    is_offshore_ftin_exempt   INTEGER NOT NULL CHECK (is_offshore_ftin_exempt IN (0, 1)),
    w8bene_default_treatment  TEXT NOT NULL CHECK (w8bene_default_treatment IN (
                                'line_9b_required','line_9c_not_legally_required',
                                'line_9b_or_9c_conditional','form_w9_us_entity','not_assessed'
                              )),
    crs_oecd_tin_portal_url   TEXT,
    notes                     TEXT
);

CREATE TABLE official_registries (
    registry_id                       TEXT PRIMARY KEY,
    jurisdiction_code                 TEXT NOT NULL REFERENCES jurisdictions(code),
    registry_scope                    TEXT NOT NULL CHECK (registry_scope IN (
                                        'corporate_registry','tax_tin_verification','vat_gst_verification',
                                        'unified_business_registry','beneficial_ownership_register','supranational_interconnection'
                                      )),
    registry_name_en                  TEXT NOT NULL,
    registry_name_local               TEXT,
    registry_name_zh_cn               TEXT NOT NULL,
    registry_name_zh_hk               TEXT NOT NULL,
    governing_authority_en            TEXT NOT NULL,
    governing_authority_zh_cn         TEXT,
    governing_authority_zh_hk         TEXT,
    search_url                        TEXT,
    api_docs_url                      TEXT,
    access_mode                       TEXT NOT NULL CHECK (access_mode IN (
                                        'open_api','web_search','web_search_with_login','paid_extract_only','non_public'
                                      )),
    free_basic_search                 INTEGER NOT NULL CHECK (free_basic_search IN (0, 1)),
    requires_registration_or_local_id INTEGER NOT NULL CHECK (requires_registration_or_local_id IN (0, 1)),
    languages_supported_json          TEXT NOT NULL,
    pub_legal_name                    TEXT NOT NULL CHECK (pub_legal_name IN ('free_public','paid_public','restricted_legitimate_interest','non_public','not_applicable')),
    pub_entity_status                 TEXT NOT NULL CHECK (pub_entity_status IN ('free_public','paid_public','restricted_legitimate_interest','non_public','not_applicable')),
    pub_incorporation_date            TEXT NOT NULL CHECK (pub_incorporation_date IN ('free_public','paid_public','restricted_legitimate_interest','non_public','not_applicable')),
    pub_registered_address            TEXT NOT NULL CHECK (pub_registered_address IN ('free_public','paid_public','restricted_legitimate_interest','non_public','not_applicable')),
    pub_directors                     TEXT NOT NULL CHECK (pub_directors IN ('free_public','paid_public','restricted_legitimate_interest','non_public','not_applicable')),
    pub_shareholders                  TEXT NOT NULL CHECK (pub_shareholders IN ('free_public','paid_public','restricted_legitimate_interest','non_public','not_applicable')),
    pub_ubo                           TEXT NOT NULL CHECK (pub_ubo IN ('free_public','paid_public','restricted_legitimate_interest','non_public','not_applicable')),
    pub_financial_statements          TEXT NOT NULL CHECK (pub_financial_statements IN ('free_public','paid_public','restricted_legitimate_interest','non_public','not_applicable')),
    legal_basis                       TEXT NOT NULL,
    verification_tier                 TEXT NOT NULL CHECK (verification_tier IN ('primary_statute_official','tax_or_registry_official','oecd_aeoi_official','secondary_reference')),
    legal_source_url                  TEXT NOT NULL,
    last_verified                     TEXT NOT NULL,
    archive_url                       TEXT,
    notes                             TEXT
);

CREATE TABLE corporate_identifiers (
    identifier_id             TEXT PRIMARY KEY,
    jurisdiction_code         TEXT NOT NULL REFERENCES jurisdictions(code),
    identifier_category       TEXT NOT NULL CHECK (identifier_category IN (
                                'company_registration_number','tax_id_tin','vat_gst','unified_id'
                              )),
    status                    TEXT NOT NULL CHECK (status IN ('active','legacy_discontinued','phased_transition','not_issued')),
    official_name_en          TEXT NOT NULL,
    official_name_local       TEXT,
    official_name_zh_cn       TEXT NOT NULL,
    official_name_zh_hk       TEXT NOT NULL,
    abbreviation              TEXT,
    issuing_authority_en      TEXT NOT NULL,
    issuing_authority_zh_cn   TEXT,
    issuing_authority_zh_hk   TEXT,
    format_description        TEXT NOT NULL,
    regex_pattern             TEXT,
    input_normalization       TEXT NOT NULL,
    length_min                INTEGER,
    length_max                INTEGER,
    checksum_algorithm        TEXT NOT NULL,
    checksum_spec_notes       TEXT,
    synthetic_examples_json   TEXT NOT NULL,
    invalid_examples_json     TEXT NOT NULL,
    w8bene_line9b_status      TEXT NOT NULL CHECK (w8bene_line9b_status IN (
                                'primary_ftin_line9b','acceptable_alternative_line9b','do_not_use_not_ftin',
                                'not_legally_required_line9c','conditional_line9b_or_9c',
                                'not_applicable_us_w9','not_applicable_indirect_tax'
                              )),
    w8bene_guidance           TEXT,
    transition_effective_date TEXT,
    transition_notes          TEXT,
    verification_registry_id  TEXT REFERENCES official_registries(registry_id),
    legal_basis               TEXT NOT NULL,
    verification_tier         TEXT NOT NULL CHECK (verification_tier IN ('primary_statute_official','tax_or_registry_official','oecd_aeoi_official','secondary_reference')),
    source_url                TEXT NOT NULL,
    last_verified             TEXT NOT NULL,
    archive_url               TEXT,
    notes                     TEXT
);

CREATE INDEX idx_jur_parent ON jurisdictions(parent_code);
CREATE INDEX idx_reg_jur ON official_registries(jurisdiction_code);
CREATE INDEX idx_id_jur ON corporate_identifiers(jurisdiction_code);
CREATE INDEX idx_id_cat ON corporate_identifiers(identifier_category);
CREATE INDEX idx_id_alg ON corporate_identifiers(checksum_algorithm);

CREATE VIEW v_corporate_identifiers_full AS
SELECT
    i.identifier_id,
    i.jurisdiction_code,
    j.name_en AS jurisdiction_name_en,
    j.name_zh_cn AS jurisdiction_name_zh_cn,
    j.name_zh_hk AS jurisdiction_name_zh_hk,
    j.parent_code,
    j.region,
    j.w8bene_default_treatment,
    i.identifier_category,
    i.status,
    i.official_name_en,
    i.official_name_local,
    i.official_name_zh_cn,
    i.official_name_zh_hk,
    i.abbreviation,
    i.issuing_authority_en,
    i.issuing_authority_zh_cn,
    i.issuing_authority_zh_hk,
    i.format_description,
    i.regex_pattern,
    i.input_normalization,
    i.length_min,
    i.length_max,
    i.checksum_algorithm,
    i.checksum_spec_notes,
    i.synthetic_examples_json,
    i.invalid_examples_json,
    i.w8bene_line9b_status,
    i.w8bene_guidance,
    i.transition_effective_date,
    i.transition_notes,
    i.verification_registry_id,
    r.registry_name_en AS verification_registry_name_en,
    r.search_url AS verification_search_url,
    r.access_mode AS verification_access_mode,
    i.legal_basis,
    i.verification_tier,
    i.source_url,
    i.last_verified,
    i.archive_url,
    i.notes
FROM corporate_identifiers i
JOIN jurisdictions j ON i.jurisdiction_code = j.code
LEFT JOIN official_registries r ON i.verification_registry_id = r.registry_id
ORDER BY i.jurisdiction_code, i.identifier_category, i.identifier_id;

CREATE VIEW v_official_registries_full AS
SELECT
    r.registry_id,
    r.jurisdiction_code,
    j.name_en AS jurisdiction_name_en,
    j.name_zh_cn AS jurisdiction_name_zh_cn,
    j.name_zh_hk AS jurisdiction_name_zh_hk,
    j.region,
    r.registry_scope,
    r.registry_name_en,
    r.registry_name_local,
    r.registry_name_zh_cn,
    r.registry_name_zh_hk,
    r.governing_authority_en,
    r.governing_authority_zh_cn,
    r.governing_authority_zh_hk,
    r.search_url,
    r.api_docs_url,
    r.access_mode,
    r.free_basic_search,
    r.requires_registration_or_local_id,
    r.languages_supported_json,
    r.pub_legal_name,
    r.pub_entity_status,
    r.pub_incorporation_date,
    r.pub_registered_address,
    r.pub_directors,
    r.pub_shareholders,
    r.pub_ubo,
    r.pub_financial_statements,
    (
      (CASE WHEN r.pub_legal_name = 'free_public' THEN 1 ELSE 0 END) +
      (CASE WHEN r.pub_entity_status = 'free_public' THEN 1 ELSE 0 END) +
      (CASE WHEN r.pub_incorporation_date = 'free_public' THEN 1 ELSE 0 END) +
      (CASE WHEN r.pub_registered_address = 'free_public' THEN 1 ELSE 0 END) +
      (CASE WHEN r.pub_directors = 'free_public' THEN 1 ELSE 0 END) +
      (CASE WHEN r.pub_shareholders = 'free_public' THEN 1 ELSE 0 END) +
      (CASE WHEN r.pub_ubo = 'free_public' THEN 1 ELSE 0 END) +
      (CASE WHEN r.pub_financial_statements = 'free_public' THEN 1 ELSE 0 END)
    ) AS free_public_field_count,
    r.legal_basis,
    r.verification_tier,
    r.legal_source_url,
    r.last_verified,
    r.archive_url,
    r.notes
FROM official_registries r
JOIN jurisdictions j ON r.jurisdiction_code = j.code
ORDER BY r.jurisdiction_code, r.registry_scope, r.registry_id;

CREATE VIEW v_kyb_jurisdiction_profiles AS
WITH id_agg AS (
    SELECT
        jurisdiction_code,
        COUNT(*) AS identifier_count,
        GROUP_CONCAT(CASE WHEN w8bene_line9b_status IN ('primary_ftin_line9b','conditional_line9b_or_9c','not_legally_required_line9c','not_applicable_us_w9') THEN identifier_id END, ';') AS primary_tin_ids,
        GROUP_CONCAT(CASE WHEN identifier_category = 'company_registration_number' AND status = 'active' THEN identifier_id END, ';') AS active_crn_ids,
        GROUP_CONCAT(CASE WHEN identifier_category = 'vat_gst' AND status = 'active' THEN identifier_id END, ';') AS active_vat_ids,
        MAX(CASE WHEN checksum_algorithm NOT IN ('none','not_applicable') THEN 1 ELSE 0 END) AS has_checksum_algorithm
    FROM corporate_identifiers
    GROUP BY jurisdiction_code
),
primary_reg AS (
    SELECT
        r.jurisdiction_code,
        r.registry_id AS primary_registry_id,
        r.search_url AS primary_search_url,
        r.access_mode AS primary_access_mode,
        r.free_basic_search AS primary_free_basic_search,
        r.pub_directors,
        r.pub_shareholders,
        r.pub_ubo,
        r.pub_financial_statements,
        (
          (CASE WHEN r.pub_legal_name = 'free_public' THEN 1 ELSE 0 END) +
          (CASE WHEN r.pub_entity_status = 'free_public' THEN 1 ELSE 0 END) +
          (CASE WHEN r.pub_incorporation_date = 'free_public' THEN 1 ELSE 0 END) +
          (CASE WHEN r.pub_registered_address = 'free_public' THEN 1 ELSE 0 END) +
          (CASE WHEN r.pub_directors = 'free_public' THEN 1 ELSE 0 END) +
          (CASE WHEN r.pub_shareholders = 'free_public' THEN 1 ELSE 0 END) +
          (CASE WHEN r.pub_ubo = 'free_public' THEN 1 ELSE 0 END) +
          (CASE WHEN r.pub_financial_statements = 'free_public' THEN 1 ELSE 0 END)
        ) AS free_public_field_count,
        ROW_NUMBER() OVER (
            PARTITION BY r.jurisdiction_code
            ORDER BY CASE r.registry_scope
                WHEN 'unified_business_registry' THEN 1
                WHEN 'corporate_registry' THEN 2
                WHEN 'supranational_interconnection' THEN 3
                WHEN 'vat_gst_verification' THEN 4
                WHEN 'tax_tin_verification' THEN 5
                ELSE 6
            END, r.registry_id
        ) AS rn
    FROM official_registries r
)
SELECT
    j.code AS jurisdiction_code,
    j.name_en,
    j.name_zh_cn,
    j.name_zh_hk,
    j.region,
    j.blocs_json,
    j.tax_transparency_regime,
    j.is_offshore_ftin_exempt,
    j.w8bene_default_treatment,
    COALESCE(ia.identifier_count, 0) AS identifier_count,
    ia.primary_tin_ids,
    ia.active_crn_ids,
    ia.active_vat_ids,
    COALESCE(ia.has_checksum_algorithm, 0) AS has_checksum_algorithm,
    pr.primary_registry_id,
    pr.primary_search_url,
    pr.primary_access_mode,
    COALESCE(pr.primary_free_basic_search, 0) AS primary_free_basic_search,
    pr.pub_directors,
    pr.pub_shareholders,
    pr.pub_ubo,
    pr.pub_financial_statements,
    COALESCE(pr.free_public_field_count, 0) AS free_public_field_count
FROM jurisdictions j
JOIN id_agg ia ON ia.jurisdiction_code = j.code
LEFT JOIN primary_reg pr ON pr.jurisdiction_code = j.code AND pr.rn = 1
ORDER BY j.code;

CREATE VIEW v_jurisdiction_coverage AS
WITH id_cnt AS (
    SELECT
        jurisdiction_code,
        COUNT(*) AS identifier_count,
        SUM(CASE WHEN checksum_algorithm NOT IN ('none','not_applicable') THEN 1 ELSE 0 END) AS checksum_rule_count,
        MAX(CASE verification_tier
            WHEN 'primary_statute_official' THEN 4
            WHEN 'tax_or_registry_official' THEN 3
            WHEN 'oecd_aeoi_official' THEN 2
            WHEN 'secondary_reference' THEN 1
            ELSE 0
        END) AS max_tier_rank
    FROM corporate_identifiers
    GROUP BY jurisdiction_code
),
reg_cnt AS (
    SELECT
        jurisdiction_code,
        COUNT(*) AS registry_count,
        MAX(CASE WHEN free_basic_search = 1 THEN 1 ELSE 0 END) AS has_free_basic_search,
        MAX(CASE WHEN access_mode = 'open_api' THEN 1 ELSE 0 END) AS has_open_api
    FROM official_registries
    GROUP BY jurisdiction_code
)
SELECT
    j.code AS jurisdiction_code,
    j.alpha3,
    j.name_en,
    j.name_zh_cn,
    j.name_zh_hk,
    j.parent_code,
    j.is_subdivision,
    j.region,
    j.blocs_json,
    j.w8bene_default_treatment,
    COALESCE(i.identifier_count, 0) AS identifier_count,
    COALESCE(i.checksum_rule_count, 0) AS checksum_rule_count,
    COALESCE(r.registry_count, 0) AS registry_count,
    COALESCE(r.has_free_basic_search, 0) AS has_free_basic_search,
    COALESCE(r.has_open_api, 0) AS has_open_api,
    CASE COALESCE(i.max_tier_rank, 0)
        WHEN 4 THEN 'primary_statute_official'
        WHEN 3 THEN 'tax_or_registry_official'
        WHEN 2 THEN 'oecd_aeoi_official'
        WHEN 1 THEN 'secondary_reference'
        ELSE NULL
    END AS highest_verification_tier,
    CASE
        WHEN COALESCE(i.identifier_count, 0) > 0 AND COALESCE(r.registry_count, 0) > 0 THEN 'covered'
        WHEN COALESCE(i.identifier_count, 0) > 0 OR COALESCE(r.registry_count, 0) > 0 THEN 'partial'
        ELSE 'pending_research'
    END AS coverage_status
FROM jurisdictions j
LEFT JOIN id_cnt i ON i.jurisdiction_code = j.code
LEFT JOIN reg_cnt r ON r.jurisdiction_code = j.code
ORDER BY j.code;
"""

CSV_INT_COLS = {"is_subdivision", "is_offshore_ftin_exempt", "length_min", "length_max", "free_basic_search", "requires_registration_or_local_id", "free_public_field_count", "identifier_count", "has_checksum_algorithm", "primary_free_basic_search"}
CSV_DATE_COLS = {"transition_effective_date", "last_verified"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def export_csv(path: Path, cursor: sqlite3.Cursor) -> tuple[int, list[str]]:
    columns = [d[0] for d in cursor.description]
    rows = cursor.fetchall()
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(columns)
        for row in rows:
            writer.writerow([row[c] for c in columns])
    return len(rows), columns


def table_schema(columns: list[str]) -> dict[str, Any]:
    fields = []
    for c in columns:
        if c in CSV_INT_COLS:
            t = "integer"
        elif c in CSV_DATE_COLS:
            t = "date"
        else:
            t = "string"
        fields.append({"name": c, "type": t})
    return {"fields": fields}


def main() -> int:
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    sqlite_path = DIST_DIR / "corporate_identifiers.sqlite"
    csv_jur = DIST_DIR / "jurisdictions.csv"
    csv_id = DIST_DIR / "corporate_identifiers.csv"
    csv_reg = DIST_DIR / "official_registries.csv"
    csv_kyb = DIST_DIR / "kyb_jurisdiction_profiles.csv"
    cov_path = DIST_DIR / "coverage_matrix.json"
    json_path = DIST_DIR / "corporate_identifiers_full.json"

    jurisdictions = load_json(DATA_DIR / "jurisdictions.json")
    id_files = sorted(ID_DIR.glob("*.json")) if ID_DIR.is_dir() else []
    reg_files = sorted(REG_DIR.glob("*.json")) if REG_DIR.is_dir() else []

    identifiers: list[dict[str, Any]] = []
    for f in id_files:
        identifiers.extend(load_json(f))
    registries: list[dict[str, Any]] = []
    for f in reg_files:
        registries.extend(load_json(f))

    if sqlite_path.exists():
        sqlite_path.unlink()

    conn = sqlite3.connect(str(sqlite_path))
    try:
        conn.row_factory = sqlite3.Row
        conn.executescript(DDL)
        conn.execute("PRAGMA foreign_keys = ON;")

        roots = [j for j in jurisdictions if j["parent_code"] is None]
        children = [j for j in jurisdictions if j["parent_code"] is not None]
        conn.executemany(
            """INSERT INTO jurisdictions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            [
                (
                    j["code"], j["alpha3"], j["numeric_code"], j["name_en"], j["name_zh_cn"], j["name_zh_hk"],
                    j["parent_code"], j["jurisdiction_type"], int(bool(j["is_subdivision"])), j["region"],
                    json.dumps(j["blocs"], ensure_ascii=False), j["tax_transparency_regime"],
                    int(bool(j["is_offshore_ftin_exempt"])), j["w8bene_default_treatment"],
                    j["crs_oecd_tin_portal_url"], j["notes"],
                )
                for j in (roots + children)
            ],
        )

        conn.executemany(
            """INSERT INTO official_registries VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            [
                (
                    r["registry_id"], r["jurisdiction_code"], r["registry_scope"],
                    r["registry_name_en"], r["registry_name_local"], r["registry_name_zh_cn"], r["registry_name_zh_hk"],
                    r["governing_authority_en"], r["governing_authority_zh_cn"], r["governing_authority_zh_hk"],
                    r["search_url"], r["api_docs_url"], r["access_mode"],
                    int(bool(r["free_basic_search"])), int(bool(r["requires_registration_or_local_id"])),
                    json.dumps(r["languages_supported"], ensure_ascii=False),
                    r["pub_legal_name"], r["pub_entity_status"], r["pub_incorporation_date"], r["pub_registered_address"],
                    r["pub_directors"], r["pub_shareholders"], r["pub_ubo"], r["pub_financial_statements"],
                    r["legal_basis"], r["verification_tier"], r["legal_source_url"], r["last_verified"], r["archive_url"], r["notes"],
                )
                for r in registries
            ],
        )

        conn.executemany(
            """INSERT INTO corporate_identifiers VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            [
                (
                    i["identifier_id"], i["jurisdiction_code"], i["identifier_category"], i["status"],
                    i["official_name_en"], i["official_name_local"], i["official_name_zh_cn"], i["official_name_zh_hk"],
                    i["abbreviation"], i["issuing_authority_en"], i["issuing_authority_zh_cn"], i["issuing_authority_zh_hk"],
                    i["format_description"], i["regex_pattern"], i["input_normalization"],
                    i["length_min"], i["length_max"], i["checksum_algorithm"], i["checksum_spec_notes"],
                    json.dumps(i["synthetic_examples"], ensure_ascii=False),
                    json.dumps(i["invalid_examples"], ensure_ascii=False),
                    i["w8bene_line9b_status"], i["w8bene_guidance"],
                    i["transition_effective_date"], i["transition_notes"],
                    i["verification_registry_id"], i["legal_basis"], i["verification_tier"],
                    i["source_url"], i["last_verified"], i["archive_url"], i["notes"],
                )
                for i in identifiers
            ],
        )

        fk_err = conn.execute("PRAGMA foreign_key_check;").fetchall()
        if fk_err:
            raise RuntimeError(f"SQLite foreign_key_check failed: {fk_err}")
        conn.commit()

        n_jur, cols_jur = export_csv(csv_jur, conn.execute("SELECT * FROM jurisdictions ORDER BY code;"))
        n_id, cols_id = export_csv(csv_id, conn.execute("SELECT * FROM v_corporate_identifiers_full;"))
        n_reg, cols_reg = export_csv(csv_reg, conn.execute("SELECT * FROM v_official_registries_full;"))
        n_kyb, cols_kyb = export_csv(csv_kyb, conn.execute("SELECT * FROM v_kyb_jurisdiction_profiles;"))

        cov_rows = [dict(r) for r in conn.execute("SELECT * FROM v_jurisdiction_coverage;").fetchall()]
        for c in cov_rows:
            c["is_subdivision"] = bool(c["is_subdivision"])
            c["has_free_basic_search"] = bool(c["has_free_basic_search"])
            c["has_open_api"] = bool(c["has_open_api"])
            c["blocs"] = json.loads(c.pop("blocs_json"))
    finally:
        conn.close()

    status_cnt = Counter(c["coverage_status"] for c in cov_rows)
    cat_cnt = Counter(i["identifier_category"] for i in identifiers)
    tier_cnt = Counter(i["verification_tier"] for i in identifiers)
    access_cnt = Counter(r["access_mode"] for r in registries)
    distinct_algs = sorted({i["checksum_algorithm"] for i in identifiers if i["checksum_algorithm"] not in ("none", "not_applicable")})

    cov_payload = {
        "schema_version": SCHEMA_VERSION,
        "summary": {
            "total_jurisdictions": len(cov_rows),
            "iso_3166_1_total": sum(1 for c in cov_rows if not c["is_subdivision"]),
            "subdivisions_and_unions": sum(1 for c in cov_rows if c["is_subdivision"]),
            "covered": status_cnt["covered"],
            "partial": status_cnt["partial"],
            "pending_research": status_cnt["pending_research"],
            "identifier_rules_total": len(identifiers),
            "identifier_rules_with_checksum": sum(1 for i in identifiers if i["checksum_algorithm"] not in ("none", "not_applicable")),
            "distinct_checksum_algorithms": len(distinct_algs),
            "official_registries_total": len(registries),
            "free_basic_search_registries": sum(1 for r in registries if r["free_basic_search"]),
            "open_api_registries": sum(1 for r in registries if r["access_mode"] == "open_api"),
        },
        "breakdowns": {
            "by_identifier_category": dict(sorted(cat_cnt.items())),
            "by_verification_tier": dict(sorted(tier_cnt.items())),
            "by_registry_access_mode": dict(sorted(access_cnt.items())),
            "checksum_algorithms": distinct_algs,
        },
        "jurisdictions": cov_rows,
    }
    cov_path.write_text(json.dumps(cov_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    bundle = {
        "schema_version": SCHEMA_VERSION,
        "counts": {
            "jurisdictions": len(jurisdictions),
            "corporate_identifiers": len(identifiers),
            "official_registries": len(registries),
            "kyb_jurisdiction_profiles": n_kyb,
            "identifier_files": len(id_files),
            "registry_files": len(reg_files),
        },
        "coverage_summary": cov_payload["summary"],
        "breakdowns": cov_payload["breakdowns"],
        "jurisdictions": jurisdictions,
        "official_registries": registries,
        "corporate_identifiers": identifiers,
    }
    json_path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    dist_artifacts = sorted([sqlite_path, csv_jur, csv_id, csv_reg, csv_kyb, cov_path, json_path], key=lambda p: p.name)
    sha_map = {p.name: sha256_file(p) for p in dist_artifacts}
    sha_path = DIST_DIR / "SHA256SUMS.txt"
    sha_path.write_text("".join(f"{sha_map[p.name]}  {p.name}\n" for p in dist_artifacts), encoding="utf-8", newline="\n")

    resources: list[dict[str, Any]] = [
        {
            "name": "jurisdictions",
            "title": "Jurisdictions (ISO 3166-1 & Key Sub-Jurisdictions)",
            "description": "All 249 ISO 3166-1 countries/territories plus 7 sub-jurisdictions and supranational layers (256 total).",
            "path": "data/jurisdictions.json",
            "format": "json",
            "mediatype": "application/json",
            "jsonSchema": "schema/jurisdictions.schema.json",
            "rowCount": len(jurisdictions),
            "bytes": (DATA_DIR / "jurisdictions.json").stat().st_size,
            "hash": f"sha256:{sha256_file(DATA_DIR / 'jurisdictions.json')}",
        },
        {
            "name": "jurisdictions_csv",
            "title": "Jurisdictions (CSV)",
            "description": "Master ISO 3166-1 + sub-jurisdictions table (UTF-8 without BOM, LF).",
            "path": "dist/jurisdictions.csv",
            "format": "csv",
            "mediatype": "text/csv",
            "encoding": "utf-8",
            "schema": table_schema(cols_jur),
            "rowCount": n_jur,
            "bytes": csv_jur.stat().st_size,
            "hash": f"sha256:{sha_map[csv_jur.name]}",
        },
        {
            "name": "corporate_identifiers_csv",
            "title": "Corporate Identifiers & TIN Rules (CSV)",
            "description": "Compiled company registration numbers, TINs/W-8BEN-E FTINs, VAT/GST IDs, and unified identifiers.",
            "path": "dist/corporate_identifiers.csv",
            "format": "csv",
            "mediatype": "text/csv",
            "encoding": "utf-8",
            "schema": table_schema(cols_id),
            "rowCount": n_id,
            "bytes": csv_id.stat().st_size,
            "hash": f"sha256:{sha_map[csv_id.name]}",
        },
        {
            "name": "official_registries_csv",
            "title": "Official Registries & Transparency Matrix (CSV)",
            "description": "Government registry search deep links, API docs, access modes, and 8-field 5-value public transparency matrix.",
            "path": "dist/official_registries.csv",
            "format": "csv",
            "mediatype": "text/csv",
            "encoding": "utf-8",
            "schema": table_schema(cols_reg),
            "rowCount": n_reg,
            "bytes": csv_reg.stat().st_size,
            "hash": f"sha256:{sha_map[csv_reg.name]}",
        },
        {
            "name": "kyb_jurisdiction_profiles_csv",
            "title": "KYB Jurisdiction Quick-Reference Profiles (CSV)",
            "description": "One-row-per-covered-jurisdiction summary joining TIN, CRN, VAT, and primary registry transparency.",
            "path": "dist/kyb_jurisdiction_profiles.csv",
            "format": "csv",
            "mediatype": "text/csv",
            "encoding": "utf-8",
            "schema": table_schema(cols_kyb),
            "rowCount": n_kyb,
            "bytes": csv_kyb.stat().st_size,
            "hash": f"sha256:{sha_map[csv_kyb.name]}",
        },
        {
            "name": "corporate_identifiers_sqlite",
            "title": "Normalized Relational SQLite Database",
            "description": "SQLite database with 3 normalized tables (FKs + CHECKs + indexes) and 4 analytical views.",
            "path": "dist/corporate_identifiers.sqlite",
            "format": "sqlite",
            "mediatype": "application/vnd.sqlite3",
            "bytes": sqlite_path.stat().st_size,
            "hash": f"sha256:{sha_map[sqlite_path.name]}",
        },
        {
            "name": "coverage_matrix",
            "title": "Jurisdiction Coverage Matrix (JSON)",
            "description": "Coverage status and provenance breakdown across all 256 jurisdictions.",
            "path": "dist/coverage_matrix.json",
            "format": "json",
            "mediatype": "application/json",
            "rowCount": len(cov_rows),
            "bytes": cov_path.stat().st_size,
            "hash": f"sha256:{sha_map[cov_path.name]}",
        },
        {
            "name": "corporate_identifiers_full_json",
            "title": "Complete Merged JSON Bundle",
            "description": "All 3 source tables plus coverage summaries (used by Node.js validator).",
            "path": "dist/corporate_identifiers_full.json",
            "format": "json",
            "mediatype": "application/json",
            "bytes": json_path.stat().st_size,
            "hash": f"sha256:{sha_map[json_path.name]}",
        },
        {
            "name": "sha256sums",
            "title": "SHA-256 Checksum Manifest",
            "description": "SHA-256 checksums for all 7 compiled artifacts under dist/.",
            "path": "dist/SHA256SUMS.txt",
            "format": "text",
            "mediatype": "text/plain",
            "bytes": sha_path.stat().st_size,
            "hash": f"sha256:{sha256_file(sha_path)}",
        },
    ]

    for f in id_files:
        label = f.stem.upper().replace("_", "-")
        resources.append({
            "name": f"identifiers_{f.stem}",
            "title": f"Corporate Identifiers — {label}",
            "description": f"Corporate identifier and TIN specifications for {label}.",
            "path": f"data/identifiers/{f.name}",
            "format": "json",
            "mediatype": "application/json",
            "jsonSchema": "schema/corporate_identifiers.schema.json",
            "rowCount": len(load_json(f)),
            "bytes": f.stat().st_size,
            "hash": f"sha256:{sha256_file(f)}",
        })

    for f in reg_files:
        label = f.stem.upper().replace("_", "-")
        resources.append({
            "name": f"registries_{f.stem}",
            "title": f"Official Registries — {label}",
            "description": f"Official corporate and tax registry metadata for {label}.",
            "path": f"data/registries/{f.name}",
            "format": "json",
            "mediatype": "application/json",
            "jsonSchema": "schema/official_registries.schema.json",
            "rowCount": len(load_json(f)),
            "bytes": f.stat().st_size,
            "hash": f"sha256:{sha256_file(f)}",
        })

    datapackage = {
        "profile": "data-package",
        "name": "global-corporate-identifiers",
        "title": "Global Corporate Identifiers, TINs & Official Free Registry Directory",
        "version": SCHEMA_VERSION,
        "homepage": "https://github.com/86hc-compliance/global-corporate-identifiers",
        "description": "Relationally normalized open dataset of corporate registration numbers, tax IDs (TIN / W-8BEN-E FTIN), VAT/GST IDs, unified business identifiers, statutory checksums, and official public registry transparency across ISO 3166.",
        "repository": {
            "type": "git",
            "url": "https://github.com/86hc-compliance/global-corporate-identifiers",
        },
        "contributors": [
            {
                "title": "HC BUSINESS LIMITED (86HC Research)",
                "role": "publisher",
                "path": "https://www.wikidata.org/wiki/Q141959265",
            }
        ],
        "licenses": [
            {"name": "CC-BY-4.0", "title": "Creative Commons Attribution 4.0 International (data, schemas, docs)", "path": "https://creativecommons.org/licenses/by/4.0/"},
            {"name": "MIT", "title": "MIT License (scripts, examples, tests, CI)", "path": "https://opensource.org/licenses/MIT"},
        ],
        "keywords": ["kyb", "corporate-registry", "tin", "ftin", "w-8ben-e", "vat", "iso-3166", "beneficial-ownership", "open-data"],
        "resources": resources,
    }
    (ROOT / "datapackage.json").write_text(json.dumps(datapackage, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    print(f"Build PASSED (v{SCHEMA_VERSION}):")
    print(f"  - SQLite:      {sqlite_path} ({sqlite_path.stat().st_size:,} bytes)")
    print(f"  - CSVs:        jur={n_jur}, ids={n_id}, regs={n_reg}, kyb={n_kyb}")
    print(f"  - Coverage:    {cov_payload['summary']}")
    print(f"  - Checksums:   {len(distinct_algs)} distinct algorithms")
    print(f"  - DataPackage: {len(resources)} resources")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
