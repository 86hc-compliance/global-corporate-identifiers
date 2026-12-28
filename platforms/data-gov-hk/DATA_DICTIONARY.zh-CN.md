# 数据字典与合规声明（`Global Corporate Identifiers v1.0.0`）

- **数据集名称**：全球法团注册号、税号 TIN 与官方免费查册规范库（ISO 3166 × KYB），`v1.0.0`
- **发布机构**：恒诚商务有限公司（HC BUSINESS LIMITED / 86HC Research，中国香港；CR `2442486`、BRN `66820292`、TCSP 牌照编号 `TC006431`、Wikidata [`Q141959265`](https://www.wikidata.org/wiki/Q141959265)）
- **双轨授权**：**CC-BY-4.0**（数据、Schema、编译产物、SVG 与文档）· **MIT**（脚本、校验工具、测试与 CI）

## 1. 零个人资料声明（符合香港第 486 章）

本数据集仅收录公开法定编号规则、政府登记册元数据及纯数学合成样例，**不含任何自然人个人资料（PII）**，符合香港《个人资料（私隐）条例》（第 486 章）要求。

## 2. 技术与编码规范

- **CSV 格式**：RFC 4180、单行表头、LF 换行、无 BOM UTF-8。
- **结构规范**：JSON Schema Draft 2020-12（`schema/*.schema.json`）及 Frictionless `datapackage.json`。
- **完整性校验**：`dist/SHA256SUMS.txt` 提供全部 7 个编译产物的 SHA-256 哈希。

## 3. 核心表与视图说明

1. **`dist/jurisdictions.csv`（`256` 行）**：249 个 ISO 3166-1 法域 + 7 个子法域/超国家层（`EU`、`AE-DIFC`、`AE-ADGM`、`US-DE`、`US-WY`、`US-CA`、`US-NY`），含三语名称、集团标签、税务透明制度及 W-8BEN-E 默认处理方式。
2. **`dist/corporate_identifiers.csv`（`172` 行）**：严格区分 `company_registration_number`、`tax_id_tin`、`vat_gst`、`unified_id`（例如香港 2023-12-27 起唯一业务识别码 8 位 BRN/UBI 与 2023-12-26 停发的旧 7 位公司编号 `3352767` 物理拆分），提供双向兼容正则、37 套核验校验位算法标识、合成正负样例及历史制式切换生效日。
3. **`dist/official_registries.csv`（`117` 行）**：官方查册深链、Open API 文档、访问模式及 8 项公开字段五值透明度矩阵（`free_public` / `paid_public` / `restricted_legitimate_interest` / `non_public` / `not_applicable`）。
4. **`dist/kyb_jurisdiction_profiles.csv`（`100` 行）**：每法域一行 KYB 速查宽表。
5. **SQLite 视图**（`dist/corporate_identifiers.sqlite`）：`v_corporate_identifiers_full`、`v_official_registries_full`、`v_kyb_jurisdiction_profiles`、`v_jurisdiction_coverage`。
