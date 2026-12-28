# Security Policy & Data Integrity Reporting

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `1.x` | Yes |
| `< 1.0.0` | No (upgrade to latest release) |

## Reporting a Vulnerability, PII Leak, or Integrity Issue

If you discover:
- A real natural person's TIN, ID number, or other personal data inadvertently included in `data/`, `examples/`, or `tests/`;
- A security issue in `scripts/*.py`, `examples/validate_identifier.py`, `examples/validate_identifier.mjs`, or CI workflows;
- A tampered artifact whose SHA-256 hash does not match `dist/SHA256SUMS.txt`; or
- A fabricated, hijacked, or malicious `source_url` / `search_url` / `archive_url` inside `data/`,

please report it **privately** using GitHub Security Advisories (`Security` → `Report a vulnerability`) or by emailing `compliance@86hc.com` with subject `[SECURITY] global-corporate-identifiers`.

For ordinary statutory updates (e.g., new tax ID formats, registry URL migrations, or public transparency changes), please open a public issue using the [Identifier Update Issue Template](.github/ISSUE_TEMPLATE/identifier-update.yml).

## Response Targets

- Acknowledgement: within 3 business days.
- Triage and remediation plan for confirmed PII, security, or statutory integrity issues: within 7 business days.
