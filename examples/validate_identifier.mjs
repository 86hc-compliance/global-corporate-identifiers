#!/usr/bin/env node
/**
 * Zero-dependency Node.js ESM validator mirroring examples/validate_identifier.py.
 * Reads dist/corporate_identifiers_full.json and returns identical verdicts.
 */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const DEFAULT_JSON = path.join(ROOT, "dist", "corporate_identifiers_full.json");

const USCC_CHARS = "0123456789ABCDEFGHJKLMNPQRTUWXY";
const USCC_WEIGHTS = [1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28];
const GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";
const TRANSPARENCY_FIELDS = [
  "pub_legal_name",
  "pub_entity_status",
  "pub_incorporation_date",
  "pub_registered_address",
  "pub_directors",
  "pub_shareholders",
  "pub_ubo",
  "pub_financial_statements",
];

function normalizeValue(raw, mode) {
  const s = String(raw ?? "").trim();
  if (mode === "strip_whitespace_upper") return s.replace(/\s+/g, "").toUpperCase();
  if (mode === "strip_separators_upper") return s.replace(/[\s.\-/]/g, "").toUpperCase();
  if (mode === "digits_only") return s.replace(/\D+/g, "");
  if (mode === "strip_hk_branch_suffix") {
    const clean = s.replace(/\s+/g, "").toUpperCase();
    return /^\d{8}-?\d{3}$/.test(clean) ? clean.slice(0, 8) : clean;
  }
  if (mode === "exact_upper") return s.toUpperCase();
  return s;
}

function luhnValid(digits) {
  if (!/^\d+$/.test(digits)) return false;
  let total = 0;
  let alt = false;
  for (let i = digits.length - 1; i >= 0; i -= 1) {
    let n = Number(digits[i]);
    if (alt) {
      n *= 2;
      if (n > 9) n -= 9;
    }
    total += n;
    alt = !alt;
  }
  return total % 10 === 0;
}

function iso7064Mod1110(payload, checkChar) {
  if (!/^\d+$/.test(payload) || !/^\d$/.test(checkChar)) return false;
  let product = 10;
  for (const ch of payload) {
    let total = (Number(ch) + product) % 10;
    if (total === 0) total = 10;
    product = (total * 2) % 11;
  }
  return (11 - product) % 10 === Number(checkChar);
}

const okRes = (ok) => [ok, ok ? "VALID_CHECKSUM" : "CHECKSUM_FAILED"];

