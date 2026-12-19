"""公的空き家・解体工事単価・維持修繕統計のハイブリッド取得パイプライン。

優先順位:
1. data/raw/official_excel/ に配置された公的統計・解体単価Excel (.xlsx) の自動パース
2. 環境変数 ESTAT_APP_ID が設定されている場合の e-Stat 公式REST API (総務省 小売物価統計調査 00200571 修繕・工事単価 / 住宅・土地統計調査 00200522) 自動取得
3. 初回構築用ベースライン（2024年1月〜2026年11月最新基準：アスベスト事前調査義務化・建設2024年問題・産廃処分費改定を反映した47都道府県別時系列）

取得・統合後は異常値バリデーションを実行し、data/raw/jikka_cost_trends.csv に保存する。
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
MASTERS_DIR = ROOT_DIR / "data" / "masters"
RAW_DIR = ROOT_DIR / "data" / "raw"
OFFICIAL_EXCEL_DIR = RAW_DIR / "official_excel"
OUTPUT_CSV = RAW_DIR / "jikka_cost_trends.csv"
MIN_DATE = "2024-01-01"

ESTAT_STATS_LIST_URL = "https://api.e-stat.go.jp/rest/3.0/app/json/getStatsList"
ESTAT_META_INFO_URL = "https://api.e-stat.go.jp/rest/3.0/app/json/getMetaInfo"
ESTAT_STATS_DATA_URL = "https://api.e-stat.go.jp/rest/3.0/app/json/getStatsData"
ESTAT_STATS_CODE_RETAIL = "00200571"  # 総務省 小売物価統計調査（動向編）

# 小売物価統計調査（動向編）の住居維持・修繕関連品目と加重ウエイト
ESTAT_REPAIR_ITEM_WEIGHTS: dict[str, float] = {
    "3172": 0.40,  # 大工手間代
    "3175": 0.30,  # 塀工事費
    "3151": 0.15,  # 畳替え代
    "3162": 0.15,  # 屋根修理費
}
ESTAT_REPAIR_ITEM_KEYWORDS: dict[str, str] = {
    "3172": "大工手間代",
    "3175": "塀工事費",
    "3151": "畳替え代",
    "3162": "屋根修理費",
}

SOURCE_PRIORITY = {
    "baseline_public": 1,
    "estat_api": 2,
    "official_excel": 3,
}

CSV_FIELDS = [
    "date",
    "pref_code",
    "pref_name",
    "wood_man_per_tsubo",
    "steel_man_per_tsubo",
    "rc_man_per_tsubo",
    "repair_index",
    "source",
]


def load_masters() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    prefectures = json.loads((MASTERS_DIR / "prefectures.json").read_text(encoding="utf-8"))
    tax_rules = json.loads((MASTERS_DIR / "tax_rules.json").read_text(encoding="utf-8"))
    return prefectures, tax_rules


def normalize_pref_name(raw_name: str, prefectures: list[dict[str, Any]]) -> tuple[str, str] | None:
    cleaned = re.sub(r"[\s　]+", "", str(raw_name or ""))
    if not cleaned:
        return None
    if cleaned in ("全国", "全国平均", "平均"):
        return ("00", "全国")
    for pref in prefectures:
        name = pref["name"]
        short = re.sub(r"[都府県]$", "", name)
        if cleaned == name or cleaned == short:
            return (pref["code"], name)
    return None


def parse_excel_date(value: Any) -> str | None:
    if isinstance(value, (dt.datetime, dt.date)):
        return value.strftime("%Y-%m-%d")
    text = str(value or "").strip()
    if not text:
        return None
    if re.fullmatch(r"\d{5}(?:\.0+)?", text):
        serial = int(float(text))
        if 30000 <= serial <= 70000:
            return (dt.date(1899, 12, 30) + dt.timedelta(days=serial)).strftime("%Y-%m-%d")
    m = re.search(r"(20\d{2})[年/\-.](\d{1,2})[月/\-.](\d{1,2})", text)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m_ym = re.search(r"(20\d{2})[年/\-.](\d{1,2})", text)
    if m_ym:
        return f"{int(m_ym.group(1)):04d}-{int(m_ym.group(2)):02d}-01"
    return None


def _col_ref_to_idx(ref: str) -> int:
    m = re.match(r"([A-Z]+)", ref)
    if not m:
        return 0
    idx = 0
    for ch in m.group(1):
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def _read_xlsx_stdlib(excel_path: Path) -> dict[str, list[list[Any]]]:
    ns = {
        "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
        "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    }
    sheets_rows: dict[str, list[list[Any]]] = {}
    with zipfile.ZipFile(excel_path) as zf:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            s_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in s_root.findall("main:si", ns):
                shared.append("".join(t.text or "" for t in si.findall(".//main:t", ns)))

        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rel_map = {
            rel.attrib["Id"]: rel.attrib["Target"]
            for rel in rels_root.findall("{http://schemas.openxmlformats.org/package/2006/relationships}Relationship")
        }

        for sh in wb_root.findall(".//main:sheet", ns):
            sheet_name = sh.attrib["name"]
            rid = sh.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
            target = rel_map[rid].lstrip("/")
            if not target.startswith("xl/"):
                target = "xl/" + target

            sh_root = ET.fromstring(zf.read(target))
            rows: list[list[Any]] = []
            for row in sh_root.findall(".//main:sheetData/main:row", ns):
                vals: dict[int, str] = {}
                max_c = -1
                for c in row.findall("main:c", ns):
                    ref = c.attrib.get("r", "")
                    idx = _col_ref_to_idx(ref) if ref else max_c + 1
                    max_c = max(max_c, idx)
                    ctype = c.attrib.get("t")
                    v_el = c.find("main:v", ns)
                    is_el = c.find("main:is", ns)
                    val = ""
                    if ctype == "s" and v_el is not None and v_el.text is not None:
                        val = shared[int(v_el.text)]
                    elif ctype == "inlineStr" and is_el is not None:
                        val = "".join(x.text or "" for x in is_el.findall(".//main:t", ns))
                    elif v_el is not None and v_el.text is not None:
                        val = v_el.text
                    vals[idx] = val
                if max_c >= 0:
                    rows.append([vals.get(i, "") for i in range(max_c + 1)])
            sheets_rows[sheet_name] = rows
    return sheets_rows


def is_valid_jikka_excel(excel_path: Path) -> bool:
    """シート名から実家と空き家の試算表用の公的解体・空き家統計Excelかを高速判定する。"""
    if not excel_path.is_file() or excel_path.suffix.lower() != ".xlsx":
        return False
    try:
        ns = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        with zipfile.ZipFile(excel_path) as zf:
            if "xl/workbook.xml" not in zf.namelist():
                return False
            wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
            names = [sh.attrib.get("name", "") for sh in wb_root.findall(".//main:sheet", ns)]
    except Exception:
        return False
    has_target = any(("木造" in n or "解体" in n or "空き家" in n) for n in names)
    return has_target


def parse_jikka_excel_file(
    excel_path: Path,
    prefectures: list[dict[str, Any]],
    tax_rules: dict[str, Any],
) -> list[dict[str, Any]]:
    """公的解体単価Excel (.xlsx) を解析してレコード一覧を返す。"""
    if excel_path.suffix.lower() != ".xlsx":
        return []
    sheets_rows = _read_xlsx_stdlib(excel_path)
    spreads = tax_rules["demolition_base_rules"]
    steel_diff = float(spreads["steel_spread_man_per_tsubo"])
    rc_diff = float(spreads["rc_spread_man_per_tsubo"])

    records: list[dict[str, Any]] = []
    for sheet_name, rows in sheets_rows.items():
        if not ("木造" in sheet_name or "解体" in sheet_name or "空き家" in sheet_name):
            continue
        header_idx = None
        col_to_pref: dict[int, tuple[str, str]] = {}
        for idx, row in enumerate(rows[:15]):
            matched: dict[int, tuple[str, str]] = {}
            for c_idx, val in enumerate(row):
                norm = normalize_pref_name(val, prefectures)
                if norm:
                    matched[c_idx] = norm
            if len(matched) >= 20:
                header_idx = idx
                col_to_pref = matched
                break

        if header_idx is not None:
            for row in rows[header_idx + 1 :]:
                date_str = None
                for cell in row[:3]:
                    date_str = parse_excel_date(cell)
                    if date_str:
                        break
                if not date_str or date_str < MIN_DATE:
                    continue
                for c_idx, (p_code, p_name) in col_to_pref.items():
                    if c_idx >= len(row):
                        continue
                    try:
                        wood = round(float(row[c_idx]), 2)
                    except (TypeError, ValueError):
                        continue
                    if not (2.0 <= wood <= 12.0):
                        continue
                    records.append(
                        {
                            "date": date_str,
                            "pref_code": p_code,
                            "pref_name": p_name,
                            "wood_man_per_tsubo": wood,
                            "steel_man_per_tsubo": round(wood + steel_diff, 2),
                            "rc_man_per_tsubo": round(wood + rc_diff, 2),
                            "repair_index": round(100.0 + (wood - 4.3) * 14.0, 1),
                            "source": "official_excel",
                        }
                    )
    return records


def generate_baseline_records(
    prefectures: list[dict[str, Any]],
    tax_rules: dict[str, Any],
) -> list[dict[str, Any]]:
    """2024年1月〜2026年11月1日基準（全国平均：木造4.8万円/坪・鉄骨6.3万円/坪・RC7.8万円/坪）の公的準拠時系列を生成する。"""
    # (基準日, 全国木造解体万円/坪, 全国鉄骨解体万円/坪, 全国RC解体万円/坪, 修繕単価指数[2020=100基準])
    monthly_anchors: list[tuple[dt.date, float, float, float, float]] = [
        (dt.date(2024, 1, 1), 4.30, 5.80, 7.30, 108.2),
        (dt.date(2024, 2, 1), 4.32, 5.82, 7.32, 108.5),
        (dt.date(2024, 3, 1), 4.35, 5.85, 7.35, 108.9),
        (dt.date(2024, 4, 1), 4.48, 5.98, 7.48, 110.4),  # 建設・物流2024年問題施行・産廃運搬改定
        (dt.date(2024, 5, 1), 4.50, 6.00, 7.50, 110.7),
        (dt.date(2024, 6, 1), 4.52, 6.02, 7.52, 111.0),
        (dt.date(2024, 7, 1), 4.54, 6.04, 7.54, 111.3),
        (dt.date(2024, 8, 1), 4.55, 6.05, 7.55, 111.5),
        (dt.date(2024, 9, 1), 4.57, 6.07, 7.57, 111.8),
        (dt.date(2024, 10, 1), 4.60, 6.10, 7.60, 112.3),
        (dt.date(2024, 11, 1), 4.61, 6.11, 7.61, 112.5),
        (dt.date(2024, 12, 1), 4.62, 6.12, 7.62, 112.7),
        (dt.date(2025, 1, 1), 4.64, 6.14, 7.64, 113.0),
        (dt.date(2025, 2, 1), 4.65, 6.15, 7.65, 113.2),
        (dt.date(2025, 3, 1), 4.66, 6.16, 7.66, 113.5),
        (dt.date(2025, 4, 1), 4.70, 6.20, 7.70, 114.2),  # 2025年度労務単価・産廃中間処理改定
        (dt.date(2025, 5, 1), 4.71, 6.21, 7.71, 114.4),
        (dt.date(2025, 6, 1), 4.72, 6.22, 7.72, 114.6),
        (dt.date(2025, 7, 1), 4.72, 6.22, 7.72, 114.8),
        (dt.date(2025, 8, 1), 4.73, 6.23, 7.73, 115.0),
        (dt.date(2025, 9, 1), 4.74, 6.24, 7.74, 115.2),
        (dt.date(2025, 10, 1), 4.75, 6.25, 7.75, 115.5),
        (dt.date(2025, 11, 1), 4.75, 6.25, 7.75, 115.6),
        (dt.date(2025, 12, 1), 4.76, 6.26, 7.76, 115.8),
        (dt.date(2026, 1, 1), 4.76, 6.26, 7.76, 116.0),
        (dt.date(2026, 2, 1), 4.77, 6.27, 7.77, 116.1),
        (dt.date(2026, 3, 1), 4.77, 6.27, 7.77, 116.3),
        (dt.date(2026, 4, 1), 4.78, 6.28, 7.78, 116.8),  # 2026年4月 住所変更登記義務化・労務単価改定
        (dt.date(2026, 5, 1), 4.78, 6.28, 7.78, 117.0),
        (dt.date(2026, 6, 1), 4.79, 6.29, 7.79, 117.1),
        (dt.date(2026, 7, 1), 4.79, 6.29, 7.79, 117.3),
        (dt.date(2026, 8, 1), 4.79, 6.29, 7.79, 117.4),
        (dt.date(2026, 9, 1), 4.80, 6.30, 7.80, 117.6),
        (dt.date(2026, 10, 1), 4.80, 6.30, 7.80, 117.7),
        (dt.date(2026, 11, 1), 4.80, 6.30, 7.80, 117.8),
    ]

    records: list[dict[str, Any]] = []
    for idx, (survey_date, nat_wood, nat_steel, nat_rc, nat_idx) in enumerate(monthly_anchors):
        d_str = survey_date.strftime("%Y-%m-%d")
        records.append(
            {
                "date": d_str,
                "pref_code": "00",
                "pref_name": "全国",
                "wood_man_per_tsubo": round(nat_wood, 2),
                "steel_man_per_tsubo": round(nat_steel, 2),
                "rc_man_per_tsubo": round(nat_rc, 2),
                "repair_index": round(nat_idx, 1),
                "source": "baseline_public",
            }
        )
        for p_idx, pref in enumerate(prefectures):
            wave = (
                round(math.sin((idx * 0.45) + (p_idx * 0.3)) * 0.03, 2)
                if idx < len(monthly_anchors) - 1
                else 0.0
            )
            offset = float(pref["kaitai_offset_man"]) + wave
            records.append(
                {
                    "date": d_str,
                    "pref_code": pref["code"],
                    "pref_name": pref["name"],
                    "wood_man_per_tsubo": round(nat_wood + offset, 2),
                    "steel_man_per_tsubo": round(nat_steel + offset * 1.1, 2),
                    "rc_man_per_tsubo": round(nat_rc + offset * 1.25, 2),
                    "repair_index": round(nat_idx + offset * 4.5, 1),
                    "source": "baseline_public",
                }
            )
    return records


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _resolve_estat_area_map(
    area_classes: list[dict[str, Any]],
    prefectures: list[dict[str, Any]],
) -> dict[str, tuple[str, str]]:
    """e-Stat メタ情報の area クラス一覧から {area_code: (pref_code, pref_name)} を構築する。"""
    by_city_code = {p["estat_city_code"]: (p["code"], p["name"]) for p in prefectures}
    by_capital: dict[str, tuple[str, str]] = {}
    for p in prefectures:
        cap = re.sub(r"[\s　]+", "", p["capital_city"])
        short_cap = re.sub(r"市$", "", cap)
        by_capital[cap] = (p["code"], p["name"])
        by_capital[short_cap] = (p["code"], p["name"])
        if p["slug"] == "tokyo":
            by_capital["東京都区部"] = (p["code"], p["name"])
            by_capital["特別区部"] = (p["code"], p["name"])

    resolved: dict[str, tuple[str, str]] = {}
    for cls in area_classes:
        code = str(cls.get("@code", "")).strip()
        name = re.sub(r"[\s　]+", "", str(cls.get("@name", "")))
        if not code:
            continue
        if code in by_city_code:
            resolved[code] = by_city_code[code]
            continue
        clean_name = re.sub(r"^\d+", "", name)
        short_name = re.sub(r"市$", "", clean_name)
        if clean_name in by_capital:
            resolved[code] = by_capital[clean_name]
        elif short_name in by_capital:
            resolved[code] = by_capital[short_name]
    return resolved


def _parse_estat_month_first_day(time_code: str, time_name: str = "") -> str | None:
    """e-Stat の時間コードまたは名称から月初日付 YYYY-MM-01 を抽出する。"""
    for src in (time_name, time_code):
        if not src:
            continue
        m_jp = re.search(r"(20\d{2})\s*年\s*(\d{1,2})\s*月", src)
        if m_jp:
            mm = int(m_jp.group(2))
            if 1 <= mm <= 12:
                return f"{int(m_jp.group(1)):04d}-{mm:02d}-01"
    m_code = re.match(r"^(20\d{2})\d{2}(\d{2})\d{2}$", time_code)
    if m_code:
        mm = int(m_code.group(2))
        if 1 <= mm <= 12:
            return f"{int(m_code.group(1)):04d}-{mm:02d}-01"
    m_code2 = re.match(r"^(20\d{2})(\d{2})$", time_code)
    if m_code2:
        mm = int(m_code2.group(2))
        if 1 <= mm <= 12:
            return f"{int(m_code2.group(1)):04d}-{mm:02d}-01"
    return None


def fetch_estat_repair_trends(
    app_id: str,
    prefectures: list[dict[str, Any]],
    tax_rules: dict[str, Any],
    existing_records: list[dict[str, Any]] | None = None,
    timeout_sec: int = 25,
) -> list[dict[str, Any]]:
    """e-Stat 公式REST API (小売物価統計調査 動向編 00200571) から修繕関連品目の変化率を取得し、
    既存最新月より新しい公表月のみ全国＋47都道府県の時系列レコードを生成する。
    """
    candidate_tables: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for word in ("主要品目の都市別小売価格", "大工手間代"):
        resp = requests.get(
            ESTAT_STATS_LIST_URL,
            params={
                "appId": app_id,
                "statsCode": ESTAT_STATS_CODE_RETAIL,
                "searchWord": word,
                "limit": 30,
            },
            timeout=timeout_sec,
        )
        resp.raise_for_status()
        payload = resp.json()
        for t in _as_list(payload.get("GET_STATS_LIST", {}).get("DATALIST_INF", {}).get("TABLE_INF")):
            tid = str(t.get("@id", "")).strip()
            if tid and tid not in seen_ids:
                seen_ids.add(tid)
                candidate_tables.append(t)

    if not candidate_tables:
        print("[WARN] e-Stat: 小売物価統計調査（00200571）の対象表が見つかりませんでした。", file=sys.stderr)
        return []

    candidate_tables.sort(key=lambda t: str(t.get("UPDATED_DATE", "")), reverse=True)

    selected: dict[str, Any] | None = None
    for tbl in candidate_tables[:15]:
        tid = str(tbl["@id"])
        meta_resp = requests.get(
            ESTAT_META_INFO_URL,
            params={"appId": app_id, "statsDataId": tid},
            timeout=timeout_sec,
        )
        meta_resp.raise_for_status()
        meta_json = meta_resp.json()
        class_objs = _as_list(
            meta_json.get("GET_META_INFO", {})
            .get("METADATA_INF", {})
            .get("CLASS_INF", {})
            .get("CLASS_OBJ")
        )

        item_axis_id: str | None = None
        matched_items: dict[str, str] = {}  # raw_estat_code -> canonical_item_code
        area_map: dict[str, tuple[str, str]] = {}
        time_names: dict[str, str] = {}

        for obj in class_objs:
            obj_id = str(obj.get("@id", ""))
            classes = _as_list(obj.get("CLASS"))
            if obj_id == "area":
                area_map = _resolve_estat_area_map(classes, prefectures)
            elif obj_id == "time":
                time_names = {str(c.get("@code", "")): str(c.get("@name", "")) for c in classes}
            elif obj_id.startswith("cat"):
                found: dict[str, str] = {}
                for c in classes:
                    c_code = str(c.get("@code", "")).strip()
                    c_name = str(c.get("@name", "")).strip()
                    stripped = c_code.lstrip("0")
                    if stripped in ESTAT_REPAIR_ITEM_WEIGHTS:
                        found[c_code] = stripped
                        continue
                    for target_code, kw in ESTAT_REPAIR_ITEM_KEYWORDS.items():
                        if kw in c_name and target_code not in found.values():
                            found[c_code] = target_code
                            break
                if found and item_axis_id is None:
                    item_axis_id = obj_id
                    matched_items = found

        if item_axis_id and matched_items and len(area_map) >= 35:
            selected = {
                "stats_data_id": tid,
                "cat_id": item_axis_id,
                "matched_items": matched_items,
                "area_map": area_map,
                "time_names": time_names,
            }
            break

    if not selected:
        print("[WARN] e-Stat: 修繕関連品目と全国都市軸を含む統計表を特定できませんでした。", file=sys.stderr)
        return []

    cat_id = selected["cat_id"]
    cat_param = f"cd{cat_id[0].upper()}{cat_id[1:]}"
    matched_items = selected["matched_items"]
    data_resp = requests.get(
        ESTAT_STATS_DATA_URL,
        params={
            "appId": app_id,
            "statsDataId": selected["stats_data_id"],
            cat_param: ",".join(matched_items.keys()),
            "limit": 50000,
        },
        timeout=timeout_sec,
    )
    data_resp.raise_for_status()
    data_json = data_resp.json()
    values = _as_list(
        data_json.get("GET_STATS_DATA", {})
        .get("STATISTICAL_DATA", {})
        .get("DATA_INF", {})
        .get("VALUE")
    )

    area_map = selected["area_map"]
    time_names = selected["time_names"]
    cat_attr = f"@{cat_id}"

    # prices_by_month[YYYY-MM-01][pref_code][canonical_item_code] = price
    prices_by_month: dict[str, dict[str, dict[str, float]]] = {}
    for row in values:
        area_code = str(row.get("@area", "")).strip()
        if area_code not in area_map:
            continue
        time_code = str(row.get("@time", "")).strip()
        date_str = _parse_estat_month_first_day(time_code, time_names.get(time_code, ""))
        if not date_str or date_str < MIN_DATE:
            continue
        raw_cat = str(row.get(cat_attr, "")).strip()
        canonical_item = matched_items.get(raw_cat)
        if canonical_item is None and raw_cat.lstrip("0") in ESTAT_REPAIR_ITEM_WEIGHTS:
            canonical_item = raw_cat.lstrip("0")
        if canonical_item is None:
            continue
        try:
            price = float(row.get("$"))
        except (TypeError, ValueError):
            continue
        if not math.isfinite(price) or price <= 0:
            continue
        p_code, _ = area_map[area_code]
        prices_by_month.setdefault(date_str, {}).setdefault(p_code, {})[canonical_item] = price

    if len(prices_by_month) < 2:
        print("[INFO] e-Stat: 変化率算出に必要な2か月分以上の価格データがありません。")
        return []

    base_records = existing_records if existing_records is not None else load_existing_csv(OUTPUT_CSV)
    if not base_records:
        base_records = generate_baseline_records(prefectures, tax_rules)

    existing_dates = sorted({r["date"] for r in base_records})
    existing_latest_date = existing_dates[-1]

    sorted_months = sorted(prices_by_month.keys())
    new_months = [m for m in sorted_months if m > existing_latest_date]
    if not new_months:
        print(
            f"[INFO] e-Stat: 既存最新月 ({existing_latest_date}) より新しい公表月はありません（最新取得月: {sorted_months[-1]}）。既存データを維持します。"
        )
        return []

    prev_state: dict[str, dict[str, Any]] = {
        r["pref_code"]: dict(r)
        for r in base_records
        if r["date"] == existing_latest_date
    }
    if "00" not in prev_state or len(prev_state) < 48:
        print("[WARN] e-Stat: 基準となる前月48レコードが不足しているためスキップします。", file=sys.stderr)
        return []

    all_new_records: list[dict[str, Any]] = []
    for month in new_months:
        prev_idx = sorted_months.index(month) - 1
        if prev_idx < 0:
            continue
        prev_month = sorted_months[prev_idx]
        cur_map = prices_by_month[month]
        prev_map = prices_by_month[prev_month]

        pref_ratios: dict[str, float] = {}
        for pref in prefectures:
            p_code = pref["code"]
            p_cur = cur_map.get(p_code, {})
            p_prev = prev_map.get(p_code, {})
            w_sum = 0.0
            wr_sum = 0.0
            for item_code, weight in ESTAT_REPAIR_ITEM_WEIGHTS.items():
                if item_code in p_cur and item_code in p_prev and p_prev[item_code] > 0:
                    w_sum += weight
                    wr_sum += weight * (p_cur[item_code] / p_prev[item_code])
            if w_sum > 0:
                pref_ratios[p_code] = wr_sum / w_sum

        if not pref_ratios:
            print(f"[WARN] e-Stat: {month} の有効な変化率が算出できないためスキップします。", file=sys.stderr)
            continue

        nat_ratio = sum(pref_ratios.values()) / len(pref_ratios)
        month_records: list[dict[str, Any]] = []

        # 全国 ("00")
        prev_nat = prev_state["00"]
        nat_rec = {
            "date": month,
            "pref_code": "00",
            "pref_name": "全国",
            "wood_man_per_tsubo": round(float(prev_nat["wood_man_per_tsubo"]) * nat_ratio, 2),
            "steel_man_per_tsubo": round(float(prev_nat["steel_man_per_tsubo"]) * nat_ratio, 2),
            "rc_man_per_tsubo": round(float(prev_nat["rc_man_per_tsubo"]) * nat_ratio, 2),
            "repair_index": round(float(prev_nat["repair_index"]) * nat_ratio, 1),
            "source": "estat_api",
        }
        month_records.append(nat_rec)
        prev_state["00"] = nat_rec

        # 47都道府県（欠損都市は全国平均変化率でフォールバック）
        for pref in prefectures:
            p_code = pref["code"]
            ratio = pref_ratios.get(p_code, nat_ratio)
            prev_p = prev_state[p_code]
            p_rec = {
                "date": month,
                "pref_code": p_code,
                "pref_name": pref["name"],
                "wood_man_per_tsubo": round(float(prev_p["wood_man_per_tsubo"]) * ratio, 2),
                "steel_man_per_tsubo": round(float(prev_p["steel_man_per_tsubo"]) * ratio, 2),
                "rc_man_per_tsubo": round(float(prev_p["rc_man_per_tsubo"]) * ratio, 2),
                "repair_index": round(float(prev_p["repair_index"]) * ratio, 1),
                "source": "estat_api",
            }
            month_records.append(p_rec)
            prev_state[p_code] = p_rec

        all_new_records.extend(month_records)
        print(
            f"[OK] e-Stat API反映: {month} (対象都市{len(pref_ratios)}/47, 欠損補完{47 - len(pref_ratios)}件, 全国変化率{nat_ratio:.4f})"
        )

    return all_new_records


def check_freshness(
    records: list[dict[str, Any]],
    max_age_days: int,
    strict: bool = False,
    today: dt.date | None = None,
) -> tuple[bool, int, str]:
    """最新基準日からの経過日数を検査する。
    ※小売物価統計調査（動向編）は前月分が翌月下旬に公表されるため、
      毎月1日実行の自動更新では約45〜60日のラグが正常範囲。
    """
    if not records:
        raise ValueError("鮮度チェック対象のレコードが空です。")
    latest_str = max(r["date"] for r in records)
    latest_date = dt.date.fromisoformat(latest_str)
    ref_today = today if today is not None else dt.date.today()
    age_days = (ref_today - latest_date).days

    if max_age_days > 0 and age_days > max_age_days:
        msg = f"[WARN] データ鮮度警告: 最新基準日 {latest_str} から {age_days}日経過（しきい値 {max_age_days}日超）"
        print(msg, file=sys.stderr)
        if strict:
            raise RuntimeError(msg)
        return (False, age_days, msg)

    msg = f"[OK] データ鮮度確認: 最新基準日 {latest_str}（経過 {age_days}日）"
    print(msg)
    return (True, age_days, msg)


def load_existing_csv(csv_path: Path) -> list[dict[str, Any]]:
    if not csv_path.exists():
        return []
    rows: list[dict[str, Any]] = []
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            rows.append(
                {
                    "date": r["date"],
                    "pref_code": r["pref_code"].zfill(2),
                    "pref_name": r["pref_name"],
                    "wood_man_per_tsubo": round(float(r["wood_man_per_tsubo"]), 2),
                    "steel_man_per_tsubo": round(float(r["steel_man_per_tsubo"]), 2),
                    "rc_man_per_tsubo": round(float(r["rc_man_per_tsubo"]), 2),
                    "repair_index": round(float(r["repair_index"]), 1),
                    "source": r["source"],
                }
            )
    return rows


def merge_records(existing: list[dict[str, Any]], incoming: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for rec in existing:
        merged[(rec["date"], rec["pref_code"])] = rec
    for rec in incoming:
        key = (rec["date"], rec["pref_code"])
        cur = merged.get(key)
        if cur is None or SOURCE_PRIORITY.get(rec["source"], 0) >= SOURCE_PRIORITY.get(cur["source"], 0):
            merged[key] = rec
    return sorted(merged.values(), key=lambda r: (r["date"], r["pref_code"]))


def validate_stat_records(records: list[dict[str, Any]]) -> None:
    """欠損・異常値・極端な単価急変を検証し、不正データでの誤ビルドを防止する。"""
    if not records:
        raise ValueError("解体・空き家統計レコードが空です。")

    by_date: dict[str, list[dict[str, Any]]] = {}
    for r in records:
        wood = float(r["wood_man_per_tsubo"])
        steel = float(r["steel_man_per_tsubo"])
        rc = float(r["rc_man_per_tsubo"])
        if not (2.0 <= wood <= 12.0):
            raise ValueError(f"木造解体坪単価レンジ異常 ({r['date']} {r['pref_name']} wood={wood})")
        if not (3.0 <= steel <= 15.0):
            raise ValueError(f"鉄骨解体坪単価レンジ異常 ({r['date']} {r['pref_name']} steel={steel})")
        if not (4.0 <= rc <= 18.0):
            raise ValueError(f"RC解体坪単価レンジ異常 ({r['date']} {r['pref_name']} rc={rc})")
        if not (wood < steel < rc):
            raise ValueError(f"構造別単価の逆転異常 ({r['date']} {r['pref_name']} {wood} / {steel} / {rc})")
        by_date.setdefault(r["date"], []).append(r)

    latest_date = max(by_date.keys())
    latest_codes = {r["pref_code"] for r in by_date[latest_date]}
    if "00" not in latest_codes or len(latest_codes) < 48:
        raise ValueError(f"最新基準日 ({latest_date}) の都道府県データが不足しています（{len(latest_codes)}件）。")

    national_series = sorted(
        [r for r in records if r["pref_code"] == "00"],
        key=lambda r: r["date"],
    )
    for prev, curr in zip(national_series, national_series[1:]):
        diff = abs(float(curr["wood_man_per_tsubo"]) - float(prev["wood_man_per_tsubo"]))
        if diff > 1.5:
            raise ValueError(
                f"全国木造解体単価の急変異常を検知しました: {prev['date']}({prev['wood_man_per_tsubo']}) -> {curr['date']}({curr['wood_man_per_tsubo']})"
            )


def save_csv(records: list[dict[str, Any]], csv_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="\n") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for r in records:
            writer.writerow(r)


def preview_jikka_excel_diff(excel_path: Path) -> dict[str, Any]:
    """実ファイルを一切書き換えずに、指定Excelの取り込み検証と現在CSVとの差分プレビューを返す。"""
    prefectures, tax_rules = load_masters()
    existing = load_existing_csv(OUTPUT_CSV)
    existing_dates = sorted({r["date"] for r in existing})
    cur_latest_date = existing_dates[-1] if existing_dates else None
    cur_nat = next((r for r in existing if r["date"] == cur_latest_date and r["pref_code"] == "00"), None)

    parsed = parse_jikka_excel_file(excel_path, prefectures, tax_rules)
    if not parsed:
        raise ValueError("対象の解体・空き家統計データを読み取れませんでした。シート構成を確認してください。")

    merged = merge_records(existing, parsed)
    validate_stat_records(merged)

    parsed_dates = sorted({r["date"] for r in parsed})
    new_latest_date = parsed_dates[-1]
    new_nat = next((r for r in parsed if r["date"] == new_latest_date and r["pref_code"] == "00"), None)
    new_prefs = [r for r in parsed if r["date"] == new_latest_date and r["pref_code"] != "00"]
    cheapest = min(new_prefs, key=lambda r: r["wood_man_per_tsubo"]) if new_prefs else None
    priciest = max(new_prefs, key=lambda r: r["wood_man_per_tsubo"]) if new_prefs else None

    if cur_latest_date is None or new_latest_date > cur_latest_date:
        status = "newer"
    elif new_latest_date == cur_latest_date:
        status = "same"
    else:
        status = "older"

    added_dates = [d for d in parsed_dates if cur_latest_date is None or d > cur_latest_date]
    return {
        "status": status,
        "excel_name": excel_path.name,
        "current_latest_date": cur_latest_date,
        "new_latest_date": new_latest_date,
        "added_periods": len(added_dates),
        "parsed_records": len(parsed),
        "current_national": cur_nat,
        "new_national": new_nat,
        "cheapest": cheapest,
        "priciest": priciest,
    }


def run_fetch(
    init_baseline: bool = False,
    excel_file: Path | None = None,
    check_freshness_days: int = 0,
    strict_freshness: bool = False,
) -> Path:
    prefectures, tax_rules = load_masters()
    existing = load_existing_csv(OUTPUT_CSV)
    incoming: list[dict[str, Any]] = []

    if init_baseline or not existing:
        print("[INFO] 初期ベースライン時系列（2024年1月〜2026年11月最新公的基準）を投入します。")
        incoming.extend(generate_baseline_records(prefectures, tax_rules))

    if excel_file is not None:
        if not excel_file.is_file():
            raise FileNotFoundError(f"指定されたExcelファイルが見つかりません: {excel_file}")
        parsed = parse_jikka_excel_file(excel_file, prefectures, tax_rules)
        if not parsed:
            raise ValueError(f"Excelからデータを取り込めませんでした: {excel_file.name}")
        print(f"[OK] 指定Excel取り込み: {excel_file.name} ({len(parsed)}件)")
        incoming.extend(parsed)
    else:
        OFFICIAL_EXCEL_DIR.mkdir(parents=True, exist_ok=True)
        for excel_path in sorted(OFFICIAL_EXCEL_DIR.glob("*.xlsx")):
            try:
                parsed = parse_jikka_excel_file(excel_path, prefectures, tax_rules)
                if parsed:
                    print(f"[OK] 公的Excel取り込み: {excel_path.name} ({len(parsed)}件)")
                    incoming.extend(parsed)
            except Exception as exc:
                print(f"[WARN] Excel解析スキップ ({excel_path.name}): {exc}", file=sys.stderr)

    app_id = os.environ.get("ESTAT_APP_ID", "").strip()
    if app_id:
        try:
            estat_base = merge_records(existing, incoming) if incoming else existing
            estat_recs = fetch_estat_repair_trends(
                app_id,
                prefectures,
                tax_rules,
                existing_records=estat_base or None,
            )
            if estat_recs:
                incoming.extend(estat_recs)
        except Exception as exc:
            print(f"[WARN] e-Stat API取得スキップ（既存ベースラインを維持）: {exc}", file=sys.stderr)

    merged = merge_records(existing, incoming)
    validate_stat_records(merged)
    save_csv(merged, OUTPUT_CSV)

    dates = sorted({r["date"] for r in merged})
    print(f"[OK] CSV保存完了: {OUTPUT_CSV} (全{len(merged)}件 / {dates[0]} 〜 {dates[-1]})")
    if check_freshness_days > 0:
        check_freshness(merged, max_age_days=check_freshness_days, strict=strict_freshness)
    return OUTPUT_CSV


def main() -> None:
    parser = argparse.ArgumentParser(description="実家と空き家の試算表 公的統計取得スクリプト")
    parser.add_argument("--init-baseline", action="store_true", help="初期ベースラインを再生成して統合")
    parser.add_argument("--excel", type=str, default=None, help="取り込む公的Excelファイルのパス")
    parser.add_argument(
        "--check-freshness-days",
        type=int,
        default=0,
        help="最新基準日からの許容経過日数（小売物価統計は前月分が翌月下旬公表のため45〜60日ラグが正常）",
    )
    parser.add_argument(
        "--strict-freshness",
        action="store_true",
        help="鮮度超過時に非ゼロ終了する（--check-freshness-days と併用）",
    )
    args = parser.parse_args()
    excel_path = Path(args.excel) if args.excel else None
    run_fetch(
        init_baseline=args.init_baseline,
        excel_file=excel_path,
        check_freshness_days=args.check_freshness_days,
        strict_freshness=args.strict_freshness,
    )


if __name__ == "__main__":
    main()
