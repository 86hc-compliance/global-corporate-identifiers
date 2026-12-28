# 數據字典與合規聲明（`Global Corporate Identifiers v1.0.0`）

- **數據集名稱**：全球法團註冊編號、稅號 TIN 與官方免費查冊規範庫（ISO 3166 × KYB），`v1.0.0`
- **發佈機構**：恒誠商務有限公司（HC BUSINESS LIMITED／86HC Research，中國香港；公司編號 `2442486`、商業登記號碼 `66820292`、TCSP 牌照編號 `TC006431`、Wikidata [`Q141959265`](https://www.wikidata.org/wiki/Q141959265)）
- **雙軌授權**：**CC-BY-4.0**（數據、Schema、編譯產物、SVG 及文件）· **MIT**（腳本、校驗工具、測試及 CI）

## 1. 零個人資料聲明（符合香港第 486 章）

本數據集僅收錄公開法定編號規則、政府登記冊元數據及純數學合成樣例，**不含任何自然人個人資料（PII）**，符合香港《個人資料（私隱）條例》（第 486 章）規定。

## 2. 技術與編碼規範

- **CSV 格式**：RFC 4180、單行表頭、LF 換行、無 BOM UTF-8。
- **結構規範**：JSON Schema Draft 2020-12（`schema/*.schema.json`）及 Frictionless `datapackage.json`。
- **完整性校驗**：`dist/SHA256SUMS.txt` 提供全部 7 個編譯產物的 SHA-256 數碼指紋。

## 3. 核心表與檢視說明

1. **`dist/jurisdictions.csv`（`256` 行）**：249 個 ISO 3166-1 法域加 7 個子法域／超國家層（`EU`、`AE-DIFC`、`AE-ADGM`、`US-DE`、`US-WY`、`US-CA`、`US-NY`），載有三語名稱、區域組織標籤、稅務透明制度及 W-8BEN-E 預設處理方式。
2. **`dist/corporate_identifiers.csv`（`172` 行）**：嚴格區分 `company_registration_number`、`tax_id_tin`、`vat_gst`、`unified_id`（例如香港 2023-12-27 起唯一業務識別碼 8 位商業登記號碼／UBI 與 2023-12-26 停發的舊 7 位公司編號 `3352767` 分開建模），載有 Python／JS 兼容正則、37 套核驗校驗位算法標識、合成正負樣例及歷史制式切換生效日期。
3. **`dist/official_registries.csv`（`117` 行）**：官方查冊深鏈、開放 API 文件、存取模式及 8 項公開欄位五值透明度矩陣（`free_public`／`paid_public`／`restricted_legitimate_interest`／`non_public`／`not_applicable`）。
4. **`dist/kyb_jurisdiction_profiles.csv`（`100` 行）**：每法域一行 KYB 速查寬表。
5. **SQLite 檢視**（`dist/corporate_identifiers.sqlite`）：`v_corporate_identifiers_full`、`v_official_registries_full`、`v_kyb_jurisdiction_profiles`、`v_jurisdiction_coverage`。
