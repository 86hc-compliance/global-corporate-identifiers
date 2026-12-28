---
license: cc-by-4.0
language:
  - en
  - zh
pretty_name: "Global Corporate Identifiers, TINs & Official Free Registry Directory (ISO 3166 × KYB)"
size_categories:
  - n<1K
task_categories:
  - tabular-classification
  - question-answering
  - text-retrieval
tags:
  - kyb
  - corporate-registry
  - tin
  - ftin
  - w-8ben-e
  - vat
  - iso-3166
  - beneficial-ownership
  - compliance
configs:
  - config_name: jurisdictions
    data_files:
      - split: train
        path: dist/jurisdictions.csv
  - config_name: corporate_identifiers
    data_files:
      - split: train
        path: dist/corporate_identifiers.csv
  - config_name: official_registries
    data_files:
      - split: train
        path: dist/official_registries.csv
  - config_name: kyb_jurisdiction_profiles
    data_files:
      - split: train
        path: dist/kyb_jurisdiction_profiles.csv
---

# Global Corporate Identifiers (`v1.0.0`)

Relationally normalized open dataset of **corporate registration numbers**, **corporate tax identification numbers (IRS Form W-8BEN-E FTIN / CRS TIN)**, **VAT/GST IDs**, **unified business identifiers**, **37 verified statutory checksum algorithms**, and **117 official government registry portals** with an **8-field 5-value public transparency matrix** covering **100 major global, financial, and offshore jurisdictions** (100% G20, EU27, OECD 38, ASEAN 10, GCC 6; 256 ISO 3166 master rows, 156 honestly labelled `pending_research`).

![Global Corporate Identifiers v1.0.0 Coverage and Transparency Overview](assets/global-overview.svg)

## Quick Load (`datasets`)

```python
from datasets import load_dataset

ids = load_dataset("86hc/global-corporate-identifiers", "corporate_identifiers", split="train")
regs = load_dataset("86hc/global-corporate-identifiers", "official_registries", split="train")
profiles = load_dataset("86hc/global-corporate-identifiers", "kyb_jurisdiction_profiles", split="train")
```

## Zero Personal Data & Dual Licence

Contains **zero natural-person PII** (purely synthetic/specimen examples; compliant with Hong Kong PDPO, Cap. 486). Dual-licensed: **CC-BY-4.0** (`LICENSE-DATA`) for data/schemas/docs, **MIT** (`LICENSE-CODE`) for code/scripts/validators. Published independently by **86HC Research (HC BUSINESS LIMITED)** (Hong Kong SAR, China; Wikidata: `Q141959265`). Zenodo Concept DOI: [`10.5281/zenodo.25715716`](https://doi.org/10.5281/zenodo.25715716) (v1.0.0: [`10.5281/zenodo.25715717`](https://zenodo.org/records/25715717)).
