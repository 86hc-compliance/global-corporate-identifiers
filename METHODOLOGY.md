# Methodology & Provenance Standard (`v1.0.0`)

This document specifies the relational data model, 5-value registry transparency taxonomy, checksum rules, automated CI gates (A–H), zero-PII compliance posture, and independence disclosures governing **`global-corporate-identifiers`**.

---

## 1. Three-Table Relational Architecture

1. **`jurisdictions` (`data/jurisdictions.json`, 256 rows)**
   Master statistical table combining all **249 ISO 3166-1** countries/territories with **7** key sub-national incorporation/free-zone jurisdictions and supranational layers (`EU`, `AE-DIFC`, `AE-ADGM`, `US-DE`, `US-WY`, `US-CA`, `US-NY`). Records trilingual names (Hong Kong Oxford English, Mainland Simplified Chinese, Hong Kong Traditional Chinese), bloc memberships (`G20`, `EU27`, `OECD`, `ASEAN`, `GCC`, `EEA`, `CRS_PARTICIPATING`), corporate tax transparency regimes, and default IRS Form W-8BEN-E treatment. Uncovered jurisdictions (`156`) are honestly labelled `coverage_status = "pending_research"` in `dist/coverage_matrix.json`.
2. **`corporate_identifiers` (`data/identifiers/*.json`, 100 files)**
   Strictly separates four distinct identifier categories:
   - `company_registration_number`: Corporate registry filing identifiers (e.g., UK `CRN`, legacy HK 7-digit `CR No.`, Delaware File No., German `HRA/HRB`).
   - `tax_id_tin`: Corporate income tax identifiers used on CRS self-certifications and IRS Form W-8BEN-E Line 9b (or explicit `status = "not_issued"` rows for zero-CIT jurisdictions such as Cayman Islands and BVI).
   - `vat_gst`: Indirect tax identifiers (e.g., EU Member State VAT IDs verified via `EU-VIES`, UK VAT, India `GSTIN`).
   - `unified_id`: Single identifiers serving both corporate registration and tax administration (e.g., Hong Kong 8-digit `BRN/UBI` from `2023-12-27`, China 18-character `USCC`, Singapore `UEN`, Japan 13-digit Corporate Number, Brazil `CNPJ`).
3. **`official_registries` (`data/registries/*.json`, 100 files)**
   Authoritative government corporate registers, tax/TIN verification portals, VAT verifiers, and supranational interconnection portals (`EU-VIES`, `EU-BRIS`).

---

## 2. Five-Value Public Field Transparency Matrix

Every registry evaluates **8 KYB disclosure fields** (`pub_legal_name`, `pub_entity_status`, `pub_incorporation_date`, `pub_registered_address`, `pub_directors`, `pub_shareholders`, `pub_ubo`, `pub_financial_statements`) using a 5-value enum instead of misleading booleans:

| Value | Meaning | Example |
| :--- | :--- | :--- |
| `free_public` | Visible to the general public online without fee | UK Companies House (`8/8` fields), HK CR Quick Search basic fields |
| `paid_public` | Accessible to the public upon payment of a statutory registry fee | HK CR full particulars/Form NAR1, BVI VIRRGIN directors list (since `2023-01-01`) |
| `restricted_legitimate_interest` | Restricted to competent authorities, obliged entities, or applicants proving legitimate interest | EU UBO registers following CJEU `C-37/20` & `C-601/20`; HK SCR (Cap. 622 Part 12 Div 2A) |
| `non_public` | Confidential and unavailable to the general public | US IRS EIN, HK private company financial statements, SG RORC |
| `not_applicable` | Outside the scope of this specific registry (e.g., directors on a VAT checker) | `EU-VIES`, `HK-IRD-BRO` |

View `v_official_registries_full` computes an objective count `free_public_field_count` (`0–8`). **No subjective credit rating, risk score, or blacklist ranking is assigned.**

---

## 3. Four-Tier Evidence Standard & Checksum Policy

| Tier (`verification_tier`) | Meaning |
| :--- | :--- |
| `primary_statute_official` | Primary legislation or statutory registry notice (e.g., Hong Kong Cap. 310/622, GB 32100-2015, UAE Decree-Law No. 47/2022) |
| `tax_or_registry_official` | Official corporate registry portal, national tax authority, or government API documentation |
| `oecd_aeoi_official` | OECD Automatic Exchange of Information (CRS) TIN reference portal |
| `secondary_reference` | Secondary reference pending primary-source upgrade — **strictly prohibited** for any checksum rule |

