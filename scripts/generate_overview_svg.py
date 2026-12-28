#!/usr/bin/env python3
"""Generate pure single-language overview SVGs from compiled dist/ artifacts (pure Python stdlib).

Outputs:
  - assets/global-overview.svg       (Hong Kong Oxford English)
  - assets/global-overview.zh-CN.svg (Mainland Simplified Chinese)
  - assets/global-overview.zh-HK.svg (Hong Kong Traditional Chinese)

Swiss institutional minimalism: white canvas, full 1px closed borders, symmetric 8px/12px corners,
restrained font weights (500/600), tabular-nums, zero thick left accent strips.
"""

from __future__ import annotations

import json
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT / "dist"
ASSETS_DIR = ROOT / "assets"

LOCALES: dict[str, dict] = {
    "en": {
        "out": "global-overview.svg",
        "font": '-apple-system, BlinkMacSystemFont, "Segoe UI", "Inter", Arial, sans-serif',
        "title": "Global Corporate Identifiers v{version} Coverage and Transparency Overview",
        "desc": "Summary of {covered} covered jurisdictions ({total_jur} ISO 3166 total), {ids_tot} identifier rules, {algs} verified checksum algorithms, and {regs_tot} official registries.",
        "header": "Global Corporate Identifiers",
        "badge_x": 348,
        "subtitle": "ISO 3166 × KYB corporate registration numbers, TINs (W-8BEN-E FTIN), VAT/GST IDs & official registry transparency",
        "kpis": [
            ("Jurisdictions Covered", "100% G20 · EU27 · OECD · ASEAN · GCC"),
            ("Identifier Rules", "{algs} verified checksum algorithms"),
            ("Official Registries", "{free_regs} offer free basic search"),
            ("ISO 3166 Pending", "Explicitly marked pending_research"),
        ],
        "left_title": "Identifier Category Distribution",
        "cats": [
            ("tax_id_tin", "Corporate Tax ID / TIN", "#1d6ff2"),
            ("company_registration_number", "Company Reg. No. (CRN)", "#059669"),
            ("unified_id", "Unified ID (UBI / UEN / USCC)", "#475569"),
            ("vat_gst", "VAT / GST Number", "#d97706"),
        ],
        "left_footer": "Rules with checksums: {chk_rules}/{ids_tot} · Primary/official sources: 100.0% · Zero PII (Cap. 486)",
        "right_title": "Registry Access & 2023–2026 Milestones",
        "right_sub": "Official Registries by Access Mode ({regs_tot} portals)",
        "modes": [
            ("web_search", "Web", "#1d6ff2"),
            ("open_api", "Open API", "#059669"),
            ("other", "Login / Paid / Non-Pub", "#64748b"),
        ],
        "milestones_sub": "Selected 2023–2026 Identifier Transitions",
        "shifts": [
            ("HK", "2023-12-27", "8-digit BRN/UBI replaces CR No. (3352767)", "In Force"),
            ("DE", "2024-11-01", "W-IdNr phased rollout (§ 139c AO)", "Phased"),
            ("BM", "2025-01-01", "Corporate Income Tax (MNE EUR 750M+)", "In Force"),
            ("BR", "2026-07-01", "Alphanumeric CNPJ (IN RFB 2.229/2024)", "Phased"),
        ],
        "pill_in_force": "In Force",
        "footer_left": "Published independently by 86HC Research (HC BUSINESS LIMITED, Hong Kong SAR · Wikidata Q141959265)",
        "footer_right": "CC-BY-4.0 (Data) · MIT (Code) · Zero PII",
    },
    "zh-CN": {
        "out": "global-overview.zh-CN.svg",
        "font": '-apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans SC", "Microsoft YaHei", Arial, sans-serif',
        "title": "全球法团注册号与税号规范库 v{version} 覆盖与透明度概览",
        "desc": "汇总 {covered} 个已覆盖法域（ISO 3166 共 {total_jur} 个）、{ids_tot} 条编号规则、{algs} 套校验算法及 {regs_tot} 个官方查册入口。",
        "header": "全球法团注册号与税号规范库",
        "badge_x": 356,
        "subtitle": "ISO 3166 × KYB 公司注册号、企业税号（W-8BEN-E FTIN）、增值税号与官方查册透明度矩阵",
        "kpis": [
            ("已覆盖法域", "100% G20 · 欧盟 27 · OECD · 东盟 · GCC"),
            ("识别码规则", "含 {algs} 套已核验校验位算法"),
            ("官方登记册", "{free_regs} 个支持免费基础查询"),
            ("待研究法域", "如实标注 pending_research"),
        ],
        "left_title": "识别码类别分布",
        "cats": [
            ("tax_id_tin", "企业税号 / TIN", "#1d6ff2"),
            ("company_registration_number", "公司注册编号", "#059669"),
            ("unified_id", "统一识别码（UBI / UEN / USCC）", "#475569"),
            ("vat_gst", "增值税 / 消费税号", "#d97706"),
        ],
        "left_footer": "含校验算法规则：{chk_rules}/{ids_tot} · 官方信源：100.0% · 零自然人 PII",
        "right_title": "登记册访问模式与 2023–2026 关键节点",
        "right_sub": "官方登记册访问模式分布（共 {regs_tot} 个）",
        "modes": [
            ("web_search", "网页查询", "#1d6ff2"),
            ("open_api", "开放 API", "#059669"),
            ("other", "登录/付费/非公开", "#64748b"),
        ],
        "milestones_sub": "2023–2026 代表性制式切换节点",
        "shifts": [
            ("HK", "2023-12-27", "8 位 BRN/UBI 取代旧 7 位公司编号", "已生效"),
            ("DE", "2024-11-01", "德国 W-IdNr 分阶段推行（§ 139c AO）", "推进中"),
            ("BM", "2025-01-01", "百慕大跨国集团企业所得税生效", "已生效"),
            ("BR", "2026-07-01", "巴西字母数字 CNPJ 过渡启动", "推进中"),
        ],
        "pill_in_force": "已生效",
        "footer_left": "由恒诚商务有限公司（HC BUSINESS LIMITED，中国香港）独立发布 · Wikidata Q141959265",
        "footer_right": "CC-BY-4.0（数据）· MIT（代码）· 零 PII",
    },
    "zh-HK": {
        "out": "global-overview.zh-HK.svg",
        "font": '-apple-system, BlinkMacSystemFont, "PingFang HK", "Noto Sans HK", "Microsoft JhengHei", Arial, sans-serif',
        "title": "全球法團註冊編號與稅號規範庫 v{version} 覆蓋與透明度概覽",
        "desc": "匯總 {covered} 個已覆蓋法域（ISO 3166 共 {total_jur} 個）、{ids_tot} 條編號規則、{algs} 套校驗算法及 {regs_tot} 個官方查冊入口。",
        "header": "全球法團註冊編號與稅號規範庫",
        "badge_x": 380,
        "subtitle": "ISO 3166 × KYB 公司註冊編號、企業稅號（W-8BEN-E FTIN）、增值稅編號及官方查冊透明度矩陣",
        "kpis": [
            ("已覆蓋法域", "100% G20 · 歐盟 27 · OECD · 東盟 · GCC"),
            ("識別碼規則", "含 {algs} 套已核驗校驗位算法"),
            ("官方登記冊", "{free_regs} 個支援免費基礎查詢"),
            ("待研究法域", "如實標註 pending_research"),
        ],
        "left_title": "識別碼類別分佈",
        "cats": [
            ("tax_id_tin", "企業稅號／TIN", "#1d6ff2"),
            ("company_registration_number", "公司註冊編號", "#059669"),
            ("unified_id", "統一識別碼（UBI／UEN／USCC）", "#475569"),
            ("vat_gst", "增值稅／消費稅編號", "#d97706"),
        ],
        "left_footer": "含校驗算法規則：{chk_rules}/{ids_tot} · 官方信源：100.0% · 零個人資料（第486章）",
        "right_title": "登記冊存取模式與 2023–2026 重要節點",
        "right_sub": "官方登記冊存取模式分佈（共 {regs_tot} 個）",
        "modes": [
            ("web_search", "網上查詢", "#1d6ff2"),
            ("open_api", "開放 API", "#059669"),
            ("other", "登入／收費／非公開", "#64748b"),
        ],
        "milestones_sub": "2023–2026 代表性制式切換節點",
        "shifts": [
            ("HK", "2023-12-27", "8 位 BRN／UBI 取代舊 7 位公司編號", "已生效"),
            ("DE", "2024-11-01", "德國 W-IdNr 分階段推行（§ 139c AO）", "推進中"),
            ("BM", "2025-01-01", "百慕達跨國集團企業所得稅生效", "已生效"),
            ("BR", "2026-07-01", "巴西字母數字 CNPJ 過渡啟動", "推進中"),
        ],
        "pill_in_force": "已生效",
        "footer_left": "由恒誠商務有限公司（HC BUSINESS LIMITED，中國香港）獨立發佈 · Wikidata Q141959265",
        "footer_right": "CC-BY-4.0（數據）· MIT（代碼）· 零 PII",
    },
}


