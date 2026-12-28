## Summary

- Affected layer (`data/jurisdictions.json`, `data/identifiers/*.json`, `data/registries/*.json`, `examples/`, `scripts/`, `docs/`):
- Jurisdiction code(s) touched:

## Primary Source Evidence

- Official statute / tax authority / registry URL (deep link, no Wikipedia/homepages/mirrors):
- Effective date (`YYYY-MM-DD`, if transitioning):

## Verification Checklist

- [ ] `python scripts/validate.py` passed locally (Gates A–H)
- [ ] `python scripts/build.py` executed and updated `dist/` + `datapackage.json`
- [ ] `python -m unittest discover -s tests -v` passed locally (including Node.js parity)
- [ ] `python scripts/audit_urls.py --files <changed-json-files> --fail-on-hard-errors` passed locally
- [ ] Purely synthetic/specimen examples only (zero natural-person PII, PDPO Cap. 486)
- [ ] Hong Kong statutory & trilingual terminology discipline checked
- [ ] Agree to dual licensing: MIT for code (`LICENSE-CODE`), CC-BY-4.0 for data/docs (`LICENSE-DATA`)