export const CHECKSUM_REGISTRY = {
  hk_brn_ubi(val) {
    const clean = val.replace(/\s+/g, "").toUpperCase();
    if (/^\d{8}$/.test(clean)) return [true, "VALID_HK_BRN_UBI"];
    if (/^\d{7}$/.test(clean)) return [false, "HK_LEGACY_CR_NOT_TIN"];
    if (/^F\d{7}$/.test(clean)) return [false, "HK_NON_HK_CR_NOT_TIN"];
    return [false, "CHECKSUM_FORMAT_FAILED"];
  },
  cn_uscc_mod31(val) {
    const s = val.toUpperCase();
    if (!/^[0-9A-HJ-NPQRTUWXY]{18}$/.test(s)) return [false, "CHECKSUM_FORMAT_FAILED"];
    let total = 0;
    for (let i = 0; i < 17; i += 1) total += USCC_CHARS.indexOf(s[i]) * USCC_WEIGHTS[i];
    return okRes(s[17] === USCC_CHARS[(31 - (total % 31)) % 31]);
  },
  tw_ubn_mod5(val) {
    if (!/^\d{8}$/.test(val)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const w = [1, 2, 1, 2, 1, 2, 4, 1];
    let total = 0;
    for (let i = 0; i < 8; i += 1) {
      const p = Number(val[i]) * w[i];
      total += Math.floor(p / 10) + (p % 10);
    }
    if (total % 5 === 0) return [true, "VALID_CHECKSUM"];
    if (val[6] === "7" && (total + 1) % 5 === 0) return [true, "VALID_CHECKSUM"];
    return [false, "CHECKSUM_FAILED"];
  },
  jp_houjin_mod9(val) {
    if (!/^[1-9]\d{12}$/.test(val)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const base = val.slice(1);
    let total = 0;
    for (let i = 0; i < 12; i += 1) {
      const d = Number(base[11 - i]);
      total += (i + 1) % 2 === 1 ? d : d * 2;
    }
    return okRes(Number(val[0]) === 9 - (total % 9));
  },
  kr_brn_mod10(val) {
    if (!/^\d{10}$/.test(val)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const w = [1, 3, 7, 1, 3, 7, 1, 3, 5];
    let total = 0;
    for (let i = 0; i < 9; i += 1) total += Number(val[i]) * w[i];
    total += Math.floor((Number(val[8]) * 5) / 10);
    return okRes(Number(val[9]) === (10 - (total % 10)) % 10);
  },
  au_abn_mod89(val) {
    if (!/^\d{11}$/.test(val)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const w = [10, 1, 3, 5, 7, 9, 11, 13, 15, 17, 19];
    let total = 0;
    for (let i = 0; i < 11; i += 1) total += (Number(val[i]) - (i === 0 ? 1 : 0)) * w[i];
    return okRes(total % 89 === 0);
  },
  au_acn_mod10(val) {
    if (!/^\d{9}$/.test(val)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const w = [8, 7, 6, 5, 4, 3, 2, 1];
    let total = 0;
    for (let i = 0; i < 8; i += 1) total += Number(val[i]) * w[i];
    return okRes(Number(val[8]) === (10 - (total % 10)) % 10);
  },
  nz_ird_mod11(val) {
    if (!/^\d{8,9}$/.test(val)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const num = Number(val);
    if (num < 10_000_000 || num > 150_000_000) return [false, "CHECKSUM_RANGE_FAILED"];
    const base = val.slice(0, -1).padStart(8, "0");
    const check = Number(val.slice(-1));
    for (const w of [[3, 2, 7, 6, 5, 4, 3, 2], [7, 4, 3, 2, 5, 2, 7, 6]]) {
      let total = 0;
      for (let i = 0; i < 8; i += 1) total += Number(base[i]) * w[i];
      const rem = total % 11;
      const calc = rem === 0 ? 0 : 11 - rem;
      if (calc < 10) return okRes(calc === check);
    }
    return [false, "CHECKSUM_FAILED"];
  },
  in_gstin_mod36(val) {
    const s = val.toUpperCase();
    if (!/^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/.test(s)) return [false, "CHECKSUM_FORMAT_FAILED"];
    let factor = 1;
    let total = 0;
    for (let i = 0; i < 14; i += 1) {
      const addend = factor * GSTIN_CHARS.indexOf(s[i]);
      factor = factor === 1 ? 2 : 1;
      total += Math.floor(addend / 36) + (addend % 36);
    }
    return okRes(s[14] === GSTIN_CHARS[(36 - (total % 36)) % 36]);
  },
  ca_bn_luhn(val) {
    const m = val.toUpperCase().match(/^(\d{9})(?:[A-Z]{2}\d{4})?$/);
    if (!m) return [false, "CHECKSUM_FORMAT_FAILED"];
    return okRes(luhnValid(m[1]));
  },
  gb_vat_mod97(val) {
    let s = val.toUpperCase();
    if (s.startsWith("GB")) s = s.slice(2);
    if (!/^\d{9}(?:\d{3})?$/.test(s)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const d9 = s.slice(0, 9);
    const base7 = Number(d9.slice(0, 7));
    if (base7 < 100_000) return [false, "CHECKSUM_RANGE_FAILED"];
    const w = [8, 7, 6, 5, 4, 3, 2];
    let weighted = 0;
    for (let i = 0; i < 7; i += 1) weighted += Number(d9[i]) * w[i];
    const check = Number(d9.slice(7, 9));
    const stdOk = (weighted + check) % 97 === 0;
    const altOk = base7 >= 1_000_000 && (weighted + check - 55) % 97 === 0;
    return okRes(stdOk || altOk);
  },
  de_ustid_iso7064(val) {
    let s = val.toUpperCase();
    if (s.startsWith("DE")) s = s.slice(2);
    const m = s.match(/^([1-9]\d{8})(?:-\d{5})?$/);
    if (!m) return [false, "CHECKSUM_FORMAT_FAILED"];
    const core = m[1];
    return okRes(iso7064Mod1110(core.slice(0, 8), core[8]));
  },
  fr_siren_luhn(val) {
    if (!/^(?:\d{9}|\d{14})$/.test(val)) return [false, "CHECKSUM_FORMAT_FAILED"];
    if (val.length === 9) return okRes(luhnValid(val));
    if (!luhnValid(val.slice(0, 9))) return [false, "CHECKSUM_FAILED"];
    if (val.startsWith("356000000") && val !== "35600000000048") {
      let sum = 0;
      for (const ch of val) sum += Number(ch);
      return okRes(sum % 5 === 0);
    }
    return okRes(luhnValid(val));
  },
  fr_vat_mod97(val) {
    const m = val.toUpperCase().match(/^FR([0-9A-HJ-NP-Z]{2})(\d{9})$/);
    if (!m) return [false, "CHECKSUM_FORMAT_FAILED"];
    const [, key, siren] = m;
    if (!luhnValid(siren)) return [false, "CHECKSUM_FAILED"];
    if (/^\d{2}$/.test(key)) {
      const exp = (12 + 3 * (Number(siren) % 97)) % 97;
      return okRes(Number(key) === exp);
    }
    return [true, "VALID_CHECKSUM"];
  },
  nl_rsin_11proef(val) {
    if (!/^\d{9}$/.test(val)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const w = [9, 8, 7, 6, 5, 4, 3, 2, -1];
    let total = 0;
    for (let i = 0; i < 9; i += 1) total += Number(val[i]) * w[i];
    return okRes(total % 11 === 0 && Number(val) !== 0);
  },
  be_cbe_mod97(val) {
    let s = val.toUpperCase();
    if (s.startsWith("BE")) s = s.slice(2);
    if (!/^[01]\d{9}$/.test(s)) return [false, "CHECKSUM_FORMAT_FAILED"];
    return okRes(Number(s.slice(8, 10)) === 97 - (Number(s.slice(0, 8)) % 97));
  },
  ch_uid_mod11(val) {
    let s = val.toUpperCase();
    if (s.startsWith("CHE")) s = s.slice(3);
    if (!/^\d{9}$/.test(s)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const w = [5, 4, 3, 2, 7, 6, 5, 4];
    let total = 0;
    for (let i = 0; i < 8; i += 1) total += Number(s[i]) * w[i];
    let exp = 11 - (total % 11);
    if (exp === 11) exp = 0;
    if (exp === 10) return [false, "CHECKSUM_FAILED"];
    return okRes(Number(s[8]) === exp);
  },
  it_piva_luhn(val) {
    let s = val.toUpperCase();
    if (s.startsWith("IT")) s = s.slice(2);
    if (!/^\d{11}$/.test(s)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const office = Number(s.slice(7, 10));
    const validOffice = (office >= 1 && office <= 100) || [120, 121, 888, 999].includes(office);
    return okRes(luhnValid(s) && Number(s.slice(0, 7)) !== 0 && validOffice);
  },
  es_nif_cif(val) {
    let s = val.toUpperCase();
    if (s.startsWith("ES")) s = s.slice(2);
    if (!/^[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]$/.test(s)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const [first, mid, ctrl] = [s[0], s.slice(1, 8), s[8]];
    const sumEven = Number(mid[1]) + Number(mid[3]) + Number(mid[5]);
    let sumOdd = 0;
    for (const i of [0, 2, 4, 6]) {
      const dbl = Number(mid[i]) * 2;
      sumOdd += Math.floor(dbl / 10) + (dbl % 10);
    }
    const unit = (sumEven + sumOdd) % 10;
    const cd = unit === 0 ? 0 : 10 - unit;
    const cl = "JABCDEFGHI"[cd];
    if ("NPQRSW".includes(first) || mid.slice(0, 2) === "00") return okRes(ctrl === cl);
    return okRes(ctrl === String(cd));
  },
  pt_nipc_mod11(val) {
    let s = val.toUpperCase();
    if (s.startsWith("PT")) s = s.slice(2);
    if (!/^\d{9}$/.test(s)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const w = [9, 8, 7, 6, 5, 4, 3, 2];
    let total = 0;
    for (let i = 0; i < 8; i += 1) total += Number(s[i]) * w[i];
    const rem = total % 11;
    return okRes(Number(s[8]) === (rem <= 1 ? 0 : 11 - rem));
  },
  se_orgnr_luhn(val) {
    let s = val.toUpperCase();
    if (s.startsWith("SE")) s = s.slice(2);
    if (s.length === 12) {
      if (!/^\d{12}$/.test(s) || s.slice(10, 12) === "00") return [false, "CHECKSUM_FORMAT_FAILED"];
      s = s.slice(0, 10);
    }
    if (!/^\d{10}$/.test(s)) return [false, "CHECKSUM_FORMAT_FAILED"];
    if (!"12356789".includes(s[0]) || Number(s.slice(2, 4)) < 20) return [false, "CHECKSUM_FAILED"];
    return okRes(luhnValid(s));
  },
  no_orgnr_mod11(val) {
    if (!/^\d{9}$/.test(val)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const w = [3, 2, 7, 6, 5, 4, 3, 2];
    let total = 0;
    for (let i = 0; i < 8; i += 1) total += Number(val[i]) * w[i];
    const rem = total % 11;
    if (rem === 1) return [false, "CHECKSUM_FAILED"];
    return okRes(Number(val[8]) === (rem === 0 ? 0 : 11 - rem));
  },
  dk_cvr_mod11(val) {
    let s = val.toUpperCase();
    if (s.startsWith("DK")) s = s.slice(2);
    if (!/^\d{8}$/.test(s)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const w = [2, 7, 6, 5, 4, 3, 2, 1];
    let total = 0;
    for (let i = 0; i < 8; i += 1) total += Number(s[i]) * w[i];
    return okRes(total % 11 === 0);
  },
  fi_ytunnus_mod11(val) {
    let s = val.toUpperCase();
    if (s.startsWith("FI")) s = s.slice(2);
    if (!/^\d{8}$/.test(s)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const w = [7, 9, 10, 5, 8, 4, 2];
    let total = 0;
    for (let i = 0; i < 7; i += 1) total += Number(s[i]) * w[i];
    const rem = total % 11;
    if (rem === 1) return [false, "CHECKSUM_FAILED"];
    return okRes(Number(s[7]) === (rem === 0 ? 0 : 11 - rem));
  },
  pl_nip_mod11(val) {
    let s = val.toUpperCase();
    if (s.startsWith("PL")) s = s.slice(2);
    if (!/^\d{10}$/.test(s)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const w = [6, 5, 7, 2, 3, 4, 5, 6, 7];
    let total = 0;
    for (let i = 0; i < 9; i += 1) total += Number(s[i]) * w[i];
    const exp = total % 11;
    if (exp === 10) return [false, "CHECKSUM_FAILED"];
    return okRes(Number(s[9]) === exp);
  },
  gr_afm_mod11(val) {
    let s = val.toUpperCase();
    if (s.startsWith("EL")) s = s.slice(2);
    if (!/^\d{9}$/.test(s)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const w = [256, 128, 64, 32, 16, 8, 4, 2];
    let total = 0;
    for (let i = 0; i < 8; i += 1) total += Number(s[i]) * w[i];
    return okRes(Number(s[8]) === (total % 11) % 10);
  },
  hr_oib_iso7064(val) {
    let s = val.toUpperCase();
    if (s.startsWith("HR")) s = s.slice(2);
    if (!/^\d{11}$/.test(s)) return [false, "CHECKSUM_FORMAT_FAILED"];
    return okRes(iso7064Mod1110(s.slice(0, 10), s[10]));
  },
  br_cnpj_mod11(val) {
    const s = val.toUpperCase();
    if (!/^[0-9A-Z]{12}\d{2}$/.test(s)) return [false, "CHECKSUM_FORMAT_FAILED"];
    if (new Set(s).size === 1) return [false, "CHECKSUM_FAILED"];
    const calc = (base, weights) => {
      let total = 0;
      for (let i = 0; i < weights.length; i += 1) total += (base.charCodeAt(i) - 48) * weights[i];
      const rem = total % 11;
      return rem < 2 ? 0 : 11 - rem;
    };
    const dv1 = calc(s.slice(0, 12), [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]);
    const dv2 = calc(s.slice(0, 12) + dv1, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]);
    return okRes(s.slice(12) === `${dv1}${dv2}`);
  },
  cl_rut_mod11(val) {
    const s = val.toUpperCase();
    if (!/^\d{7,8}[0-9K]$/.test(s)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const body = s.slice(0, -1);
    const dv = s.slice(-1);
    let total = 0;
    let mult = 2;
    for (let i = body.length - 1; i >= 0; i -= 1) {
      total += Number(body[i]) * mult;
      mult = mult === 7 ? 2 : mult + 1;
    }
    const calc = 11 - (total % 11);
    const exp = calc === 11 ? "0" : calc === 10 ? "K" : String(calc);
    return okRes(dv === exp);
  },
  ar_cuit_mod11(val) {
    if (!/^\d{11}$/.test(val)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const w = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2];
    let total = 0;
    for (let i = 0; i < 10; i += 1) total += Number(val[i]) * w[i];
    const rem = total % 11;
    if (rem === 1) return [false, "CHECKSUM_FAILED"];
    return okRes(Number(val[10]) === (rem === 0 ? 0 : 11 - rem));
  },
  ru_inn_mod11(val) {
    if (!/^\d{10}$/.test(val)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const w = [2, 4, 10, 3, 5, 9, 4, 6, 8];
    let total = 0;
    for (let i = 0; i < 9; i += 1) total += Number(val[i]) * w[i];
    return okRes(Number(val[9]) === (total % 11) % 10);
  },
  th_tin_mod11(val) {
    if (!/^\d{13}$/.test(val)) return [false, "CHECKSUM_FORMAT_FAILED"];
    let total = 0;
    for (let i = 0; i < 12; i += 1) total += Number(val[i]) * (13 - i);
    return okRes(Number(val[12]) === (11 - (total % 11)) % 10);
  },
  pe_ruc_mod11(val) {
    if (!/^(?:10|15|17|20)\d{9}$/.test(val)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const w = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2];
    let total = 0;
    for (let i = 0; i < 10; i += 1) total += Number(val[i]) * w[i];
    const diff = 11 - (total % 11);
    const exp = diff === 11 ? 0 : diff === 10 ? 1 : diff;
    return okRes(Number(val[10]) === exp);
  },
  co_nit_mod11(val) {
    const s = val.replace(/\D+/g, "");
    if (!/^\d{10}$/.test(s)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const w = [3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71];
    let total = 0;
    for (let i = 0; i < s.length - 1; i += 1) total += Number(s[s.length - 2 - i]) * w[i];
    const rem = total % 11;
    const exp = rem <= 1 ? rem : 11 - rem;
    return okRes(Number(s[s.length - 1]) === exp);
  },
  tr_vkn_mod10(val) {
    if (!/^\d{10}$/.test(val)) return [false, "CHECKSUM_FORMAT_FAILED"];
    let total = 0;
    for (let i = 0; i < 9; i += 1) {
      const tmp = (Number(val[i]) + 9 - i) % 10;
      if (tmp !== 0) {
        const calc = (tmp * (1 << (9 - i))) % 9;
        total += calc === 0 ? 9 : calc;
      }
    }
    return okRes(Number(val[9]) === (10 - (total % 10)) % 10);
  },
  kz_bin_mod11(val) {
    if (!/^\d{12}$/.test(val)) return [false, "CHECKSUM_FORMAT_FAILED"];
    let t1 = 0;
    for (let i = 0; i < 11; i += 1) t1 += Number(val[i]) * (i + 1);
    const r1 = t1 % 11;
    let exp = r1;
    if (r1 === 10) {
      const w2 = [3, 4, 5, 6, 7, 8, 9, 10, 11, 1, 2];
      let t2 = 0;
      for (let i = 0; i < 11; i += 1) t2 += Number(val[i]) * w2[i];
      const r2 = t2 % 11;
      if (r2 === 10) return [false, "CHECKSUM_FAILED"];
      exp = r2;
    }
    return okRes(Number(val[11]) === exp);
  },
  is_kennitala_mod11(val) {
    if (!/^\d{10}$/.test(val)) return [false, "CHECKSUM_FORMAT_FAILED"];
    const dd = Number(val.slice(0, 2));
    const mm = Number(val.slice(2, 4));
    const century = val[9];
    if (dd < 41 || dd > 71 || mm < 1 || mm > 12 || !"089".includes(century)) {
      return [false, "CHECKSUM_FAILED"];
    }
    const w = [3, 2, 7, 6, 5, 4, 3, 2];
    let total = 0;
    for (let i = 0; i < 8; i += 1) total += Number(val[i]) * w[i];
    const rem = total % 11;
    if (rem === 1) return [false, "CHECKSUM_FAILED"];
    return okRes(Number(val[8]) === (rem === 0 ? 0 : 11 - rem));
  },
};

function runChecksum(alg, val) {
  if (alg === "none" || alg === "not_applicable") return [true, "VALID_FORMAT"];
  const fn = CHECKSUM_REGISTRY[alg];
  if (!fn) return [false, `UNKNOWN_CHECKSUM_ALGORITHM:${alg}`];
  return fn(val);
}

function loadBundle(jsonPath = DEFAULT_JSON) {
  const raw = JSON.parse(fs.readFileSync(jsonPath, "utf8"));
  return {
    jurisdictions: new Map(raw.jurisdictions.map((j) => [j.code, j])),
    identifiers: raw.corporate_identifiers,
    registries: new Map(raw.official_registries.map((r) => [r.registry_id, r])),
  };
}

function formatReg(r) {
  const transparency = {};
  for (const k of TRANSPARENCY_FIELDS) transparency[k] = r[k] ?? null;
  return {
    registry_id: r.registry_id,
    registry_name_en: r.registry_name_en,
    registry_scope: r.registry_scope,
    search_url: r.search_url ?? null,
    api_docs_url: r.api_docs_url ?? null,
    access_mode: r.access_mode,
    free_basic_search: Boolean(r.free_basic_search),
    transparency,
  };
}

function rankRegs(jCode, matchedRegId, regMap) {
  const out = [];
  const seen = new Set();
  if (matchedRegId && regMap.has(matchedRegId)) {
    out.push(formatReg(regMap.get(matchedRegId)));
    seen.add(matchedRegId);
  }
  const keys = [...regMap.keys()].sort();
  for (const k of keys) {
    const r = regMap.get(k);
    if (!seen.has(k) && r.jurisdiction_code === jCode) {
      out.push(formatReg(r));
      seen.add(k);
    }
  }
  return out;
}

export function validateIdentifier(jurisdictionCode, identifier = "", category = null, jsonPath = DEFAULT_JSON) {
  const jCode = String(jurisdictionCode ?? "").trim().toUpperCase();
  const raw = String(identifier ?? "").trim();
  const { jurisdictions, identifiers, registries } = loadBundle(jsonPath);
  const jur = jurisdictions.get(jCode);
  if (!jur) {
    return {
      valid: false, status: "unknown_jurisdiction", code: "UNKNOWN_JURISDICTION",
      jurisdiction_code: jCode, normalized_value: null, matched_identifier: null,
      w8bene_guidance: null, official_registries: [],
      message: `Unknown jurisdiction code: ${jCode}.`,
    };
  }
  const jurRows = identifiers.filter((r) => r.jurisdiction_code === jCode);
  const w8 = (m) => ({
    default_treatment: jur.w8bene_default_treatment,
    identifier_status: m ? m.w8bene_line9b_status : null,
    guidance: (m && m.w8bene_guidance) || jur.notes,
  });

  if (jurRows.length === 0) {
    return {
      valid: false, status: "jurisdiction_pending_research", code: "PENDING_RESEARCH",
      jurisdiction_code: jCode, normalized_value: null, matched_identifier: null,
      w8bene_guidance: w8(null), official_registries: rankRegs(jCode, null, registries),
      message: `${jur.name_en} (${jCode}) is listed in the ISO 3166 master table but marked pending_research in v1.0.0.`,
    };
  }

  if (jCode === "HK" && raw) {
    const compact = raw.replace(/\s+/g, "").toUpperCase();
    if (/^\d{7}$/.test(compact) && (!category || category === "tax_id_tin" || category === "unified_id")) {
      const legacy = jurRows.find((r) => r.identifier_id === "HK-CR-LEGACY") ?? null;
      return {
        valid: false, status: "wrong_identifier_category", code: "HK_LEGACY_CR_NOT_TIN",
        jurisdiction_code: jCode, normalized_value: compact,
        matched_identifier: legacy ? legacy.identifier_id : null,
        w8bene_guidance: w8(legacy),
        official_registries: rankRegs(jCode, legacy?.verification_registry_id ?? null, registries),
        message: "Rejected as TIN/UBI: 7-digit number matches a legacy Hong Kong Companies Registry Number (CR No., discontinued 2023-12-26 at 3352767), NOT an 8-digit BRN/UBI.",
      };
    }
    if (/^F\d{7}$/.test(compact) && (!category || category === "tax_id_tin" || category === "unified_id")) {
      const nonhk = jurRows.find((r) => r.identifier_id === "HK-CR-NONHK") ?? null;
      return {
        valid: false, status: "wrong_identifier_category", code: "HK_NON_HK_CR_NOT_TIN",
        jurisdiction_code: jCode, normalized_value: compact,
        matched_identifier: nonhk ? nonhk.identifier_id : null,
        w8bene_guidance: w8(nonhk),
        official_registries: rankRegs(jCode, nonhk?.verification_registry_id ?? null, registries),
        message: "Rejected as TIN/UBI: 'F' + 7 digits is a Registered Non-Hong Kong Company CR No., NOT an 8-digit BRN/UBI.",
      };
    }
  }

  const catRank = { unified_id: 0, tax_id_tin: 1, company_registration_number: 2, vat_gst: 3 };
  const stRank = { active: 0, phased_transition: 1, not_issued: 2, legacy_discontinued: 3 };
  const candidates = (category ? jurRows.filter((r) => r.identifier_category === category) : jurRows)
    .slice()
    .sort((a, b) => (stRank[a.status] ?? 9) - (stRank[b.status] ?? 9) || (catRank[a.identifier_category] ?? 9) - (catRank[b.identifier_category] ?? 9) || a.identifier_id.localeCompare(b.identifier_id));

  if (candidates.length === 0) {
    return {
      valid: false, status: "unsupported_category", code: "UNSUPPORTED_CATEGORY",
      jurisdiction_code: jCode, normalized_value: null, matched_identifier: null,
      w8bene_guidance: w8(null), official_registries: rankRegs(jCode, null, registries),
      message: `No identifier specification for category '${category}' in ${jCode}.`,
    };
  }

  if (!raw) {
    const exempt = candidates.find((r) => r.status === "not_issued");
    if (exempt) {
      return {
        valid: true, status: "not_legally_required", code: "TIN_NOT_LEGALLY_REQUIRED",
        jurisdiction_code: jCode, normalized_value: null, matched_identifier: exempt.identifier_id,
        w8bene_guidance: w8(exempt),
        official_registries: rankRegs(jCode, exempt.verification_registry_id, registries),
        message: `${jur.name_en} typically does not issue a corporate income tax TIN for standard entities. Consult W-8BEN-E Line 9c instructions.`,
      };
    }
    return {
      valid: false, status: "invalid", code: "EMPTY_INPUT",
      jurisdiction_code: jCode, normalized_value: null, matched_identifier: null,
      w8bene_guidance: w8(candidates[0]),
      official_registries: rankRegs(jCode, candidates[0].verification_registry_id, registries),
      message: `Enter an identifier to validate against ${jur.name_en} (${jCode}) rules.`,
    };
  }

  let checksumFailure = null;
  for (const row of candidates) {
    if (row.status === "not_issued" || !row.regex_pattern) continue;
    const norm = normalizeValue(raw, row.input_normalization);
    const re = new RegExp(`^(?:${row.regex_pattern})$`);
    if (re.test(norm)) {
      const [ok, cCode] = runChecksum(row.checksum_algorithm, norm);
      if (ok) {
        const stripped = row.input_normalization === "strip_hk_branch_suffix" && raw.replace(/\s+/g, "").toUpperCase() !== norm;
        const codeOut = stripped ? "VALID_NORMALIZED" : cCode;
        if (row.status === "legacy_discontinued") {
          return {
            valid: true, status: "valid_legacy", code: codeOut,
            jurisdiction_code: jCode, normalized_value: norm, matched_identifier: row.identifier_id,
            w8bene_guidance: w8(row),
            official_registries: rankRegs(jCode, row.verification_registry_id, registries),
            message: `Matches discontinued legacy identifier ${row.official_name_en} (${row.identifier_id}). Do not use in place of current identifier.`,
          };
        }
        if (row.w8bene_line9b_status === "do_not_use_not_ftin" && category === "tax_id_tin") {
          return {
            valid: false, status: "wrong_identifier_category", code: "NOT_A_FOREIGN_TIN",
            jurisdiction_code: jCode, normalized_value: norm, matched_identifier: row.identifier_id,
            w8bene_guidance: w8(row),
            official_registries: rankRegs(jCode, row.verification_registry_id, registries),
            message: `${row.official_name_en} is NOT a Foreign TIN for W-8BEN-E Line 9b.`,
          };
        }
        return {
          valid: true, status: "valid", code: codeOut,
          jurisdiction_code: jCode, normalized_value: norm, matched_identifier: row.identifier_id,
          w8bene_guidance: w8(row),
          official_registries: rankRegs(jCode, row.verification_registry_id, registries),
          message: `Valid ${row.official_name_en} (${row.identifier_id}).${stripped ? ` Branch suffix stripped to '${norm}'.` : ""}`,
        };
      }
      if (!checksumFailure) {
        checksumFailure = {
          valid: false, status: "invalid", code: cCode,
          jurisdiction_code: jCode, normalized_value: norm, matched_identifier: row.identifier_id,
          w8bene_guidance: w8(row),
          official_registries: rankRegs(jCode, row.verification_registry_id, registries),
          message: `Format matches ${row.official_name_en} (${row.identifier_id}), but checksum verification (${row.checksum_algorithm}) failed.`,
        };
      }
    }
  }

  if (checksumFailure) return checksumFailure;
  const primary = candidates[0];
  return {
    valid: false, status: "invalid", code: "INVALID_FORMAT",
    jurisdiction_code: jCode, normalized_value: null, matched_identifier: null,
    w8bene_guidance: w8(primary),
    official_registries: rankRegs(jCode, primary.verification_registry_id, registries),
    message: `Does not match any supported identifier pattern for ${jur.name_en} (${jCode}).`,
  };
}

// CLI entry point
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const args = process.argv.slice(2);
  let jur = "";
  let id = "";
  let cat = null;
  for (let i = 0; i < args.length; i += 1) {
    if (args[i] === "--jurisdiction" && args[i + 1]) jur = args[++i];
    else if (args[i] === "--id" && args[i + 1] !== undefined) id = args[++i];
    else if (args[i] === "--category" && args[i + 1]) cat = args[++i];
  }
  if (!jur) {
    console.error("Usage: node examples/validate_identifier.mjs --jurisdiction HK --id 12345678 [--category tax_id_tin]");
    process.exit(2);
  }
  const res = validateIdentifier(jur, id, cat);
  console.log(JSON.stringify(res, null, 2));
  process.exit(res.valid ? 0 : 1);
}