def render_svg(cfg: dict, cov: dict) -> str:
    s = cov["summary"]
    b = cov["breakdowns"]
    version = cov["schema_version"]
    total_jur = s["total_jurisdictions"]
    covered = s["covered"]
    pending = s["pending_research"]
    ids_tot = s["identifier_rules_total"]
    chk_rules = s["identifier_rules_with_checksum"]
    algs = s["distinct_checksum_algorithms"]
    regs_tot = s["official_registries_total"]
    free_regs = s["free_basic_search_registries"]

    cat_map = b["by_identifier_category"]
    bar_x, bar_w, y = 56, 392, 262
    bars_svg: list[str] = []
    for key, label, color in cfg["cats"]:
        cnt = cat_map.get(key, 0)
        pct = (cnt / ids_tot * 100.0) if ids_tot else 0.0
        fill_w = max(4.0, round(bar_w * (cnt / ids_tot), 1)) if cnt > 0 else 0.0
        bars_svg.append(
            f'<text x="{bar_x}" y="{y}" font-size="12" font-weight="500" fill="#0f172a">{escape(label)}</text>'
            f'<text x="{bar_x + bar_w}" y="{y}" text-anchor="end" font-size="12" font-weight="500" fill="#334155" style="font-variant-numeric:tabular-nums">{cnt:,} ({pct:.1f}%)</text>'
            f'<rect x="{bar_x}" y="{y + 8}" width="{bar_w}" height="10" rx="5" fill="#e2e8f0"/>'
            + (f'<rect x="{bar_x}" y="{y + 8}" width="{fill_w}" height="10" rx="5" fill="{color}"/>' if cnt > 0 else "")
        )
        y += 44

    amap = b["by_registry_access_mode"]
    mode_vals = {
        "web_search": amap.get("web_search", 0),
        "open_api": amap.get("open_api", 0),
        "other": amap.get("web_search_with_login", 0) + amap.get("paid_extract_only", 0) + amap.get("non_public", 0),
    }
    seg_x, seg_w, seg_y = 512, 392, 266
    cur_x, lx = float(seg_x), seg_x
    seg_svg: list[str] = []
    for idx, (key, label, color) in enumerate(cfg["modes"]):
        c = mode_vals[key]
        w = max(0.0, round(seg_x + seg_w - cur_x, 1)) if idx == 2 else round(seg_w * (c / max(1, regs_tot)), 1)
        seg_svg.append(f'<rect x="{cur_x:.1f}" y="{seg_y}" width="{w:.1f}" height="14" rx="2" fill="{color}"/>')
        cur_x += w
        seg_svg.append(
            f'<rect x="{lx}" y="{seg_y + 26}" width="10" height="10" rx="2" fill="{color}"/>'
            f'<text x="{lx + 15}" y="{seg_y + 35}" font-size="11" fill="#334155" style="font-variant-numeric:tabular-nums">{escape(label)}: {c}</text>'
        )
        lx += 116 if idx == 0 else 112

    shift_svg: list[str] = []
    sy = 338
    for code, dt, desc, status in cfg["shifts"]:
        active = status == cfg["pill_in_force"]
        pbg = "#ecfdf5" if active else "#f1f5f9"
        pfg = "#047857" if active else "#475569"
        shift_svg.append(
            f'<rect x="512" y="{sy}" width="392" height="28" rx="6" fill="#f8fafc" stroke="#e2e8f0" stroke-width="1"/>'
            f'<text x="524" y="{sy + 18}" font-size="11" font-weight="600" fill="#0f172a" font-family="ui-monospace,SFMono-Regular,Consolas,monospace">{escape(code)}</text>'
            f'<text x="550" y="{sy + 18}" font-size="11" fill="#64748b" font-family="ui-monospace,SFMono-Regular,Consolas,monospace">{escape(dt)}</text>'
            f'<text x="626" y="{sy + 18}" font-size="10.2" fill="#334155">{escape(desc)}</text>'
            f'<rect x="845" y="{sy + 6}" width="51" height="16" rx="8" fill="{pbg}" stroke="#e2e8f0" stroke-width="0.8"/>'
            f'<text x="870.5" y="{sy + 17.5}" text-anchor="middle" font-size="9.5" font-weight="500" fill="{pfg}">{escape(status)}</text>'
        )
        sy += 34

    kpi_vals = [f"{covered} / {total_jur}", f"{ids_tot}", f"{regs_tot}", f"{pending}"]
    kpi_colors = ["#1d6ff2", "#0f172a", "#059669", "#475569"]
    kpi_svg: list[str] = []
    for idx, (label, sub_tpl) in enumerate(cfg["kpis"]):
        kx = 40 + idx * 224
        sub = sub_tpl.format(algs=algs, free_regs=free_regs)
        kpi_svg.append(
            f'<rect x="{kx}" y="110" width="208" height="78" rx="8" fill="#f8fafc" stroke="#e2e8f0" stroke-width="1"/>'
            f'<text x="{kx + 16}" y="144" font-size="25" font-weight="600" fill="{kpi_colors[idx]}" style="font-variant-numeric:tabular-nums">{escape(kpi_vals[idx])}</text>'
            f'<text x="{kx + 16}" y="164" font-size="12" font-weight="500" fill="#334155">{escape(label)}</text>'
            f'<text x="{kx + 16}" y="179" font-size="10.2" fill="#64748b">{escape(sub)}</text>'
        )

    title_txt = cfg["title"].format(version=version)
    desc_txt = cfg["desc"].format(covered=covered, total_jur=total_jur, ids_tot=ids_tot, algs=algs, regs_tot=regs_tot)
    left_footer = cfg["left_footer"].format(chk_rules=chk_rules, ids_tot=ids_tot)
    right_sub = cfg["right_sub"].format(regs_tot=regs_tot)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="960" height="530" viewBox="0 0 960 530" role="img" aria-labelledby="title desc">
  <title id="title">{escape(title_txt)}</title>
  <desc id="desc">{escape(desc_txt)}</desc>
  <style>
    text {{ font-family: {cfg["font"]}; }}
  </style>
  <rect x="0" y="0" width="960" height="530" fill="#ffffff"/>
  <rect x="16" y="16" width="928" height="498" rx="12" fill="#ffffff" stroke="#e2e8f0" stroke-width="1"/>
  <text x="40" y="54" font-size="22" font-weight="600" fill="#0f172a">{escape(cfg["header"])}</text>
  <rect x="{cfg["badge_x"]}" y="37" width="58" height="22" rx="11" fill="#eff6ff" stroke="#bfdbfe" stroke-width="1"/>
  <text x="{cfg["badge_x"] + 29}" y="52" text-anchor="middle" font-size="11.5" font-weight="500" fill="#1d6ff2">v{escape(version)}</text>
  <text x="40" y="76" font-size="12.5" fill="#475569">{escape(cfg["subtitle"])}</text>
  <line x1="40" y1="92" x2="920" y2="92" stroke="#e2e8f0" stroke-width="1"/>
  <g>{"".join(kpi_svg)}</g>
  <rect x="40" y="206" width="424" height="266" rx="8" fill="#ffffff" stroke="#e2e8f0" stroke-width="1"/>
  <text x="56" y="232" font-size="14" font-weight="600" fill="#0f172a">{escape(cfg["left_title"])}</text>
  <line x1="56" y1="242" x2="448" y2="242" stroke="#f1f5f9" stroke-width="1"/>
  {"".join(bars_svg)}
  <text x="56" y="454" font-size="11" fill="#475569" style="font-variant-numeric:tabular-nums">{escape(left_footer)}</text>
  <rect x="496" y="206" width="424" height="266" rx="8" fill="#ffffff" stroke="#e2e8f0" stroke-width="1"/>
  <text x="512" y="232" font-size="14" font-weight="600" fill="#0f172a">{escape(cfg["right_title"])}</text>
  <line x1="512" y1="242" x2="904" y2="242" stroke="#f1f5f9" stroke-width="1"/>
  <text x="512" y="258" font-size="11.5" font-weight="500" fill="#475569">{escape(right_sub)}</text>
  {"".join(seg_svg)}
  <text x="512" y="328" font-size="11.5" font-weight="500" fill="#475569">{escape(cfg["milestones_sub"])}</text>
  {"".join(shift_svg)}
  <line x1="40" y1="486" x2="920" y2="486" stroke="#e2e8f0" stroke-width="1"/>
  <text x="40" y="503" font-size="10.5" fill="#64748b">{escape(cfg["footer_left"])}</text>
  <text x="920" y="503" text-anchor="end" font-size="10.5" fill="#64748b">{escape(cfg["footer_right"])}</text>
</svg>
'''


def main() -> int:
    cov = json.loads((DIST_DIR / "coverage_matrix.json").read_text(encoding="utf-8"))
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for lang, cfg in LOCALES.items():
        out = ASSETS_DIR / cfg["out"]
        out.write_text(render_svg(cfg, cov), encoding="utf-8", newline="\n")
        print(f"Generated [{lang}] {out} ({out.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