All 37 mathematical checksum algorithms implemented in `examples/validate_identifier.py` (Python 3 stdlib) and mirrored 1:1 in `examples/validate_identifier.mjs` (Node.js ESM) are verified against published official formulas (including Taiwan MOF's April 2023 mod-5 UBN revision, HMRC's standard mod-97 and `9755` UK VAT algorithms for both 9-digit and 12-digit branch numbers, ISO/IEC 7064 Mod 11,10 for Germany `USt-IdNr`/`W-IdNr` and Croatia, France's La Poste SIRET exception and `FR` VAT mod-97 key, Spain's Orden EHA/451/2008 control matrix, Italy's provincial office code validation, Sweden's corporate `>= 20` rule, and Brazil's July 2026 alphanumeric `ASCII - 48` CNPJ rule). Where no public deterministic checksum is verified, `checksum_algorithm` is explicitly set to `none` (or `not_applicable` when `status = "not_issued"`).

---

## 4. Automated CI Gates (`scripts/validate.py`, Gates A–H)

- **Gate A**: Draft 2020-12 JSON Schema validation (`additionalProperties: false`) + PK/FK integrity (`parent_code`, `jurisdiction_code`, `verification_registry_id`).
- **Gate B**: Regex compilation + Python/JS portability (no `(?P<`, `\A`, `\Z`) + closed loop (`synthetic_examples` MUST pass normalization, regex, and checksum; `invalid_examples` MUST fail).
- **Gate C**: Every active `checksum_algorithm` must be registered in `examples/validate_identifier.py` and backed by primary/official sources (never `secondary_reference`).
- **Gate D**: Statutory anti-confusion invariants (`HK-BRN-UBI` cutover `2023-12-27`, `HK-CR-LEGACY` stopped `2023-12-26`, `US`/`US-*` → `form_w9_us_entity`, every non-EU covered jurisdiction explicitly declares a TIN or `status = "not_issued"` row).
- **Gate E**: URL hygiene (bans Wikipedia, `example.com`, `example.org`, `localhost`, `127.0.0.1`, `*.r2.dev`, bare `un.org`; checks `archive_url` hosts). `scripts/audit_urls.py` tracks live reachability, per-tier breakdowns, plain-HTTP checks, DoH RCODE disambiguation, and TLS missing-intermediate diagnostics; `scripts/archive_urls.py` (invoked by `.github/workflows/archive-snapshots.yml` on `ubuntu-latest`) backfills exclusively verified Wayback Machine HTTP 200 snapshots and never fabricates archive URLs.
- **Gate F**: Zero PII guard (blocks HC Business Limited's real BRN and real corporate specimens from appearing as synthetic examples) + **100% trilingual authority completeness** (non-empty `issuing_authority_zh_cn` / `issuing_authority_zh_hk` and `governing_authority_zh_cn` / `governing_authority_zh_hk` across all rows) + Hong Kong statutory terminology lint + Hong Kong Traditional Chinese lint against Taiwan variants.
- **Gate G**: v1.0.0 completeness gate (`100` covered jurisdictions: 100% G20, EU27, OECD 38, ASEAN 10, GCC 6, and `foreign-tin-checker` 61-economy baseline; `256` total master rows).
- **Gate H**: Deterministic rebuild check, SHA-256 verification (`dist/SHA256SUMS.txt`), Frictionless `datapackage.json`, self-contained Hugging Face/Kaggle staging bundles, and Python/Node.js parity unit tests.

---

## 5. Zero Personal Data Declaration (PDPO, Cap. 486)

This dataset compiles **exclusively public statutory formats, institutional registry metadata, and mathematically generated synthetic/specimen examples**. It contains **zero personal data** within the meaning of the **Personal Data (Privacy) Ordinance (Cap. 486)** of the Laws of Hong Kong.

---

## 6. Independence, Conflict-of-Interest & ISO 3166 Neutrality Notice

- **Publisher**: **HC BUSINESS LIMITED (86HC Research)**, Hong Kong SAR, China (CR No. `2442486`, BRN `66820292`, TCSP Licence No. `TC006431`, Wikidata [`Q141959265`](https://www.wikidata.org/wiki/Q141959265)).
- **Funding**: Self-funded with zero sponsorship from any government agency, bank, or credit bureau. Strictly non-commercial repository policy (zero advertisements, service quotes, or affiliate links).
- **Not Legal or Tax Advice**: Format and checksum checks detect structural/typographical errors only and do **not** confirm live entity status or tax residency; always verify against the official government registry.
- **ISO 3166 Nomenclature**: In alignment with ISO 3166-1 and UN statistical practice, `HK` (`Hong Kong SAR, China`), `MO` (`Macao SAR, China`), and `TW` (`Taiwan, Province of China`) carry `parent_code: "CN"`; disputed territories carry `parent_code: null` solely for neutral reference.

---

## 7. Dual Licensing

- **CC-BY-4.0** ([`LICENSE-DATA`](LICENSE-DATA)): `data/`, `dist/`, `schema/`, `datapackage.json`, `assets/`, `platforms/`, `*.md`, `CITATION.cff`, `.zenodo.json`.
- **MIT** ([`LICENSE-CODE`](LICENSE-CODE)): `scripts/`, `examples/`, `tests/`, `.github/`.
