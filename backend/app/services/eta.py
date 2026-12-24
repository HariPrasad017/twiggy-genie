import math
from app.config import get_settings

CITY_COORDINATES: dict[str, tuple[float, float, str]] = {
    "bengaluru": (12.9716, 77.5946, "MG Road, Bengaluru"),
    "bangalore": (12.9716, 77.5946, "MG Road, Bengaluru"),
    "mumbai": (19.0760, 72.8777, "Bandra West, Mumbai"),
    "delhi": (28.6139, 77.2090, "Connaught Place, New Delhi"),
    "hyderabad": (17.3850, 78.4867, "Banjara Hills, Hyderabad"),
    "chennai": (13.0827, 80.2707, "T. Nagar, Chennai"),
    "pune": (18.5204, 73.8567, "Koregaon Park, Pune"),
}


def get_city_defaults(city: str) -> tuple[str, float, float, str]:
    """Return canonical city name, default lat, lng, and address."""
    key = city.strip().lower()
    if key in CITY_COORDINATES:
        lat, lng, addr = CITY_COORDINATES[key]
        canonical = "Bengaluru" if key == "bangalore" else city.strip().title()
        return canonical, lat, lng, addr
    return city.strip() or "Bengaluru", 12.9716, 77.5946, f"Central {city.strip() or 'Bengaluru'}"


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two coordinates."""
    r = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return round(r * c, 2)


def calculate_delivery_eta(
    prep_minutes: int,
    rest_lat: float,
    rest_lng: float,
    user_lat: float,
    user_lng: float,
) -> tuple[float, int]:
    """
    Deterministic ETA = dish prep_minutes + travel_minutes + base handoff.
    travel_minutes = ceil((distance_km / DELIVERY_SPEED_KMH) * 60).
    """
    settings = get_settings()
    distance_km = haversine_km(rest_lat, rest_lng, user_lat, user_lng)
    speed_kmh = max(settings.DELIVERY_SPEED_KMH, 1.0)
    travel_minutes = math.ceil((distance_km / speed_kmh) * 60.0)
    eta = int(prep_minutes) + travel_minutes + int(settings.BASE_HANDOFF_MINUTES)
    return distance_km, max(eta, 10)
