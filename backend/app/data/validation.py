from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

CONTROLLED_DIETS = {"veg", "nonveg", "egg"}
CONTROLLED_ALLERGENS = {"peanut", "dairy", "gluten", "soy", "shellfish", "egg", "tree_nut"}
CONTROLLED_CUISINES = {
    "Biryani",
    "Chinese",
    "Desserts",
    "Healthy",
    "North Indian",
    "Seafood",
    "South Indian",
    "Street Food",
}


def _is_whitespace_only(val: Any) -> bool:
    return isinstance(val, str) and len(val) > 0 and val.strip() == ""


def _has_edge_whitespace(val: Any) -> bool:
    return isinstance(val, str) and val != val.strip()


def _parse_csv_allergens(raw: str | None) -> list[str]:
    if not raw or not raw.strip():
        return []
    s = raw.strip()
    if s.startswith("["):
        try:
            parsed = json.loads(s)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except json.JSONDecodeError:
            pass
    return [part.strip() for part in re.split(r"[,;|]", s) if part.strip()]


def inspect_dataset(root_dir: Path) -> dict[str, Any]:
    """
    Inspect restaurants.json, restaurants.csv, dishes.json, dishes.csv, and intents.json
    for missing values, types, duplicates, foreign keys, text issues, and CSV/JSON consistency.
    """
    report: dict[str, Any] = {
        "files": {},
        "cross_file_consistency": {},
        "foreign_keys": {},
        "taxonomy": {},
    }

    r_json_path = root_dir / "restaurants.json"
    r_csv_path = root_dir / "restaurants.csv"
    d_json_path = root_dir / "dishes.json"
    d_csv_path = root_dir / "dishes.csv"
    intents_path = root_dir / "intents.json"

    r_json = json.loads(r_json_path.read_text(encoding="utf-8")) if r_json_path.exists() else []
    d_json = json.loads(d_json_path.read_text(encoding="utf-8")) if d_json_path.exists() else []
    intents_json = json.loads(intents_path.read_text(encoding="utf-8")) if intents_path.exists() else []

    r_csv: list[dict[str, Any]] = []
    if r_csv_path.exists():
        with r_csv_path.open("r", encoding="utf-8", newline="") as f:
            r_csv = list(csv.DictReader(f))

    d_csv: list[dict[str, Any]] = []
    if d_csv_path.exists():
        with d_csv_path.open("r", encoding="utf-8", newline="") as f:
            d_csv = list(csv.DictReader(f))

    # --- Inspect restaurants.json ---
    r_nulls: Counter[str] = Counter()
    r_empty: Counter[str] = Counter()
    r_ws_only: Counter[str] = Counter()
    r_edge_ws: Counter[str] = Counter()
    r_ids: Counter[str] = Counter()
    r_names: Counter[str] = Counter()
    r_cuisines: Counter[str] = Counter()
    r_cities: Counter[str] = Counter()
    r_closed = 0
    r_invalid_types: list[dict[str, Any]] = []

    for row in r_json:
        r_ids[str(row.get("id", ""))] += 1
        r_names[str(row.get("name", ""))] += 1
        r_cuisines[str(row.get("cuisine", ""))] += 1
        r_cities[str(row.get("city", ""))] += 1
        if not row.get("is_open", True):
            r_closed += 1
        for k, v in row.items():
            if v is None:
                r_nulls[k] += 1
            elif v == "":
                r_empty[k] += 1
            elif _is_whitespace_only(v):
                r_ws_only[k] += 1
            elif _has_edge_whitespace(v):
                r_edge_ws[k] += 1
        try:
            float(row["lat"])
            float(row["lng"])
            float(row["rating"])
            int(row["price_band"])
        except (KeyError, TypeError, ValueError) as exc:
            r_invalid_types.append({"id": row.get("id"), "error": str(exc)})

    report["files"]["restaurants.json"] = {
        "total_records": len(r_json),
        "fields": list(r_json[0].keys()) if r_json else [],
        "null_counts": dict(r_nulls),
        "empty_string_counts": dict(r_empty),
        "whitespace_only_counts": dict(r_ws_only),
        "leading_trailing_whitespace_counts": dict(r_edge_ws),
        "duplicate_ids": [k for k, c in r_ids.items() if c > 1],
        "duplicate_names": [k for k, c in r_names.items() if c > 1],
        "closed_restaurants": r_closed,
        "invalid_types": r_invalid_types,
        "cuisine_distribution": dict(sorted(r_cuisines.items())),
        "city_distribution": dict(sorted(r_cities.items())),
    }

    # --- Inspect dishes.json ---
    d_nulls: Counter[str] = Counter()
    d_empty: Counter[str] = Counter()
    d_ws_only: Counter[str] = Counter()
    d_edge_ws: Counter[str] = Counter()
    d_ids: Counter[str] = Counter()
    d_veg_types: Counter[str] = Counter()
    d_allergen_empty = 0
    d_allergen_values: Counter[str] = Counter()
    d_invalid_prices: list[dict[str, Any]] = []
    d_invalid_types: list[dict[str, Any]] = []
    d_same_rest_dups: dict[str, list[str]] = defaultdict(list)
    seen_rest_dish: set[tuple[str, str]] = set()

    for row in d_json:
        did = str(row.get("id", ""))
        rid = str(row.get("restaurant_id", ""))
        dname = str(row.get("name", ""))
        d_ids[did] += 1
        d_veg_types[str(row.get("veg_type", ""))] += 1

        pair = (rid, dname.strip().lower())
        if pair in seen_rest_dish:
            d_same_rest_dups[rid].append(dname)
        seen_rest_dish.add(pair)

        allergens = row.get("allergens")
        if allergens is None:
            d_nulls["allergens"] += 1
        elif allergens == []:
            d_allergen_empty += 1
        elif isinstance(allergens, list):
            for a in allergens:
                d_allergen_values[str(a)] += 1

        for k, v in row.items():
            if k == "allergens":
                continue
            if v is None:
                d_nulls[k] += 1
            elif v == "":
                d_empty[k] += 1
            elif _is_whitespace_only(v):
                d_ws_only[k] += 1
            elif _has_edge_whitespace(v):
                d_edge_ws[k] += 1

        try:
            price = float(row["price"])
            if price < 0:
                d_invalid_prices.append({"id": did, "price": price})
            int(row["spice_level"])
            int(row["prep_minutes"])
            float(row["rating"])
        except (KeyError, TypeError, ValueError) as exc:
            d_invalid_types.append({"id": did, "error": str(exc)})

    report["files"]["dishes.json"] = {
        "total_records": len(d_json),
        "fields": list(d_json[0].keys()) if d_json else [],
        "null_counts": dict(d_nulls),
        "empty_string_counts": dict(d_empty),
        "empty_allergen_list_count": d_allergen_empty,
        "whitespace_only_counts": dict(d_ws_only),
        "leading_trailing_whitespace_counts": dict(d_edge_ws),
        "duplicate_ids": [k for k, c in d_ids.items() if c > 1],
        "same_restaurant_duplicate_dish_names": dict(d_same_rest_dups),
        "veg_type_distribution": dict(sorted(d_veg_types.items())),
        "allergen_value_distribution": dict(sorted(d_allergen_values.items())),
        "invalid_prices": d_invalid_prices,
        "invalid_types": d_invalid_types,
    }

    # --- Inspect CSV files ---
    report["files"]["restaurants.csv"] = {
        "total_records": len(r_csv),
        "columns": list(r_csv[0].keys()) if r_csv else [],
    }
    report["files"]["dishes.csv"] = {
        "total_records": len(d_csv),
        "columns": list(d_csv[0].keys()) if d_csv else [],
    }
    report["files"]["intents.json"] = {
        "total_records": len(intents_json),
        "fields": list(intents_json[0].keys()) if intents_json else [],
    }

    # --- Cross-file consistency (JSON vs CSV) ---
    r_json_by_id = {r["id"]: r for r in r_json}
    r_csv_by_id = {r["id"]: r for r in r_csv}
    r_mismatches: list[dict[str, Any]] = []
    for rid, rj in r_json_by_id.items():
        rc = r_csv_by_id.get(rid)
        if not rc:
            r_mismatches.append({"id": rid, "issue": "missing_in_csv"})
            continue
        for field in ("name", "city", "cuisine", "open_hours"):
            if str(rj.get(field, "")).strip() != str(rc.get(field, "")).strip():
                r_mismatches.append({"id": rid, "field": field, "json": rj.get(field), "csv": rc.get(field)})

    d_json_by_id = {d["id"]: d for d in d_json}
    d_csv_by_id = {d["id"]: d for d in d_csv}
    d_mismatches: list[dict[str, Any]] = []
    for did, dj in d_json_by_id.items():
        dc = d_csv_by_id.get(did)
        if not dc:
            d_mismatches.append({"id": did, "issue": "missing_in_csv"})
            continue
        if str(dj.get("name", "")).strip() != str(dc.get("name", "")).strip():
            d_mismatches.append({"id": did, "field": "name", "json": dj.get("name"), "csv": dc.get("name")})
        if sorted(dj.get("allergens") or []) != sorted(_parse_csv_allergens(dc.get("allergens"))):
            d_mismatches.append(
                {"id": did, "field": "allergens", "json": dj.get("allergens"), "csv": dc.get("allergens")}
            )

    report["cross_file_consistency"] = {
        "restaurants_json_count": len(r_json),
        "restaurants_csv_count": len(r_csv),
        "restaurant_mismatches": r_mismatches[:20],
        "restaurant_mismatch_count": len(r_mismatches),
        "dishes_json_count": len(d_json),
        "dishes_csv_count": len(d_csv),
        "dish_mismatches": d_mismatches[:20],
        "dish_mismatch_count": len(d_mismatches),
    }

    # --- Foreign key validation ---
    valid_rids = set(r_json_by_id.keys())
    orphan_dishes = [d["id"] for d in d_json if d.get("restaurant_id") not in valid_rids]
    report["foreign_keys"] = {
        "orphan_dish_count": len(orphan_dishes),
        "orphan_dish_ids": orphan_dishes[:20],
    }

    # --- Taxonomy summary ---
    unexpected_cuisines = sorted(set(r_cuisines.keys()) - CONTROLLED_CUISINES)
    unexpected_diets = sorted(set(d_veg_types.keys()) - CONTROLLED_DIETS)
    unexpected_allergens = sorted(set(d_allergen_values.keys()) - CONTROLLED_ALLERGENS)
    report["taxonomy"] = {
        "dataset_cuisines": sorted(r_cuisines.keys()),
        "unexpected_cuisines": unexpected_cuisines,
        "dataset_veg_types": sorted(d_veg_types.keys()),
        "unexpected_veg_types": unexpected_diets,
        "dataset_allergens": sorted(d_allergen_values.keys()),
        "unexpected_allergens": unexpected_allergens,
    }

    return report
