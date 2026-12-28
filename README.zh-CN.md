# 全球法团注册号、税号 TIN 与官方免费查册规范库

[English](README.md) · [繁體中文（香港）](README.zh-HK.md) · [简体中文](README.zh-CN.md) · [方法论与独立性声明](METHODOLOGY.md)

[![Version](https://img.shields.io/badge/version-1.0.0-1d6ff2.svg)](CHANGELOG.md)
[![Coverage](https://img.shields.io/badge/coverage-100%2F256%20jurisdictions-059669.svg)](dist/coverage_matrix.json)
[![Checksums](https://img.shields.io/badge/checksums-37%20algorithms-1d6ff2.svg)](examples/validate_identifier.py)
[![License: CC-BY-4.0 / MIT](https://img.shields.io/badge/license-CC--BY--4.0%20%7C%20MIT-334155.svg)](LICENSE)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25715716.svg)](https://doi.org/10.5281/zenodo.25715716)

面向跨境 KYB、W-8BEN-E 与 CRS 税务合规的开放关系型参考数据集，覆盖 **100 个全球主要商业、金融与离岸法域**（**100% G20**、**100% 欧盟 27 国**、**100% OECD 38 国**、**100% 大中华区**、**100% 东盟 10 国**、**100% 海合会 GCC 6 国**，含 20 个离岸/金融中心及 4 个美国核心注册州与欧盟超国家层），其余 **156 个** ISO 3166-1 法域如实标注 `pending_research`。

![全球法团注册号与税号规范库 v1.0.0 覆盖与透明度概览](assets/global-overview.zh-CN.svg)

## 10 秒快速上手

```bash
# 零依赖 Python 3 校验工具（内置香港 2023-12-27 UBI 校验与 7 位旧公司编号防混淆拦截）
python examples/validate_identifier.py --jurisdiction HK --id 12345678-000
python examples/validate_identifier.py --jurisdiction HK --id 2442486
python examples/validate_identifier.py --jurisdiction KY --category tax_id_tin

# 零依赖 Node.js ESM 校验工具（与 Python 100% 判定一致）
node examples/validate_identifier.mjs --jurisdiction DE --id DE123456788
```

## 核心特性

- **四类识别码严格分离**：`company_registration_number`、`tax_id_tin`、`vat_gst`、`unified_id`。
- **37 套已核验校验位算法**：含中国 18 位统一社会信用代码（`GB 32100-2015` mod-31）、香港 8 位商业登记号码（BRN / UBI，剔除 `-000` 分行码并拦截旧 7 位公司编号 `3352767` 与 `F`+7 非香港公司编号）、日本 13 位法人编号（mod-9）、台湾 2023 修订 mod-5 统一编号、韩国 10 位 BRN、澳洲 ABN/ACN、欧盟多国 mod-11 / mod-97 / ISO 7064 Mod 11,10、俄罗斯 10 位 INN、泰国 13 位税号、秘鲁 RUC、哥伦比亚 NIT、土耳其 VKN、哈萨克斯坦 BIN、冰岛 Kennitala 及巴西 2026 年字母数字 CNPJ（`ASCII - 48` mod-11）。
- **8 项公开字段五值透明度矩阵**：`free_public`、`paid_public`、`restricted_legitimate_interest`、`non_public`、`not_applicable`，准确刻画香港 SCR、欧盟 `C-37/20` 后 UBO、BVI 2023 付费董事名册与英国 Companies House 免费全公开差异。
- **零自然人 PII & 双轨开源授权**：仅使用数学合成样例（符合香港第 486 章），数据与文档遵循 **CC-BY-4.0**（[`LICENSE-DATA`](LICENSE-DATA)），代码与工具遵循 **MIT**（[`LICENSE-CODE`](LICENSE-CODE)）。

- **100% 三语主管机构补全 & 自动归档流水线**：全部 `172` 条识别码规则与 `117` 个官方登记册均已补齐简体与香港繁体主管机构名称（`0` 空值，Gate F 强门禁）；配备 [scripts/archive_urls.py](scripts/archive_urls.py) 与 [.github/workflows/archive-snapshots.yml](.github/workflows/archive-snapshots.yml)（仅回填经核验的 Wayback HTTP 200 快照，绝不伪造）。

详见 [DATA_DICTIONARY.zh-CN.md](platforms/data-gov-hk/DATA_DICTIONARY.zh-CN.md) 与 [METHODOLOGY.md](METHODOLOGY.md)。Zenodo DOI 将于 `v1.0.0` 归档时正式签发。
