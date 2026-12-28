# Global Corporate Identifiers, TINs & Official Free Registry Directory

[English](README.md) · [繁體中文（香港）](README.zh-HK.md) · [简体中文](README.zh-CN.md) · [Methodology & COI](METHODOLOGY.md)

[![Version](https://img.shields.io/badge/version-1.0.0-1d6ff2.svg)](CHANGELOG.md)
[![Coverage](https://img.shields.io/badge/coverage-100%2F256%20jurisdictions%20%C2%B7%20100%25%20G20%2FEU27%2FOECD-059669.svg)](dist/coverage_matrix.json)
[![Checksums](https://img.shields.io/badge/checksums-37%20verified%20algorithms-1d6ff2.svg)](examples/validate_identifier.py)
[![License: CC-BY-4.0 / MIT](https://img.shields.io/badge/license-CC--BY--4.0%20%7C%20MIT-334155.svg)](LICENSE)
[![Zero PII](https://img.shields.io/badge/PDPO%20Cap.%20486-zero%20PII-059669.svg)](METHODOLOGY.md)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25715716.svg)](https://doi.org/10.5281/zenodo.25715716)

An open, relationally normalized reference dataset of **company registration numbers**, **corporate tax identification numbers (TIN / IRS Form W-8BEN-E FTIN)**, **VAT/GST IDs**, **unified identifiers**, **37 verified statutory checksum algorithms**, and **117 official government registry portals** with an **8-field 5-value public transparency matrix** across **100 major global commercial, financial, and offshore jurisdictions** (**100% G20**, **100% EU27**, **100% OECD 38**, **100% Greater China**, **100% ASEAN 10**, **100% GCC 6**, plus 20 offshore/financial centres and 4 US incorporation states). The remaining **156** ISO 3166-1 jurisdictions are transparently tracked as `pending_research` in [dist/coverage_matrix.json](dist/coverage_matrix.json).

![Global Corporate Identifiers v1.0.0 Coverage and Transparency Overview](assets/global-overview.svg)

---

## Start in 10 Seconds

```bash
# Zero-dependency Python 3 validator (supports branch suffix stripping & HK CR-vs-BRN isolation)
python examples/validate_identifier.py --jurisdiction HK --id 12345678-000
python examples/validate_identifier.py --jurisdiction HK --id 2442486          # Rejected: legacy 7-digit CR No.
python examples/validate_identifier.py --jurisdiction KY --category tax_id_tin # Line 9c exempt guidance
python examples/validate_identifier.py --jurisdiction BR --id 12ABC3D4000110   # Alphanumeric CNPJ (2026)

# Zero-dependency Node.js ESM validator (100% algorithm parity)
node examples/validate_identifier.mjs --jurisdiction DE --id DE123456788
```

### Zero-Clone Remote Queries (DuckDB & pandas)

```sql
SELECT jurisdiction_code, primary_tin_ids, active_crn_ids, primary_search_url, pub_directors, pub_ubo, free_public_field_count
FROM read_csv_auto('https://raw.githubusercontent.com/86hc-compliance/global-corporate-identifiers/main/dist/kyb_jurisdiction_profiles.csv')
WHERE jurisdiction_code IN ('HK', 'SG', 'GB', 'DE', 'US-DE', 'AE-DIFC', 'VG', 'KY')
ORDER BY jurisdiction_code;
```

---

## Six Real-World KYB & W-8BEN-E Edge Cases Handled

1. **Hong Kong UBI Cutover (`2023-12-27`)**: The 8-digit **Business Registration Number (BRN / UBI)** replaced the legacy 7-digit Companies Registry Number (stopped at `3352767` on `2023-12-26`). Both validators strip `-000` branch suffixes and **explicitly reject** 7-digit and `F`+7 Non-Hong Kong CR numbers as Foreign TINs.
2. **Germany's `W-IdNr` & `USt-IdNr` Split (`2024-11-01`)**: Separates court docket `HRA/HRB`, `Steuernummer`, phased `W-IdNr` (`DE`+9+`-00001`), and `USt-IdNr` (`ISO/IEC 7064 Mod 11,10`).
3. **Bermuda's Conditional `2025-01-01` Corporate Income Tax**: Marks `BM` as `line_9b_or_9c_conditional` (Corporate Income Tax Act 2023 covers MNEs with EUR 750M+ revenue; non-MNE entities generally tick Line 9c).
4. **Brazil's July 2026 Alphanumeric `CNPJ`**: `br_cnpj_mod11` supports both legacy 14-digit numeric CNPJs and Receita Federal IN RFB 2.229/2024 alphanumeric CNPJs (`ASCII - 48` mod-11).
5. **EU Post-`C-37/20` UBO Transparency**: Uses a 5-value visibility matrix (`free_public`, `paid_public`, `restricted_legitimate_interest`, `non_public`, `not_applicable`) rather than misleading booleans.
6. **US Federal vs. State & UAE Free Zones**: Models `US` (federal EIN → Form W-9) separately from `US-DE`/`US-WY`/`US-CA`/`US-NY`, and separates `AE` federal `FTA TRN` from `AE-DIFC` and `AE-ADGM` common-law public registers.

---

## Compiled Artifacts (`dist/`)

| File | Description |
| :--- | :--- |
| [dist/corporate_identifiers.sqlite](dist/corporate_identifiers.sqlite) | 3 normalized tables (FKs + CHECKs + indexes) + 4 analytical views |
| [dist/jurisdictions.csv](dist/jurisdictions.csv) | 256 rows (249 ISO 3166-1 + 7 sub-jurisdictions/`EU`), UTF-8 no BOM, LF |
| [dist/corporate_identifiers.csv](dist/corporate_identifiers.csv) | 172 identifier rules across 100 covered jurisdictions |
| [dist/official_registries.csv](dist/official_registries.csv) | 117 official registry portals with 8-field 5-value transparency matrix |
| [dist/kyb_jurisdiction_profiles.csv](dist/kyb_jurisdiction_profiles.csv) | 100-row KYB quick-reference wide table |
| [dist/coverage_matrix.json](dist/coverage_matrix.json) | Full 256-jurisdiction coverage and provenance breakdown |
| [dist/corporate_identifiers_full.json](dist/corporate_identifiers_full.json) | Merged JSON bundle (used by Node.js validator) |
| [dist/SHA256SUMS.txt](dist/SHA256SUMS.txt) | Deterministic SHA-256 manifest |
| [datapackage.json](datapackage.json) | Frictionless Data Package (`profile: "data-package"`) |

```mermaid
erDiagram
    jurisdictions ||--o{ jurisdictions : "parent_code -> code"
    jurisdictions ||--o{ official_registries : "jurisdiction_code -> code"
    jurisdictions ||--o{ corporate_identifiers : "jurisdiction_code -> code"
    official_registries ||--o{ corporate_identifiers : "verification_registry_id -> registry_id"
```

---

## Citation, Zero-PII & Licensing

Published independently by **86HC Research** (**HC BUSINESS LIMITED**, Hong Kong SAR, China · Wikidata [`Q141959265`](https://www.wikidata.org/wiki/Q141959265)). **Zero natural-person PII** (PDPO, Cap. 486 compliant; all examples are purely synthetic/specimen values). **Zenodo Concept DOI**: [`10.5281/zenodo.25715716`](https://doi.org/10.5281/zenodo.25715716) (`v1.0.0`: [`10.5281/zenodo.25715717`](https://zenodo.org/records/25715717)).

- Citation metadata: [CITATION.cff](CITATION.cff) · Zenodo: [.zenodo.json](.zenodo.json) · Data dictionary: [DATA_DICTIONARY.en.md](platforms/data-gov-hk/DATA_DICTIONARY.en.md)
- Archival & link hygiene: [scripts/audit_urls.py](scripts/audit_urls.py) (DoH RCODE & TLS diagnostics) · [scripts/archive_urls.py](scripts/archive_urls.py) (verified Wayback HTTP 200 backfill via [.github/workflows/archive-snapshots.yml](.github/workflows/archive-snapshots.yml))
- Governance: [METHODOLOGY.md](METHODOLOGY.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) · [SECURITY.md](SECURITY.md)
- **Dual Licence**: **CC-BY-4.0** ([`LICENSE-DATA`](LICENSE-DATA)) for data/schemas/docs · **MIT** ([`LICENSE-CODE`](LICENSE-CODE)) for code/scripts/tests ([`LICENSE`](LICENSE)).

Official non-commercial Open Data Portal & trilingual documentation: [86HC Open Data](https://www.86hc.com/en/open-data#global-corporate-identifiers) (published independently by [HC BUSINESS LIMITED / 86HC](https://www.86hc.com/en/)).
