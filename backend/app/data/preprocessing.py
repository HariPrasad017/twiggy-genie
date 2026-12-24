from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.config import ROOT_DIR
from app.data.validation import CONTROLLED_CUISINES, CONTROLLED_DIETS, inspect_dataset
from app.services.guardrails import normalize_allergen

PROCESSED_DIR = ROOT_DIR / "backend" / "data" / "processed"

CUISINE_CANONICAL_MAP: dict[str, str] = {
    "south indian": "South Indian",
    "north indian": "North Indian",
    "chinese": "Chinese",
    "biryani": "Biryani",
    "street food": "Street Food",
    "healthy": "Healthy",
    "seafood": "Seafood",
    "desserts": "Desserts",
    "dessert": "Desserts",
}

DIET_CANONICAL_MAP: dict[str, str] = {
    "veg": "veg",
    "vegetarian": "veg",
    "nonveg": "nonveg",
    "non-veg": "nonveg",
    "non_veg": "nonveg",
    "egg": "egg",
    "eggetarian": "egg",
}


def _clean_text(val: Any) -> str:
    if val is None:
        return ""
    return re.sub(r"\s+", " ", str(val).strip())


def run_preprocessing(
    source_dir: Path | None = None,
    output_dir: Path | None = None,
    write_reports: bool = True,
) -> dict[str, Any]:
    """
    Repeatable, idempotent dataset preprocessing pipeline:
    1. Load original source files (never mutating originals).
    2. Inspect and generate data_quality_report.json & DATA_QUALITY_REPORT.md.
    3. Normalize text, cuisines, diets, and allergens.
    4. Handle missing values with field-specific rules (missing/empty allergens preserved as empty, never assumed safe without flag).
    5. Detect & document duplicates without deleting legitimate cross-restaurant or variant dishes.
    6. Validate foreign keys & prices.
    7. Write cleaned datasets to backend/data/processed/.
    """
    src = source_dir or ROOT_DIR
    out = output_dir or PROCESSED_DIR
    out.mkdir(parents=True, exist_ok=True)

    quality_report = inspect_dataset(src)

    raw_restaurants = json.loads((src / "restaurants.json").read_text(encoding="utf-8"))
    raw_dishes = json.loads((src / "dishes.json").read_text(encoding="utf-8"))
    raw_intents = json.loads((src / "intents.json").read_text(encoding="utf-8"))

    cleaned_restaurants: list[dict[str, Any]] = []
    seen_rids: set[str] = set()
    quarantined_restaurants: list[dict[str, Any]] = []
    transformations = {"whitespace_trimmed": 0, "cuisine_normalized": 0, "allergen_normalized": 0}

    for r in raw_restaurants:
        rid = _clean_text(r.get("id"))
        if not rid or rid in seen_rids:
            quarantined_restaurants.append({"record": r, "reason": "missing_or_duplicate_id"})
            continue
        seen_rids.add(rid)

        raw_name = str(r.get("name", ""))
        name = _clean_text(raw_name)
        if name != raw_name:
            transformations["whitespace_trimmed"] += 1

        raw_cuisine = _clean_text(r.get("cuisine"))
        canonical_cuisine = CUISINE_CANONICAL_MAP.get(raw_cuisine.lower(), raw_cuisine or "Unknown")
        if canonical_cuisine != raw_cuisine:
            transformations["cuisine_normalized"] += 1

        cleaned_restaurants.append(
            {
                "id": rid,
                "name": name,
                "city": _clean_text(r.get("city")),
                "cuisine": canonical_cuisine,
                "description": _clean_text(r.get("description")),
                "lat": float(r["lat"]),
                "lng": float(r["lng"]),
                "rating": float(r["rating"]),
                "open_hours": _clean_text(r.get("open_hours")),
                "is_open": bool(r.get("is_open", True)),
                "price_band": int(r["price_band"]),
            }
        )

    valid_rids = {r["id"] for r in cleaned_restaurants}
    cleaned_dishes: list[dict[str, Any]] = []
    seen_dids: set[str] = set()
    quarantined_dishes: list[dict[str, Any]] = []
    duplicate_resolution: dict[str, Any] = {
        "duplicate_dish_ids_removed": 0,
        "cross_restaurant_shared_names_retained": 0,
        "variant_dishes_retained": 0,
        "same_restaurant_exact_duplicates": 0,
    }
    seen_names_global: set[str] = set()
    seen_rest_name: set[tuple[str, str]] = set()

    for d in raw_dishes:
        did = _clean_text(d.get("id"))
        rid = _clean_text(d.get("restaurant_id"))
        name = _clean_text(d.get("name"))
        if not did or did in seen_dids:
            duplicate_resolution["duplicate_dish_ids_removed"] += 1
            quarantined_dishes.append({"record": d, "reason": "missing_or_duplicate_id"})
            continue
        if rid not in valid_rids:
            quarantined_dishes.append({"record": d, "reason": "invalid_restaurant_id"})
            continue
        if not name:
            quarantined_dishes.append({"record": d, "reason": "missing_dish_name"})
            continue

        try:
            price = float(d["price"])
            if price < 0:
                raise ValueError("negative_price")
        except (KeyError, TypeError, ValueError):
            quarantined_dishes.append({"record": d, "reason": "invalid_price"})
            continue

        raw_veg = _clean_text(d.get("veg_type")).lower()
        veg_type = DIET_CANONICAL_MAP.get(raw_veg, "unknown")
        if veg_type not in CONTROLLED_DIETS:
            quarantined_dishes.append({"record": d, "reason": f"invalid_veg_type:{raw_veg}"})
            continue

        raw_allergens = d.get("allergens")
        allergen_info_complete = raw_allergens is not None and len(raw_allergens) > 0
        norm_allergens = sorted({normalize_allergen(str(a)) for a in (raw_allergens or []) if str(a).strip()})
        if norm_allergens != list(raw_allergens or []):
            transformations["allergen_normalized"] += 1

        seen_dids.add(did)
        name_l = name.lower()
        if name_l in seen_names_global:
            duplicate_resolution["cross_restaurant_shared_names_retained"] += 1
        seen_names_global.add(name_l)
        if re.search(r"\((combo|large|regular|special)\)$", name_l):
            duplicate_resolution["variant_dishes_retained"] += 1
        if (rid, name_l) in seen_rest_name:
            duplicate_resolution["same_restaurant_exact_duplicates"] += 1
        seen_rest_name.add((rid, name_l))

        prep_minutes = int(d["prep_minutes"]) if d.get("prep_minutes") is not None else 15
        cleaned_dishes.append(
            {
                "id": did,
                "restaurant_id": rid,
                "name": name,
                "veg_type": veg_type,
                "jain_friendly": bool(d.get("jain_friendly", False)),
                "spice_level": int(d["spice_level"]),
                "allergens": norm_allergens,
                "allergen_info_complete": allergen_info_complete,
                "price": price,
                "prep_minutes": prep_minutes,
                "rating": float(d["rating"]),
            }
        )

    (out / "restaurants_cleaned.json").write_text(
        json.dumps(cleaned_restaurants, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (out / "dishes_cleaned.json").write_text(
        json.dumps(cleaned_dishes, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (out / "intents_cleaned.json").write_text(
        json.dumps(raw_intents, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (out / "duplicate_resolution_report.json").write_text(
        json.dumps(duplicate_resolution, indent=2), encoding="utf-8"
    )

    summary = {
        "before_counts": {
            "restaurants": len(raw_restaurants),
            "dishes": len(raw_dishes),
            "intents": len(raw_intents),
        },
        "after_counts": {
            "restaurants": len(cleaned_restaurants),
            "dishes": len(cleaned_dishes),
            "intents": len(raw_intents),
        },
        "quarantined": {
            "restaurants": len(quarantined_restaurants),
            "dishes": len(quarantined_dishes),
        },
        "transformations": transformations,
        "duplicate_resolution": duplicate_resolution,
        "quality_report": quality_report,
    }

    if write_reports:
        (src / "data_quality_report.json").write_text(
            json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        _write_markdown_report(src / "DATA_QUALITY_REPORT.md", summary)

    return summary


def _write_markdown_report(path: Path, summary: dict[str, Any]) -> None:
    qr = summary["quality_report"]
    r_info = qr["files"]["restaurants.json"]
    d_info = qr["files"]["dishes.json"]
    cfc = qr["cross_file_consistency"]
    fk = qr["foreign_keys"]
    tax = qr["taxonomy"]
    dup = summary["duplicate_resolution"]

    md = f"""# Twiggy Genie — Dataset Quality & Preprocessing Report

## 1. Record Counts (Before & After Preprocessing)
| Dataset | Before | After | Quarantined |
|---|---:|---:|---:|
| Restaurants | {summary['before_counts']['restaurants']} | {summary['after_counts']['restaurants']} | {summary['quarantined']['restaurants']} |
| Dishes | {summary['before_counts']['dishes']} | {summary['after_counts']['dishes']} | {summary['quarantined']['dishes']} |
| Evaluation Intents | {summary['before_counts']['intents']} | {summary['after_counts']['intents']} | 0 |

## 2. Missing, Null & Empty Values
- **Restaurants (`restaurants.json`)**: nulls={r_info['null_counts']}, empty={r_info['empty_string_counts']}, whitespace-only={r_info['whitespace_only_counts']}, edge-whitespace={r_info['leading_trailing_whitespace_counts']}
- **Dishes (`dishes.json`)**: nulls={d_info['null_counts']}, empty={d_info['empty_string_counts']}, empty allergen lists (`[]`)={d_info['empty_allergen_list_count']} / {d_info['total_records']} (handled conservatively: incomplete allergen metadata is never treated as verified allergen-free)

## 3. Duplicate Detection & Resolution
- Duplicate Restaurant IDs: {len(r_info['duplicate_ids'])}
- Duplicate Dish IDs: {len(d_info['duplicate_ids'])} (removed: {dup['duplicate_dish_ids_removed']})
- Same-restaurant duplicate dish names: {dup['same_restaurant_exact_duplicates']}
- Legitimate cross-restaurant shared dish names retained: {dup['cross_restaurant_shared_names_retained']}
- Legitimate dish variants (`Combo`/`Large`/`Regular`/`Special`) retained: {dup['variant_dishes_retained']}

## 4. Cross-File Consistency (JSON vs CSV) & Foreign Keys
- Restaurants: JSON={cfc['restaurants_json_count']}, CSV={cfc['restaurants_csv_count']}, mismatches={cfc['restaurant_mismatch_count']}
- Dishes: JSON={cfc['dishes_json_count']}, CSV={cfc['dishes_csv_count']}, mismatches={cfc['dish_mismatch_count']}
- Orphan dish foreign keys (`restaurant_id` missing): {fk['orphan_dish_count']}

## 5. Cuisine, Diet & Allergen Taxonomy
- **Cuisines present in dataset**: {', '.join(tax['dataset_cuisines'])}
- **Unexpected cuisines**: {tax['unexpected_cuisines']}
- **Diet labels (`veg_type`)**: {d_info['veg_type_distribution']}
- **Allergens**: {d_info['allergen_value_distribution']}
- **Closed restaurants preserved**: {r_info['closed_restaurants']}
"""
    path.write_text(md, encoding="utf-8")


if __name__ == "__main__":
    result = run_preprocessing()
    print(json.dumps({"before": result["before_counts"], "after": result["after_counts"], "quarantined": result["quarantined"]}, indent=2))
