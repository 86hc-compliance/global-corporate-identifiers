# 全球法團註冊編號、稅號 TIN 與官方免費查冊規範庫

[English](README.md) · [繁體中文（香港）](README.zh-HK.md) · [简体中文](README.zh-CN.md) · [方法論與獨立性聲明](METHODOLOGY.md)

[![Version](https://img.shields.io/badge/version-1.0.0-1d6ff2.svg)](CHANGELOG.md)
[![Coverage](https://img.shields.io/badge/coverage-100%2F256%20jurisdictions-059669.svg)](dist/coverage_matrix.json)
[![Checksums](https://img.shields.io/badge/checksums-37%20algorithms-1d6ff2.svg)](examples/validate_identifier.py)
[![License: CC-BY-4.0 / MIT](https://img.shields.io/badge/license-CC--BY--4.0%20%7C%20MIT-334155.svg)](LICENSE)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25715716.svg)](https://doi.org/10.5281/zenodo.25715716)

面向跨境 KYB、W-8BEN-E 及 CRS 稅務合規的開放關係型參考數據集，覆蓋 **100 個全球主要商業、金融及離岸法域**（**100% G20**、**100% 歐盟 27 國**、**100% OECD 38 國**、**100% 大中華區**、**100% 東盟 10 國**、**100% 海合會 GCC 6 國**，涵蓋 20 個離岸／金融中心、4 個美國主要註冊州及歐盟超國家層），其餘 **156 個** ISO 3166-1 法域如實標註 `pending_research`。

![全球法團註冊編號與稅號規範庫 v1.0.0 覆蓋與透明度概覽](assets/global-overview.zh-HK.svg)

## 10 秒快速上手

```bash
# 零依賴 Python 3 校驗工具（內置香港 2023-12-27 UBI 規則及舊 7 位公司編號防混淆攔截）
python examples/validate_identifier.py --jurisdiction HK --id 12345678-000
python examples/validate_identifier.py --jurisdiction HK --id 2442486
python examples/validate_identifier.py --jurisdiction KY --category tax_id_tin

# 零依賴 Node.js ESM 校驗工具（與 Python 100% 判定一致）
node examples/validate_identifier.mjs --jurisdiction DE --id DE123456788
```

## 核心特點

- **四類識別碼嚴格區分**：`company_registration_number`、`tax_id_tin`、`vat_gst`、`unified_id`。
- **37 套已核驗校驗位算法**：涵蓋香港 8 位商業登記號碼（BRN／UBI，自動剔除 `-000` 分行碼並拒絕舊 7 位公司編號 `3352767` 及 `F`+7 註冊非香港公司編號）、中國 18 位統一社會信用代碼（`GB 32100-2015` mod-31）、日本 13 位法人編號（mod-9）、台灣 2023 修訂 mod-5 統一編號、韓國 10 位 BRN、澳洲 ABN／ACN、歐盟多國 mod-11／mod-97／ISO 7064 Mod 11,10、俄羅斯 10 位 INN、泰國 13 位稅號、秘魯 RUC、哥倫比亞 NIT、土耳其 VKN、哈薩克斯坦 BIN、冰島 Kennitala 及巴西 2026 年字母數字 CNPJ（`ASCII - 48` mod-11）。
- **8 項公開欄位五值透明度矩陣**：`free_public`、`paid_public`、`restricted_legitimate_interest`、`non_public`、`not_applicable`，準確反映香港重要控制人登記冊（SCR，僅供執法機構查閱）、歐盟 `C-37/20` 判決後 UBO 查閱限制、英屬處女群島（BVI）2023 年付費董事名單及英國 Companies House 免費全公開之差異。
- **零個人資料與雙軌授權**：只含數學合成樣例（符合香港第 486 章《個人資料（私隱）條例》）；數據及文件採用 **CC-BY-4.0**（[`LICENSE-DATA`](LICENSE-DATA)），代碼及工具採用 **MIT**（[`LICENSE-CODE`](LICENSE-CODE)）。

- **100% 三語主管機構補全與自動存檔流水線**：全部 `172` 條識別碼規則及 `117` 個官方登記冊均已補齊簡體與香港正宗繁體主管機構名稱（`0` 空值，Gate F 強制門禁）；配備 [scripts/archive_urls.py](scripts/archive_urls.py) 及 [.github/workflows/archive-snapshots.yml](.github/workflows/archive-snapshots.yml)（只回填經核驗之 Wayback HTTP 200 快照，絕不偽造）。

詳情請參閱 [DATA_DICTIONARY.zh-HK.md](platforms/data-gov-hk/DATA_DICTIONARY.zh-HK.md) 及 [METHODOLOGY.md](METHODOLOGY.md)。Zenodo DOI 將於 `v1.0.0` 歸檔時正式簽發。
