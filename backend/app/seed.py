import json
from pathlib import Path
from typing import Any
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from app.config import ROOT_DIR
from app.db_models import DishTable, RestaurantTable


def _upsert_ignore(conn: Any, table, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    dialect = getattr(conn, "dialect_name", "sqlite")
    if dialect == "postgresql":
        stmt = pg_insert(table).values(rows).on_conflict_do_nothing(index_elements=["id"])
    else:
        stmt = sqlite_insert(table).values(rows).on_conflict_do_nothing(index_elements=["id"])
    conn.execute(stmt)


def seed_database(conn: Any, data_dir: Path | None = None) -> dict[str, int]:
    """
    Idempotently seed all 120 restaurants (R001-R120) and 3,000 dishes (D0001-D3000)
    on both PostgreSQL and SQLite without creating duplicates.
    """
    base = data_dir or ROOT_DIR
    if data_dir is None:
        processed_r = ROOT_DIR / "backend" / "data" / "processed" / "restaurants_cleaned.json"
        processed_d = ROOT_DIR / "backend" / "data" / "processed" / "dishes_cleaned.json"
        if not (processed_r.exists() and processed_d.exists()):
            from app.data.preprocessing import run_preprocessing

            run_preprocessing(write_reports=False)
        restaurants_path = processed_r
        dishes_path = processed_d
    else:
        restaurants_path = base / "restaurants.json"
        dishes_path = base / "dishes.json"

    existing_r = int(conn.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0])
    existing_d = int(conn.execute("SELECT COUNT(*) FROM dishes").fetchone()[0])
    if existing_r >= 120 and existing_d >= 3000:
        return {"restaurants": existing_r, "dishes": existing_d, "seeded": 0}

    restaurants_data = json.loads(restaurants_path.read_text(encoding="utf-8"))
    dishes_data = json.loads(dishes_path.read_text(encoding="utf-8"))

    r_rows = [
        {
            "id": item["id"],
            "name": item["name"],
            "city": item["city"],
            "cuisine": item["cuisine"],
            "description": item["description"],
            "lat": float(item["lat"]),
            "lng": float(item["lng"]),
            "rating": float(item["rating"]),
            "open_hours": item["open_hours"],
            "is_open": 1 if item["is_open"] else 0,
            "price_band": int(item["price_band"]),
        }
        for item in restaurants_data
    ]
    _upsert_ignore(conn, RestaurantTable.__table__, r_rows)

    d_rows = [
        {
            "id": item["id"],
            "restaurant_id": item["restaurant_id"],
            "name": item["name"],
            "veg_type": item["veg_type"],
            "jain_friendly": 1 if item["jain_friendly"] else 0,
            "spice_level": int(item["spice_level"]),
            "allergens": json.dumps(list(item.get("allergens") or [])),
            "price": float(item["price"]),
            "prep_minutes": int(item["prep_minutes"]),
            "rating": float(item["rating"]),
        }
        for item in dishes_data
    ]
    # Insert in batches of 500 for optimal PostgreSQL/SQLite performance
    batch_size = 500
    for i in range(0, len(d_rows), batch_size):
        _upsert_ignore(conn, DishTable.__table__, d_rows[i : i + batch_size])

    conn.commit()
    total_r = int(conn.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0])
    total_d = int(conn.execute("SELECT COUNT(*) FROM dishes").fetchone()[0])
    return {
        "restaurants": total_r,
        "dishes": total_d,
        "seeded": (total_r - existing_r) + (total_d - existing_d),
    }


if __name__ == "__main__":
    from app.database import db_session, init_db, wait_for_db

    wait_for_db()
    init_db()
    with db_session() as db:
        print(seed_database(db))
