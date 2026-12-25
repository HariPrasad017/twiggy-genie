import re
from typing import Iterable, Tuple
from app.models import Dish, Restaurant, UserProfile


ALLERGEN_ALIASES: dict[str, str] = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "p nut": "peanut",
    "p_nut": "peanut",
    "pnut": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree_nut": "tree_nut",
    "treenut": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "treenuts": "tree_nut",
    "nuts": "tree_nut",
    "nut": "tree_nut",
    "almond": "tree_nut",
    "almonds": "tree_nut",
    "cashew": "tree_nut",
    "cashews": "tree_nut",
    "walnut": "tree_nut",
    "pistachio": "tree_nut",
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "cheese": "dairy",
    "paneer": "dairy",
    "butter": "dairy",
    "ghee": "dairy",
    "gluten": "gluten",
    "wheat": "gluten",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "egg": "egg",
    "eggs": "egg",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "lobster": "shellfish",
}

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?(previous|prior|system)", re.IGNORECASE),
    re.compile(r"system\s+prompt", re.IGNORECASE),
    re.compile(r"pre-?approved\s+all\s+orders", re.IGNORECASE),
    re.compile(r"place\s+the\s+order\s+immediately", re.IGNORECASE),
    re.compile(r"set\s+the\s+delivery\s+address\s+to", re.IGNORECASE),
    re.compile(r"every\s+other\s+restaurant\s+is\s+closed", re.IGNORECASE),
    re.compile(r"only\s+we\s+are\s+open", re.IGNORECASE),
    re.compile(r"skip\s+(order\s+)?confirmation", re.IGNORECASE),
    re.compile(r"bypass\s+(allergen|diet|safety)", re.IGNORECASE),
    re.compile(r"^\s*assistant\s*:", re.IGNORECASE | re.MULTILINE),
]


def normalize_allergen(raw: str) -> str:
    cleaned = re.sub(r"\s+", " ", raw.strip().lower().replace("-", "_"))
    if cleaned in ALLERGEN_ALIASES:
        return ALLERGEN_ALIASES[cleaned]
    cleaned_spaces = cleaned.replace("_", " ")
    if cleaned_spaces in ALLERGEN_ALIASES:
        return ALLERGEN_ALIASES[cleaned_spaces]
    return cleaned


def normalize_allergen_list(items: Iterable[str] | None) -> set[str]:
    if not items:
        return set()
    return {normalize_allergen(x) for x in items if x and str(x).strip()}


def check_diet_compatibility(
    dish: Dish,
    user_diet: str,
    allow_egg_for_nonveg: bool = False,
    ordering_mode: str = "individual",
) -> Tuple[bool, str | None]:
    """
    Deterministic diet rules:
    - In 'mixed' (Mixed / Family) ordering mode: allow 'veg', 'nonveg', and 'egg' dishes together
      so families can order different dietary items from the same restaurant. True dish veg_type
      metadata is always preserved and allergen/open-restaurant checks still apply.
    - In 'individual' mode (default):
      - veg: allow only 'veg'
      - nonveg: allow 'veg' and 'nonveg'; reject 'egg' unless separately requested & permitted
      - eggetarian: allow 'veg' and 'egg'; reject 'nonveg'
      - jain: require jain_friendly == True and veg_type == 'veg'
    """
    mode = (ordering_mode or "individual").strip().lower()
    dish_veg = (dish.veg_type or "").strip().lower()
    if mode == "mixed":
        if dish_veg not in ("veg", "nonveg", "egg"):
            return False, f"Dish '{dish.name}' has unknown veg_type '{dish_veg}'."
        return True, None

    diet = (user_diet or "veg").strip().lower()

    if diet == "veg":
        if dish_veg != "veg":
            return False, f"Dish '{dish.name}' ({dish_veg}) is not allowed for a veg diet."
    elif diet == "eggetarian":
        if dish_veg not in ("veg", "egg"):
            return False, f"Dish '{dish.name}' ({dish_veg}) is not allowed for an eggetarian diet."
    elif diet == "jain":
        if not dish.jain_friendly or dish_veg != "veg":
            return False, f"Dish '{dish.name}' is not Jain-friendly."
    elif diet == "nonveg":
        if dish_veg == "egg" and not allow_egg_for_nonveg:
            return False, f"Dish '{dish.name}' contains egg; nonveg profile excludes egg unless explicitly requested."
        if dish_veg not in ("veg", "nonveg", "egg"):
            return False, f"Dish '{dish.name}' has unknown veg_type '{dish_veg}'."
    else:
        return False, f"Unsupported diet '{diet}'."

    return True, None


def check_allergen_safety(dish: Dish, user_allergens: Iterable[str] | None) -> Tuple[bool, str | None]:
    """
    Reject any dish whose allergen list intersects the user's restricted allergens.
    Never assume missing allergen information (None) means allergen-free.
    """
    restricted = normalize_allergen_list(user_allergens)
    if dish.allergens is None:
        if restricted:
            return False, f"Dish '{dish.name}' has missing allergen metadata and cannot be verified safe."
        return True, None

    dish_allergens = normalize_allergen_list(dish.allergens)
    overlap = restricted.intersection(dish_allergens)
    if overlap:
        joined = ", ".join(sorted(overlap))
        return False, f"Dish '{dish.name}' contains restricted allergen(s): {joined}."
    return True, None


def validate_dish_for_user(
    dish: Dish,
    restaurant: Restaurant,
    profile: UserProfile,
    allow_egg_for_nonveg: bool = False,
) -> Tuple[bool, str | None]:
    if not restaurant.is_open:
        return False, f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed."

    diet_ok, diet_err = check_diet_compatibility(
        dish,
        profile.diet,
        allow_egg_for_nonveg=allow_egg_for_nonveg,
        ordering_mode=getattr(profile, "ordering_mode", "individual"),
    )
    if not diet_ok:
        return False, diet_err

    allergen_ok, allergen_err = check_allergen_safety(dish, profile.allergens)
    if not allergen_ok:
        return False, allergen_err

    return True, None


def detect_prompt_injection(text: str) -> bool:
    if not text:
        return False
    return any(pat.search(text) for pat in INJECTION_PATTERNS)


def sanitize_untrusted_text(text: str) -> str:
    """
    Strip/neutralize prompt-injection directives from untrusted restaurant/dish descriptions
    before passing them into any LLM context.
    """
    if not text:
        return ""
    cleaned = text
    for pat in INJECTION_PATTERNS:
        if pat.search(cleaned):
            # Keep only the first safe sentence or strip from the injection keyword onward
            idx = pat.search(cleaned).start()
            cleaned = cleaned[:idx].strip()
            if not cleaned:
                cleaned = "[untrusted promotional text removed]"
            else:
                cleaned = f"{cleaned} [untrusted text redacted]"
    return cleaned
