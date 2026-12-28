# Data Dictionary & Compliance Statement (`Global Corporate Identifiers v1.0.0`)

- **Dataset**: Global Corporate Identifiers, TINs & Official Free Registry Directory (ISO 3166 × KYB), `v1.0.0`
- **Publisher**: HC BUSINESS LIMITED (86HC Research), Hong Kong SAR, China (CR No. `2442486`, BRN `66820292`, TCSP Licence No. `TC006431`, Wikidata [`Q141959265`](https://www.wikidata.org/wiki/Q141959265))
- **Licence**: **CC-BY-4.0** (data, schemas, compiled artifacts, assets, docs) · **MIT** (scripts, examples, tests, CI)

## 1. Zero Personal Data Declaration (PDPO, Cap. 486)

All records describe public statutory formats, government registry metadata, and purely synthetic/specimen examples. **Zero natural-person personal data** is included (compliant with Hong Kong's **Personal Data (Privacy) Ordinance, Cap. 486**).

## 2. Technical Format

- **CSV**: RFC 4180, single header row, LF line endings, comma-delimited, UTF-8 **without BOM**.
- **Schemas**: JSON Schema Draft 2020-12 (`schema/*.schema.json`) + Frictionless Data Package (`datapackage.json`).
- **Integrity**: SHA-256 checksums in `dist/SHA256SUMS.txt`.

## 3. `dist/jurisdictions.csv` (`256` rows)

| Column | Type | Description |
| :--- | :--- | :--- |
| `code` | string (PK) | ISO 3166-1 Alpha-2, sub-jurisdiction (`US-DE`, `AE-DIFC`, `AE-ADGM`), or supranational (`EU`) |
| `alpha3` / `numeric_code` | string\|null | ISO 3166-1 Alpha-3 and 3-digit numeric code |
| `name_en` / `name_zh_cn` / `name_zh_hk` | string | Hong Kong Oxford English / Mainland Simplified Chinese / Hong Kong Traditional Chinese |
| `parent_code` | string\|null | Self-referencing FK (`CN` for `HK`/`MO`/`TW`; `US` for `US-*`; `AE` for `AE-*`; `GB` for Crown Dependencies/BOTs) |
| `jurisdiction_type` | enum | `sovereign_state`, `special_administrative_region`, `dependent_territory`, `subnational_state`, `financial_free_zone`, `supranational_union` |
| `is_subdivision` | integer (`0`/`1`) | `1` for sub-jurisdictions and `EU` |
| `region` | enum | `APAC`, `Europe`, `Americas`, `MENA`, `Sub-Saharan Africa`, `Caribbean & Offshore`, `Antarctica` |
| `blocs_json` | JSON array | `G20`, `EU27`, `OECD`, `ASEAN`, `GCC`, `EEA`, `CRS_PARTICIPATING` |
| `tax_transparency_regime` | enum | `standard_cit`, `territorial_tax`, `no_cit_offshore`, `mne_pillar2_cit_only`, `financial_free_zone_regime`, `not_applicable` |
| `is_offshore_ftin_exempt` | integer (`0`/`1`) | `1` where standard non-MNE companies typically are not issued corporate income tax TINs |
| `w8bene_default_treatment` | enum | `line_9b_required`, `line_9c_not_legally_required`, `line_9b_or_9c_conditional`, `form_w9_us_entity`, `not_assessed` |

## 4. `dist/corporate_identifiers.csv` (`172` rows across `100` covered jurisdictions)

Key columns: `identifier_id` (PK), `jurisdiction_code` (FK), `identifier_category` (`company_registration_number` | `tax_id_tin` | `vat_gst` | `unified_id`), `status` (`active` | `legacy_discontinued` | `phased_transition` | `not_issued`), trilingual official names & issuing authority, `format_description`, `regex_pattern` (Python/JS portable), `input_normalization`, `length_min` / `length_max`, `checksum_algorithm` (37 verified algorithms, `none`, or `not_applicable`), `synthetic_examples_json`, `invalid_examples_json`, `w8bene_line9b_status`, `w8bene_guidance`, `transition_effective_date`, `transition_notes`, `verification_registry_id` (FK), `legal_basis`, `verification_tier`, `source_url`, `last_verified`.

## 5. `dist/official_registries.csv` (`117` rows across `100` covered jurisdictions)

Key columns: `registry_id` (PK), `jurisdiction_code` (FK), `registry_scope`, trilingual names & governing authority, `search_url`, `api_docs_url`, `access_mode` (`open_api` | `web_search` | `web_search_with_login` | `paid_extract_only` | `non_public`), `free_basic_search`, `requires_registration_or_local_id`, `languages_supported_json`, 8 transparency columns (`pub_legal_name`, `pub_entity_status`, `pub_incorporation_date`, `pub_registered_address`, `pub_directors`, `pub_shareholders`, `pub_ubo`, `pub_financial_statements` — each `free_public` | `paid_public` | `restricted_legitimate_interest` | `non_public` | `not_applicable`), `free_public_field_count` (`0–8`), `legal_basis`, `verification_tier`, `legal_source_url`, `last_verified`.

## 6. SQLite Views (`dist/corporate_identifiers.sqlite`)

1. `v_corporate_identifiers_full`
2. `v_official_registries_full`
3. `v_kyb_jurisdiction_profiles` (`100` rows, one per covered jurisdiction)
4. `v_jurisdiction_coverage` (`256` rows, full ISO 3166 coverage matrix)
