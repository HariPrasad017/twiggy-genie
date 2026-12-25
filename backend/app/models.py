from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
from typing import Any
from app.database import DBConnection
import uuid


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_uuid() -> str:
    return str(uuid.uuid4())


@dataclass
class UserProfile:
    id: str
    user_id: str
    diet: str
    allergens: list[str]
    city: str
    delivery_address: str
    lat: float
    lng: float
    default_budget: float | None = None
    max_spice_level: int = 5
    preferred_cuisines: list[str] = field(default_factory=list)
    ordering_mode: str = "individual"  # "individual" | "mixed"


@dataclass
class User:
    id: str
    email: str
    name: str
    is_eval: bool
    profile: UserProfile


@dataclass
class Restaurant:
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int

    @classmethod
    def from_row(cls, row: Any) -> "Restaurant":
        return cls(
            id=row["id"],
            name=row["name"],
            city=row["city"],
            cuisine=row["cuisine"],
            description=row["description"],
            lat=float(row["lat"]),
            lng=float(row["lng"]),
            rating=float(row["rating"]),
            open_hours=row["open_hours"],
            is_open=bool(row["is_open"]),
            price_band=int(row["price_band"]),
        )


@dataclass
class Dish:
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str] | None
    price: float
    prep_minutes: int
    rating: float

    @classmethod
    def from_row(cls, row: Any) -> "Dish":
        raw_allergens = row["allergens"]
        parsed_allergens = json.loads(raw_allergens) if raw_allergens is not None else None
        return cls(
            id=row["id"],
            restaurant_id=row["restaurant_id"],
            name=row["name"],
            veg_type=row["veg_type"],
            jain_friendly=bool(row["jain_friendly"]),
            spice_level=int(row["spice_level"]),
            allergens=parsed_allergens,
            price=float(row["price"]),
            prep_minutes=int(row["prep_minutes"]),
            rating=float(row["rating"]),
        )
