#!/usr/bin/env python3
"""Zero-dependency validator for global corporate registration numbers, TINs, and VAT/GST IDs.

Reads compiled dist/corporate_identifiers.sqlite (with fallback to dist/corporate_identifiers_full.json
or raw data/*.json) and validates (jurisdiction_code, identifier[, category]) against regex patterns
and verified statutory checksum algorithms, returning W-8BEN-E guidance and official registry links.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "dist" / "corporate_identifiers.sqlite"
DEFAULT_JSON = ROOT / "dist" / "corporate_identifiers_full.json"
DATA_DIR = ROOT / "data"

USCC_CHARS = "0123456789ABCDEFGHJKLMNPQRTUWXY"
USCC_WEIGHTS = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)
GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

TRANSPARENCY_FIELDS = (
    "pub_legal_name",
    "pub_entity_status",
    "pub_incorporation_date",
    "pub_registered_address",
    "pub_directors",
    "pub_shareholders",
    "pub_ubo",
    "pub_financial_statements",
)


def normalize_value(raw: str, mode: str) -> str:
    s = str(raw or "").strip()
    if mode == "strip_whitespace_upper":
        return re.sub(r"\s+", "", s).upper()
    if mode == "strip_separators_upper":
        return re.sub(r"[\s.\-/]", "", s).upper()
    if mode == "digits_only":
        return re.sub(r"\D+", "", s)
    if mode == "strip_hk_branch_suffix":
        clean = re.sub(r"\s+", "", s).upper()
        if re.fullmatch(r"\d{8}-?\d{3}", clean):
            return clean[:8]
        return clean
    if mode == "exact_upper":
        return s.upper()
    return s


def _luhn_valid(digits: str) -> bool:
    if not digits.isdigit() or not digits:
        return False
    total = 0
    alt = False
    for ch in reversed(digits):
        n = int(ch)
        if alt:
            n *= 2
            if n > 9:
                n -= 9
        total += n
        alt = not alt
    return total % 10 == 0


def chk_hk_brn_ubi(val: str) -> tuple[bool, str]:
    clean = re.sub(r"\s+", "", val).upper()
    if re.fullmatch(r"\d{8}", clean):
        return True, "VALID_HK_BRN_UBI"
    if re.fullmatch(r"\d{7}", clean):
        return False, "HK_LEGACY_CR_NOT_TIN"
    if re.fullmatch(r"F\d{7}", clean):
        return False, "HK_NON_HK_CR_NOT_TIN"
    return False, "CHECKSUM_FORMAT_FAILED"


def chk_cn_uscc_mod31(val: str) -> tuple[bool, str]:
    s = val.upper()
    if not re.fullmatch(r"[0-9A-HJ-NPQRTUWXY]{18}", s):
        return False, "CHECKSUM_FORMAT_FAILED"
    total = sum(USCC_CHARS.index(s[i]) * USCC_WEIGHTS[i] for i in range(17))
    expected = USCC_CHARS[(31 - (total % 31)) % 31]
    return (s[17] == expected, "VALID_CHECKSUM" if s[17] == expected else "CHECKSUM_FAILED")


def chk_tw_ubn_mod5(val: str) -> tuple[bool, str]:
    """Taiwan MOF 2023-revised UBN check (divisor 5, compatible with legacy divisor 10)."""
    if not re.fullmatch(r"\d{8}", val):
        return False, "CHECKSUM_FORMAT_FAILED"
    weights = (1, 2, 1, 2, 1, 2, 4, 1)
    total = 0
    for i, (ch, w) in enumerate(zip(val, weights)):
        prod = int(ch) * w
        total += (prod // 10) + (prod % 10)
    if total % 5 == 0:
        return True, "VALID_CHECKSUM"
    if val[6] == "7" and (total + 1) % 5 == 0:
        return True, "VALID_CHECKSUM"
    return False, "CHECKSUM_FAILED"


def chk_jp_houjin_mod9(val: str) -> tuple[bool, str]:
    if not re.fullmatch(r"[1-9]\d{12}", val):
        return False, "CHECKSUM_FORMAT_FAILED"
    base = val[1:]
    total = 0
    for pos_from_right, ch in enumerate(reversed(base), start=1):
        d = int(ch)
        total += d if (pos_from_right % 2 == 1) else d * 2
    expected = 9 - (total % 9)
    return (int(val[0]) == expected, "VALID_CHECKSUM" if int(val[0]) == expected else "CHECKSUM_FAILED")


def chk_kr_brn_mod10(val: str) -> tuple[bool, str]:
    if not re.fullmatch(r"\d{10}", val):
        return False, "CHECKSUM_FORMAT_FAILED"
    weights = (1, 3, 7, 1, 3, 7, 1, 3, 5)
    digits = [int(c) for c in val]
    total = sum(d * w for d, w in zip(digits[:9], weights))
    total += (digits[8] * 5) // 10
    expected = (10 - (total % 10)) % 10
    return (digits[9] == expected, "VALID_CHECKSUM" if digits[9] == expected else "CHECKSUM_FAILED")


def chk_au_abn_mod89(val: str) -> tuple[bool, str]:
    if not re.fullmatch(r"\d{11}", val):
        return False, "CHECKSUM_FORMAT_FAILED"
    weights = (10, 1, 3, 5, 7, 9, 11, 13, 15, 17, 19)
    total = sum((int(val[i]) - (1 if i == 0 else 0)) * weights[i] for i in range(11))
    ok = (total % 89 == 0)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_au_acn_mod10(val: str) -> tuple[bool, str]:
    if not re.fullmatch(r"\d{9}", val):
        return False, "CHECKSUM_FORMAT_FAILED"
    weights = (8, 7, 6, 5, 4, 3, 2, 1)
    total = sum(int(val[i]) * weights[i] for i in range(8))
    expected = (10 - (total % 10)) % 10
    ok = (int(val[8]) == expected)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_nz_ird_mod11(val: str) -> tuple[bool, str]:
    if not re.fullmatch(r"\d{8,9}", val):
        return False, "CHECKSUM_FORMAT_FAILED"
    num = int(val)
    if not (10_000_000 <= num <= 150_000_000):
        return False, "CHECKSUM_RANGE_FAILED"
    base = val[:-1].zfill(8)
    check = int(val[-1])
    for weights in ((3, 2, 7, 6, 5, 4, 3, 2), (7, 4, 3, 2, 5, 2, 7, 6)):
        rem = sum(int(d) * w for d, w in zip(base, weights)) % 11
        calc = 0 if rem == 0 else 11 - rem
        if calc < 10:
            ok = (calc == check)
            return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")
    return False, "CHECKSUM_FAILED"


def chk_in_gstin_mod36(val: str) -> tuple[bool, str]:
    s = val.upper()
    if not re.fullmatch(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]", s):
        return False, "CHECKSUM_FORMAT_FAILED"
    factor = 1
    total = 0
    for ch in s[:14]:
        cp = GSTIN_CHARS.index(ch)
        addend = factor * cp
        factor = 2 if factor == 1 else 1
        total += (addend // 36) + (addend % 36)
    expected = GSTIN_CHARS[(36 - (total % 36)) % 36]
    ok = (s[14] == expected)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_ca_bn_luhn(val: str) -> tuple[bool, str]:
    s = val.upper()
    m = re.fullmatch(r"(\d{9})(?:[A-Z]{2}\d{4})?", s)
    if not m:
        return False, "CHECKSUM_FORMAT_FAILED"
    ok = _luhn_valid(m.group(1))
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_gb_vat_mod97(val: str) -> tuple[bool, str]:
    s = val.upper()
    if s.startswith("GB"):
        s = s[2:]
    if not re.fullmatch(r"\d{9}(?:\d{3})?", s):
        return False, "CHECKSUM_FORMAT_FAILED"
    digits9 = s[:9]
    base7 = int(digits9[:7])
    if base7 < 100_000:
        return False, "CHECKSUM_RANGE_FAILED"
    weights = (8, 7, 6, 5, 4, 3, 2)
    weighted = sum(int(digits9[i]) * weights[i] for i in range(7))
    check = int(digits9[7:9])
    std_ok = ((weighted + check) % 97 == 0)
    alt_ok = (base7 >= 1_000_000) and ((weighted + check - 55) % 97 == 0)
    ok = std_ok or alt_ok
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def _iso7064_mod11_10(payload: str, check_char: str) -> bool:
    if not payload.isdigit() or not check_char.isdigit():
        return False
    product = 10
    for ch in payload:
        total = (int(ch) + product) % 10
        if total == 0:
            total = 10
        product = (total * 2) % 11
    expected = (11 - product) % 10
    return expected == int(check_char)


def chk_de_ustid_iso7064(val: str) -> tuple[bool, str]:
    s = val.upper()
    if s.startswith("DE"):
        s = s[2:]
    m = re.fullmatch(r"([1-9]\d{8})(?:-\d{5})?", s)
    if not m:
        return False, "CHECKSUM_FORMAT_FAILED"
    core = m.group(1)
    ok = _iso7064_mod11_10(core[:8], core[8])
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_fr_siren_luhn(val: str) -> tuple[bool, str]:
    if not re.fullmatch(r"(?:\d{9}|\d{14})", val):
        return False, "CHECKSUM_FORMAT_FAILED"
    if len(val) == 9:
        ok = _luhn_valid(val)
        return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")
    if not _luhn_valid(val[:9]):
        return False, "CHECKSUM_FAILED"
    if val.startswith("356000000") and val != "35600000000048":
        ok = (sum(int(c) for c in val) % 5 == 0)
    else:
        ok = _luhn_valid(val)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_fr_vat_mod97(val: str) -> tuple[bool, str]:
    s = val.upper()
    m = re.fullmatch(r"FR([0-9A-HJ-NP-Z]{2})(\d{9})", s)
    if not m:
        return False, "CHECKSUM_FORMAT_FAILED"
    key, siren = m.group(1), m.group(2)
    if not _luhn_valid(siren):
        return False, "CHECKSUM_FAILED"
    if key.isdigit():
        expected = (12 + 3 * (int(siren) % 97)) % 97
        ok = (int(key) == expected)
        return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")
    return True, "VALID_CHECKSUM"


def chk_nl_rsin_11proef(val: str) -> tuple[bool, str]:
    if not re.fullmatch(r"\d{9}", val):
        return False, "CHECKSUM_FORMAT_FAILED"
    weights = (9, 8, 7, 6, 5, 4, 3, 2, -1)
    total = sum(int(d) * w for d, w in zip(val, weights))
    ok = (total % 11 == 0) and (int(val) != 0)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_be_cbe_mod97(val: str) -> tuple[bool, str]:
    s = val.upper()
    if s.startswith("BE"):
        s = s[2:]
    if not re.fullmatch(r"[01]\d{9}", s):
        return False, "CHECKSUM_FORMAT_FAILED"
    expected = 97 - (int(s[:8]) % 97)
    ok = (int(s[8:10]) == expected)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_ch_uid_mod11(val: str) -> tuple[bool, str]:
    s = val.upper()
    if s.startswith("CHE"):
        s = s[3:]
    if not re.fullmatch(r"\d{9}", s):
        return False, "CHECKSUM_FORMAT_FAILED"
    weights = (5, 4, 3, 2, 7, 6, 5, 4)
    rem = sum(int(d) * w for d, w in zip(s[:8], weights)) % 11
    expected = 11 - rem
    if expected == 11:
        expected = 0
    if expected == 10:
        return False, "CHECKSUM_FAILED"
    ok = (int(s[8]) == expected)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_it_piva_luhn(val: str) -> tuple[bool, str]:
    s = val.upper()
    if s.startswith("IT"):
        s = s[2:]
    if not re.fullmatch(r"\d{11}", s):
        return False, "CHECKSUM_FORMAT_FAILED"
    office = int(s[7:10])
    valid_office = (1 <= office <= 100) or office in (120, 121, 888, 999)
    ok = _luhn_valid(s) and int(s[:7]) != 0 and valid_office
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_es_nif_cif(val: str) -> tuple[bool, str]:
    s = val.upper()
    if s.startswith("ES"):
        s = s[2:]
    if not re.fullmatch(r"[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]", s):
        return False, "CHECKSUM_FORMAT_FAILED"
    first, mid, ctrl = s[0], s[1:8], s[8]
    sum_even = sum(int(mid[i]) for i in (1, 3, 5))
    sum_odd = 0
    for i in (0, 2, 4, 6):
        dbl = int(mid[i]) * 2
        sum_odd += (dbl // 10) + (dbl % 10)
    unit = (sum_even + sum_odd) % 10
    cd = 0 if unit == 0 else 10 - unit
    cl = "JABCDEFGHI"[cd]
    if first in "NPQRSW" or mid[:2] == "00":
        ok = (ctrl == cl)
    else:
        ok = (ctrl == str(cd))
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_pt_nipc_mod11(val: str) -> tuple[bool, str]:
    s = val.upper()
    if s.startswith("PT"):
        s = s[2:]
    if not re.fullmatch(r"\d{9}", s):
        return False, "CHECKSUM_FORMAT_FAILED"
    weights = (9, 8, 7, 6, 5, 4, 3, 2)
    rem = sum(int(d) * w for d, w in zip(s[:8], weights)) % 11
    expected = 0 if rem in (0, 1) else 11 - rem
    ok = (int(s[8]) == expected)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_se_orgnr_luhn(val: str) -> tuple[bool, str]:
    s = val.upper()
    if s.startswith("SE"):
        s = s[2:]
    if len(s) == 12:
        if not s.isdigit() or s[10:12] == "00":
            return False, "CHECKSUM_FORMAT_FAILED"
        s = s[:10]
    if not re.fullmatch(r"\d{10}", s):
        return False, "CHECKSUM_FORMAT_FAILED"
    if s[0] not in "12356789" or int(s[2:4]) < 20:
        return False, "CHECKSUM_FAILED"
    ok = _luhn_valid(s)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_no_orgnr_mod11(val: str) -> tuple[bool, str]:
    if not re.fullmatch(r"\d{9}", val):
        return False, "CHECKSUM_FORMAT_FAILED"
    weights = (3, 2, 7, 6, 5, 4, 3, 2)
    rem = sum(int(d) * w for d, w in zip(val[:8], weights)) % 11
    if rem == 1:
        return False, "CHECKSUM_FAILED"
    expected = 0 if rem == 0 else 11 - rem
    ok = (int(val[8]) == expected)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_dk_cvr_mod11(val: str) -> tuple[bool, str]:
    s = val.upper()
    if s.startswith("DK"):
        s = s[2:]
    if not re.fullmatch(r"\d{8}", s):
        return False, "CHECKSUM_FORMAT_FAILED"
    weights = (2, 7, 6, 5, 4, 3, 2, 1)
    ok = sum(int(d) * w for d, w in zip(s, weights)) % 11 == 0
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_fi_ytunnus_mod11(val: str) -> tuple[bool, str]:
    s = val.upper()
    if s.startswith("FI"):
        s = s[2:]
    if not re.fullmatch(r"\d{8}", s):
        return False, "CHECKSUM_FORMAT_FAILED"
    weights = (7, 9, 10, 5, 8, 4, 2)
    rem = sum(int(d) * w for d, w in zip(s[:7], weights)) % 11
    if rem == 1:
        return False, "CHECKSUM_FAILED"
    expected = 0 if rem == 0 else 11 - rem
    ok = (int(s[7]) == expected)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_pl_nip_mod11(val: str) -> tuple[bool, str]:
    s = val.upper()
    if s.startswith("PL"):
        s = s[2:]
    if not re.fullmatch(r"\d{10}", s):
        return False, "CHECKSUM_FORMAT_FAILED"
    weights = (6, 5, 7, 2, 3, 4, 5, 6, 7)
    expected = sum(int(d) * w for d, w in zip(s[:9], weights)) % 11
    if expected == 10:
        return False, "CHECKSUM_FAILED"
    ok = (int(s[9]) == expected)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_gr_afm_mod11(val: str) -> tuple[bool, str]:
    s = val.upper()
    if s.startswith("EL"):
        s = s[2:]
    if not re.fullmatch(r"\d{9}", s):
        return False, "CHECKSUM_FORMAT_FAILED"
    weights = (256, 128, 64, 32, 16, 8, 4, 2)
    expected = (sum(int(d) * w for d, w in zip(s[:8], weights)) % 11) % 10
    ok = (int(s[8]) == expected)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_hr_oib_iso7064(val: str) -> tuple[bool, str]:
    s = val.upper()
    if s.startswith("HR"):
        s = s[2:]
    if not re.fullmatch(r"\d{11}", s):
        return False, "CHECKSUM_FORMAT_FAILED"
    ok = _iso7064_mod11_10(s[:10], s[10])
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_br_cnpj_mod11(val: str) -> tuple[bool, str]:
    """Supports both legacy 14-digit numeric CNPJ and July 2026 alphanumeric CNPJ (ASCII - 48)."""
    s = val.upper()
    if not re.fullmatch(r"[0-9A-Z]{12}\d{2}", s):
        return False, "CHECKSUM_FORMAT_FAILED"
    if len(set(s)) == 1:
        return False, "CHECKSUM_FAILED"

    def _digit(base: str, weights: tuple[int, ...]) -> int:
        total = sum((ord(ch) - 48) * w for ch, w in zip(base, weights))
        rem = total % 11
        return 0 if rem < 2 else 11 - rem

    w1 = (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
    w2 = (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
    dv1 = _digit(s[:12], w1)
    dv2 = _digit(s[:12] + str(dv1), w2)
    ok = (s[12:] == f"{dv1}{dv2}")
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_cl_rut_mod11(val: str) -> tuple[bool, str]:
    s = val.upper()
    if not re.fullmatch(r"\d{7,8}[0-9K]", s):
        return False, "CHECKSUM_FORMAT_FAILED"
    body, dv = s[:-1], s[-1]
    total = 0
    mult = 2
    for ch in reversed(body):
        total += int(ch) * mult
        mult = 2 if mult == 7 else mult + 1
    calc = 11 - (total % 11)
    expected = "0" if calc == 11 else ("K" if calc == 10 else str(calc))
    ok = (dv == expected)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_ar_cuit_mod11(val: str) -> tuple[bool, str]:
    if not re.fullmatch(r"\d{11}", val):
        return False, "CHECKSUM_FORMAT_FAILED"
    weights = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
    rem = sum(int(d) * w for d, w in zip(val[:10], weights)) % 11
    if rem == 1:
        return False, "CHECKSUM_FAILED"
    expected = 0 if rem == 0 else 11 - rem
    ok = (int(val[10]) == expected)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_ru_inn_mod11(val: str) -> tuple[bool, str]:
    if not re.fullmatch(r"\d{10}", val):
        return False, "CHECKSUM_FORMAT_FAILED"
    weights = (2, 4, 10, 3, 5, 9, 4, 6, 8)
    expected = (sum(int(d) * w for d, w in zip(val[:9], weights)) % 11) % 10
    ok = (int(val[9]) == expected)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_th_tin_mod11(val: str) -> tuple[bool, str]:
    if not re.fullmatch(r"\d{13}", val):
        return False, "CHECKSUM_FORMAT_FAILED"
    total = sum(int(val[i]) * (13 - i) for i in range(12))
    expected = (11 - (total % 11)) % 10
    ok = (int(val[12]) == expected)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_pe_ruc_mod11(val: str) -> tuple[bool, str]:
    if not re.fullmatch(r"(?:10|15|17|20)\d{9}", val):
        return False, "CHECKSUM_FORMAT_FAILED"
    weights = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
    diff = 11 - (sum(int(d) * w for d, w in zip(val[:10], weights)) % 11)
    expected = 0 if diff == 11 else (1 if diff == 10 else diff)
    ok = (int(val[10]) == expected)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_co_nit_mod11(val: str) -> tuple[bool, str]:
    s = re.sub(r"\D+", "", val)
    if not re.fullmatch(r"\d{10}", s):
        return False, "CHECKSUM_FORMAT_FAILED"
    weights = (3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71)
    total = sum(int(ch) * weights[idx] for idx, ch in enumerate(reversed(s[:-1])))
    rem = total % 11
    expected = rem if rem in (0, 1) else 11 - rem
    ok = (int(s[-1]) == expected)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_tr_vkn_mod10(val: str) -> tuple[bool, str]:
    if not re.fullmatch(r"\d{10}", val):
        return False, "CHECKSUM_FORMAT_FAILED"
    total = 0
    for i in range(9):
        tmp = (int(val[i]) + 9 - i) % 10
        if tmp != 0:
            calc = (tmp * (1 << (9 - i))) % 9
            total += 9 if calc == 0 else calc
    expected = (10 - (total % 10)) % 10
    ok = (int(val[9]) == expected)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_kz_bin_mod11(val: str) -> tuple[bool, str]:
    if not re.fullmatch(r"\d{12}", val):
        return False, "CHECKSUM_FORMAT_FAILED"
    r1 = sum(int(val[i]) * (i + 1) for i in range(11)) % 11
    if r1 < 10:
        expected = r1
    else:
        w2 = (3, 4, 5, 6, 7, 8, 9, 10, 11, 1, 2)
        r2 = sum(int(val[i]) * w2[i] for i in range(11)) % 11
        if r2 == 10:
            return False, "CHECKSUM_FAILED"
        expected = r2
    ok = (int(val[11]) == expected)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


def chk_is_kennitala_mod11(val: str) -> tuple[bool, str]:
    if not re.fullmatch(r"\d{10}", val):
        return False, "CHECKSUM_FORMAT_FAILED"
    dd, mm, century = int(val[0:2]), int(val[2:4]), val[9]
    if not (41 <= dd <= 71 and 1 <= mm <= 12 and century in "089"):
        return False, "CHECKSUM_FAILED"
    weights = (3, 2, 7, 6, 5, 4, 3, 2)
    rem = sum(int(d) * w for d, w in zip(val[:8], weights)) % 11
    if rem == 1:
        return False, "CHECKSUM_FAILED"
    expected = 0 if rem == 0 else 11 - rem
    ok = (int(val[8]) == expected)
    return (ok, "VALID_CHECKSUM" if ok else "CHECKSUM_FAILED")


CHECKSUM_REGISTRY: dict[str, Callable[[str], tuple[bool, str]]] = {
    "hk_brn_ubi": chk_hk_brn_ubi,
    "cn_uscc_mod31": chk_cn_uscc_mod31,
    "tw_ubn_mod5": chk_tw_ubn_mod5,
    "jp_houjin_mod9": chk_jp_houjin_mod9,
    "kr_brn_mod10": chk_kr_brn_mod10,
    "au_abn_mod89": chk_au_abn_mod89,
    "au_acn_mod10": chk_au_acn_mod10,
    "nz_ird_mod11": chk_nz_ird_mod11,
    "in_gstin_mod36": chk_in_gstin_mod36,
    "ca_bn_luhn": chk_ca_bn_luhn,
    "gb_vat_mod97": chk_gb_vat_mod97,
    "de_ustid_iso7064": chk_de_ustid_iso7064,
    "fr_siren_luhn": chk_fr_siren_luhn,
    "fr_vat_mod97": chk_fr_vat_mod97,
    "nl_rsin_11proef": chk_nl_rsin_11proef,
    "be_cbe_mod97": chk_be_cbe_mod97,
    "ch_uid_mod11": chk_ch_uid_mod11,
    "it_piva_luhn": chk_it_piva_luhn,
    "es_nif_cif": chk_es_nif_cif,
    "pt_nipc_mod11": chk_pt_nipc_mod11,
    "se_orgnr_luhn": chk_se_orgnr_luhn,
    "no_orgnr_mod11": chk_no_orgnr_mod11,
    "dk_cvr_mod11": chk_dk_cvr_mod11,
    "fi_ytunnus_mod11": chk_fi_ytunnus_mod11,
    "pl_nip_mod11": chk_pl_nip_mod11,
    "gr_afm_mod11": chk_gr_afm_mod11,
    "hr_oib_iso7064": chk_hr_oib_iso7064,
    "br_cnpj_mod11": chk_br_cnpj_mod11,
    "cl_rut_mod11": chk_cl_rut_mod11,
    "ar_cuit_mod11": chk_ar_cuit_mod11,
    "ru_inn_mod11": chk_ru_inn_mod11,
    "th_tin_mod11": chk_th_tin_mod11,
    "pe_ruc_mod11": chk_pe_ruc_mod11,
    "co_nit_mod11": chk_co_nit_mod11,
    "tr_vkn_mod10": chk_tr_vkn_mod10,
    "kz_bin_mod11": chk_kz_bin_mod11,
    "is_kennitala_mod11": chk_is_kennitala_mod11,
}


def run_checksum(algorithm: str, normalized_value: str) -> tuple[bool, str]:
    if algorithm in ("none", "not_applicable"):
        return True, "VALID_FORMAT"
    fn = CHECKSUM_REGISTRY.get(algorithm)
    if fn is None:
        return False, f"UNKNOWN_CHECKSUM_ALGORITHM:{algorithm}"
    return fn(normalized_value)


def _load_bundle(db_path: Path | None = None) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], dict[str, dict[str, Any]]]:
    target_db = db_path or DEFAULT_DB
    if target_db.is_file():
        conn = sqlite3.connect(str(target_db))
        conn.row_factory = sqlite3.Row
        try:
            jurisdictions = {r["code"]: dict(r) for r in conn.execute("SELECT * FROM jurisdictions").fetchall()}
            identifiers = [dict(r) for r in conn.execute("SELECT * FROM corporate_identifiers").fetchall()]
            registries = {r["registry_id"]: dict(r) for r in conn.execute("SELECT * FROM official_registries").fetchall()}
        finally:
            conn.close()
        return jurisdictions, identifiers, registries

    if DEFAULT_JSON.is_file():
        bundle = json.loads(DEFAULT_JSON.read_text(encoding="utf-8"))
        return (
            {j["code"]: j for j in bundle["jurisdictions"]},
            bundle["corporate_identifiers"],
            {r["registry_id"]: r for r in bundle["official_registries"]},
        )

    jur_list = json.loads((DATA_DIR / "jurisdictions.json").read_text(encoding="utf-8"))
    identifiers = []
    for p in sorted((DATA_DIR / "identifiers").glob("*.json")):
        identifiers.extend(json.loads(p.read_text(encoding="utf-8")))
    reg_map: dict[str, dict[str, Any]] = {}
    for p in sorted((DATA_DIR / "registries").glob("*.json")):
        for r in json.loads(p.read_text(encoding="utf-8")):
            reg_map[r["registry_id"]] = r
    return ({j["code"]: j for j in jur_list}, identifiers, reg_map)


def _format_registry_summary(reg: dict[str, Any]) -> dict[str, Any]:
    return {
        "registry_id": reg["registry_id"],
        "registry_name_en": reg["registry_name_en"],
        "registry_scope": reg["registry_scope"],
        "search_url": reg.get("search_url"),
        "api_docs_url": reg.get("api_docs_url"),
        "access_mode": reg["access_mode"],
        "free_basic_search": bool(reg["free_basic_search"]),
        "transparency": {k: reg.get(k) for k in TRANSPARENCY_FIELDS},
    }


def _rank_registries(j_code: str, matched_reg_id: str | None, registries: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    ordered: list[dict[str, Any]] = []
    seen: set[str] = set()
    if matched_reg_id and matched_reg_id in registries:
        ordered.append(_format_registry_summary(registries[matched_reg_id]))
        seen.add(matched_reg_id)
    for rid, reg in sorted(registries.items()):
        if rid not in seen and reg["jurisdiction_code"] == j_code:
            ordered.append(_format_registry_summary(reg))
            seen.add(rid)
    return ordered


def _w8bene_payload(jur: dict[str, Any], matched: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "default_treatment": jur.get("w8bene_default_treatment"),
        "identifier_status": matched.get("w8bene_line9b_status") if matched else None,
        "guidance": (matched.get("w8bene_guidance") if matched else None) or jur.get("notes"),
    }


def _sort_candidates(rows: list[dict[str, Any]], category: str | None) -> list[dict[str, Any]]:
    cat_rank = {"unified_id": 0, "tax_id_tin": 1, "company_registration_number": 2, "vat_gst": 3}
    st_rank = {"active": 0, "phased_transition": 1, "not_issued": 2, "legacy_discontinued": 3}
    if category:
        rows = [r for r in rows if r["identifier_category"] == category]
    return sorted(rows, key=lambda r: (st_rank.get(r["status"], 9), cat_rank.get(r["identifier_category"], 9), r["identifier_id"]))


def validate_identifier(
    jurisdiction_code: str,
    identifier: str = "",
    category: str | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    j_code = str(jurisdiction_code or "").strip().upper()
    raw = str(identifier or "").strip()
    jurisdictions, identifiers, registries = _load_bundle(db_path)

    jur = jurisdictions.get(j_code)
    if not jur:
        return {
            "valid": False,
            "status": "unknown_jurisdiction",
            "code": "UNKNOWN_JURISDICTION",
            "jurisdiction_code": j_code,
            "normalized_value": None,
            "matched_identifier": None,
            "w8bene_guidance": None,
            "official_registries": [],
            "message": f"Unknown jurisdiction code: {j_code}.",
        }

    jur_rows = [r for r in identifiers if r["jurisdiction_code"] == j_code]
    if not jur_rows:
        return {
            "valid": False,
            "status": "jurisdiction_pending_research",
            "code": "PENDING_RESEARCH",
            "jurisdiction_code": j_code,
            "normalized_value": None,
            "matched_identifier": None,
            "w8bene_guidance": _w8bene_payload(jur, None),
            "official_registries": _rank_registries(j_code, None, registries),
            "message": f"{jur['name_en']} ({j_code}) is listed in the ISO 3166 master table but marked pending_research in v1.0.0.",
        }

    # Explicit Hong Kong CR-vs-BRN anti-confusion check
    if j_code == "HK" and raw:
        compact = re.sub(r"\s+", "", raw).upper()
        if re.fullmatch(r"\d{7}", compact) and category in (None, "tax_id_tin", "unified_id"):
            legacy_row = next((r for r in jur_rows if r["identifier_id"] == "HK-CR-LEGACY"), None)
            return {
                "valid": False,
                "status": "wrong_identifier_category",
                "code": "HK_LEGACY_CR_NOT_TIN",
                "jurisdiction_code": j_code,
                "normalized_value": compact,
                "matched_identifier": legacy_row["identifier_id"] if legacy_row else None,
                "w8bene_guidance": _w8bene_payload(jur, legacy_row),
                "official_registries": _rank_registries(j_code, legacy_row.get("verification_registry_id") if legacy_row else None, registries),
                "message": "Rejected as TIN/UBI: 7-digit number matches a legacy Hong Kong Companies Registry Number (CR No., discontinued 2023-12-26 at 3352767), NOT an 8-digit BRN/UBI.",
            }
        if re.fullmatch(r"F\d{7}", compact) and category in (None, "tax_id_tin", "unified_id"):
            nonhk_row = next((r for r in jur_rows if r["identifier_id"] == "HK-CR-NONHK"), None)
            return {
                "valid": False,
                "status": "wrong_identifier_category",
                "code": "HK_NON_HK_CR_NOT_TIN",
                "jurisdiction_code": j_code,
                "normalized_value": compact,
                "matched_identifier": nonhk_row["identifier_id"] if nonhk_row else None,
                "w8bene_guidance": _w8bene_payload(jur, nonhk_row),
                "official_registries": _rank_registries(j_code, nonhk_row.get("verification_registry_id") if nonhk_row else None, registries),
                "message": "Rejected as TIN/UBI: 'F' + 7 digits is a Registered Non-Hong Kong Company CR No., NOT an 8-digit BRN/UBI.",
            }

    candidates = _sort_candidates(jur_rows, category)
    if not candidates:
        return {
            "valid": False,
            "status": "unsupported_category",
            "code": "UNSUPPORTED_CATEGORY",
            "jurisdiction_code": j_code,
            "normalized_value": None,
            "matched_identifier": None,
            "w8bene_guidance": _w8bene_payload(jur, None),
            "official_registries": _rank_registries(j_code, None, registries),
            "message": f"No identifier specification for category '{category}' in {j_code}.",
        }

    # Handle empty input (check exempt/not_issued TIN jurisdictions)
    if not raw:
        exempt = next((r for r in candidates if r["status"] == "not_issued"), None)
        if exempt:
            return {
                "valid": True,
                "status": "not_legally_required",
                "code": "TIN_NOT_LEGALLY_REQUIRED",
                "jurisdiction_code": j_code,
                "normalized_value": None,
                "matched_identifier": exempt["identifier_id"],
                "w8bene_guidance": _w8bene_payload(jur, exempt),
                "official_registries": _rank_registries(j_code, exempt.get("verification_registry_id"), registries),
                "message": f"{jur['name_en']} typically does not issue a corporate income tax TIN for standard entities. Consult W-8BEN-E Line 9c instructions.",
            }
        return {
            "valid": False,
            "status": "invalid",
            "code": "EMPTY_INPUT",
            "jurisdiction_code": j_code,
            "normalized_value": None,
            "matched_identifier": None,
            "w8bene_guidance": _w8bene_payload(jur, candidates[0]),
            "official_registries": _rank_registries(j_code, candidates[0].get("verification_registry_id"), registries),
            "message": f"Enter an identifier to validate against {jur['name_en']} ({j_code}) rules.",
        }

    # Pass 1: try active / phased_transition specs first, then legacy_discontinued
    checksum_failure: dict[str, Any] | None = None
    for row in candidates:
        if row["status"] == "not_issued":
            continue
        norm = normalize_value(raw, row["input_normalization"])
        if not row["regex_pattern"]:
            continue
        if re.fullmatch(row["regex_pattern"], norm):
            ok, c_code = run_checksum(row["checksum_algorithm"], norm)
            if ok:
                stripped = (row["input_normalization"] == "strip_hk_branch_suffix" and re.sub(r"\s+", "", raw).upper() != norm)
                code_out = "VALID_NORMALIZED" if stripped else c_code
                if row["status"] == "legacy_discontinued":
                    status_out = "valid_legacy"
                    msg = f"Matches discontinued legacy identifier {row['official_name_en']} ({row['identifier_id']}). Do not use in place of current identifier."
                elif row["w8bene_line9b_status"] == "do_not_use_not_ftin" and category == "tax_id_tin":
                    return {
                        "valid": False,
                        "status": "wrong_identifier_category",
                        "code": "NOT_A_FOREIGN_TIN",
                        "jurisdiction_code": j_code,
                        "normalized_value": norm,
                        "matched_identifier": row["identifier_id"],
                        "w8bene_guidance": _w8bene_payload(jur, row),
                        "official_registries": _rank_registries(j_code, row.get("verification_registry_id"), registries),
                        "message": f"{row['official_name_en']} is NOT a Foreign TIN for W-8BEN-E Line 9b.",
                    }
                else:
                    status_out = "valid"
                    msg = f"Valid {row['official_name_en']} ({row['identifier_id']})." + (
                        f" Branch suffix stripped to '{norm}'." if stripped else ""
                    )
                return {
                    "valid": True,
                    "status": status_out,
                    "code": code_out,
                    "jurisdiction_code": j_code,
                    "normalized_value": norm,
                    "matched_identifier": row["identifier_id"],
                    "w8bene_guidance": _w8bene_payload(jur, row),
                    "official_registries": _rank_registries(j_code, row.get("verification_registry_id"), registries),
                    "message": msg,
                }
            if checksum_failure is None:
                checksum_failure = {
                    "valid": False,
                    "status": "invalid",
                    "code": c_code,
                    "jurisdiction_code": j_code,
                    "normalized_value": norm,
                    "matched_identifier": row["identifier_id"],
                    "w8bene_guidance": _w8bene_payload(jur, row),
                    "official_registries": _rank_registries(j_code, row.get("verification_registry_id"), registries),
                    "message": f"Format matches {row['official_name_en']} ({row['identifier_id']}), but checksum verification ({row['checksum_algorithm']}) failed.",
                }

    if checksum_failure is not None:
        return checksum_failure

    primary = candidates[0]
    return {
        "valid": False,
        "status": "invalid",
        "code": "INVALID_FORMAT",
        "jurisdiction_code": j_code,
        "normalized_value": None,
        "matched_identifier": None,
        "w8bene_guidance": _w8bene_payload(jur, primary),
        "official_registries": _rank_registries(j_code, primary.get("verification_registry_id"), registries),
        "message": f"Does not match any supported identifier pattern for {jur['name_en']} ({j_code}).",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a corporate registration number, TIN, or VAT/GST ID.")
    parser.add_argument("--jurisdiction", required=True, help="ISO 3166-1 or sub-jurisdiction code (e.g. HK, DE, US-DE, AE-DIFC).")
    parser.add_argument("--id", dest="identifier", default="", help="Identifier string to validate (omit for Line 9c exempt check).")
    parser.add_argument("--category", default=None, choices=["company_registration_number", "tax_id_tin", "vat_gst", "unified_id"])
    parser.add_argument("--db", type=Path, default=None, help="Optional path to corporate_identifiers.sqlite.")
    parser.add_argument("--json", action="store_true", help="Output raw JSON (default).")
    args = parser.parse_args()

    result = validate_identifier(args.jurisdiction, args.identifier, args.category, args.db)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
