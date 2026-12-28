# Contributing to `global-corporate-identifiers`

Thank you for helping keep this open corporate identifier and public registry reference accurate, verifiable, and free of personal data.

Please review [METHODOLOGY.md](METHODOLOGY.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) before opening a pull request.

## Verification & Zero-PII Rules

Every pull request adding or modifying files in `data/` must pass `scripts/validate.py` (Gates A–H):

1. **Authoritative sources only**: cite official corporate registries, tax authorities, primary legislation, or OECD AEOI/CRS TIN portals. Wikipedia, placeholder hosts (`example.com`, `localhost`), bare `un.org`, and anonymous object-storage mirrors (`*.r2.dev`) are rejected.
2. **No fabricated checksums**: checksum algorithms registered in `examples/validate_identifier.py` (and mirrored in `examples/validate_identifier.mjs`) must be backed by official specifications (`primary_statute_official`, `tax_or_registry_official`, or `oecd_aeoi_official` — never `secondary_reference`).
3. **Synthetic examples only (Zero PII)**: all `synthetic_examples` and `invalid_examples` must be mathematically generated/specimen values — never real individuals' TINs, SSNs, or personal data (compliant with Hong Kong PDPO, Cap. 486).
4. **Honest coverage**: if a jurisdiction or field cannot be verified from authoritative sources, mark `none`, `not_applicable`, `non_public`, or leave the jurisdiction in `pending_research`.
5. **Licensing**: code, scripts, examples, tests, and CI workflows are **MIT** ([`LICENSE-CODE`](LICENSE-CODE)); data, schemas, compiled artifacts, assets, and docs are **CC-BY-4.0** ([`LICENSE-DATA`](LICENSE-DATA)).

## Local Verification

```bash
pip install -r requirements.txt
python scripts/validate.py
python scripts/build.py
python -m unittest discover -s tests -v
python scripts/audit_urls.py --files data/identifiers/<code.json> data/registries/<code.json> --fail-on-hard-errors
```
