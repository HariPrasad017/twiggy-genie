from dataclasses import dataclass, field
from difflib import get_close_matches
from functools import lru_cache
import json
import re
from typing import Optional
from app.agent.intent_classifier import AgentIntent
from app.config import ROOT_DIR
from app.services.guardrails import normalize_allergen


KNOWN_CUISINES: dict[str, str] = {
    "south indian": "South Indian",
    "south-indian": "South Indian",
    "south india": "South Indian",
    "north indian": "North Indian",
    "north-indian": "North Indian",
    "north india": "North Indian",
    "indo-chinese": "Chinese",
    "indo chinese": "Chinese",
    "chinese": "Chinese",
    "chineese": "Chinese",
    "chines": "Chinese",
    "china style": "Chinese",
    "biryani": "Biryani",
    "street food": "Street Food",
    "street-food": "Street Food",
    "healthy": "Healthy",
    "seafood": "Seafood",
    "sea food": "Seafood",
    "desserts": "Desserts",
    "dessert": "Desserts",
    "japanese": "Japanese",
    "japaneese": "Japanese",
    "japanes": "Japanese",
    "japan-style": "Japanese",
    "japan style": "Japanese",
    "western": "Western",
    "western-style": "Western",
    "western style": "Western",
    "westren": "Western",
    "italian": "Italian",
    "italian-style": "Italian",
    "italian style": "Italian",
    "italain": "Italian",
    "italien": "Italian",
    "continental": "Continental",
    "continetal": "Continental",
    "mexican": "Mexican",
    "mexcan": "Mexican",
    "thai": "Thai",
    "thai-style": "Thai",
    "korean": "Korean",
    "american": "American",
    "indian": "Indian",
}

COMMON_TYPOS: dict[str, str] = {
    "briyani": "biryani",
    "biriyani": "biryani",
    "biryni": "biryani",
    "sambhar": "sambar",
    "samabar": "sambar",
    "idly": "idli",
    "dhosa": "dosa",
    "manchurain": "manchurian",
    "manchoorian": "manchurian",
    "chines": "chinese",
    "chineese": "chinese",
    "panner": "paneer",
    "panir": "paneer",
    "chiken": "chicken",
    "chickn": "chicken",
    "muton": "mutton",
}

_ALLERGEN_WORDS = (
    "peanut", "peanuts", "dairy", "milk", "gluten", "wheat",
    "soy", "soya", "shellfish", "prawn", "prawns", "egg", "eggs",
    "tree nut", "tree_nut", "nuts",
)

_VAGUE_DISH_MARKERS = (
    "something", "anything", "options", "suggestions", "ideas",
    "food", "meal", "meals", "lunch", "dinner", "breakfast",
    "snack", "snacks", "categories", "category",
)

_ORDINAL_OR_REF = r"\b(first|second|third|fourth|1st|2nd|3rd|4th|that|this|it|cheaper|cheapest|one)\b"

_NON_DISH_STOPWORDS = {
    "show", "find", "get", "me", "the", "a", "an", "for", "under", "below",
    "within", "with", "without", "no", "in", "near", "nearby", "restaurant",
    "restaurants", "menu", "dish", "dishes", "food", "meal", "meals",
    "spicy", "mild", "light", "tasty", "hot", "veg", "vegetarian", "nonveg",
    "non-veg", "jain", "eggetarian", "please", "want", "like", "eat", "order",
    "add", "to", "my", "cart", "and", "or", "something", "anything", "good",
    "nice", "dinner", "lunch", "breakfast", "categories", "category", "meat",
    "options", "suggest", "recommend", "more", "less", "make", "two", "three",
    "one", "second", "first", "third", "allergic", "allergy", "free", "from",
    "what", "are", "available", "have", "you", "do", "is", "there", "any",
    "jk", "ok", "hi", "hello", "hey", "thanks", "thank",
    "style", "cuisine", "cuisines", "varieties", "variety", "rs", "inr",
    "western", "japanese", "italian", "continental", "mexican", "thai", "korean", "american", "indian",
}


@lru_cache
def _load_dish_vocabulary() -> tuple[set[str], set[str]]:
    """
    Load actual dish base names and meaningful dish tokens from dishes.json.
    Never invents dish names outside the dataset.
    """
    dishes_path = ROOT_DIR / "dishes.json"
    if not dishes_path.exists():
        return set(), set()
    data = json.loads(dishes_path.read_text(encoding="utf-8"))
    base_names: set[str] = set()
    tokens: set[str] = set()
    for item in data:
        raw = item["name"].strip().lower()
        base = re.sub(r"\s*\([^)]*\)\s*$", "", raw).strip()
        base_names.add(base)
        for tok in re.findall(r"[a-z]+", base):
            if len(tok) >= 3 and tok not in {"combo", "large", "regular", "special", "with", "and"}:
                tokens.add(tok)
    return base_names, tokens


@lru_cache
def _load_restaurants_catalogue() -> list[dict[str, str]]:
    """Load actual restaurants from restaurants.json (preserving exact IDs and names)."""
    rest_path = ROOT_DIR / "restaurants.json"
    if not rest_path.exists():
        return []
    data = json.loads(rest_path.read_text(encoding="utf-8"))
    out = [
        {
            "id": r["id"],
            "name": r["name"],
            "name_lower": r["name"].strip().lower(),
            "city": r["city"],
            "cuisine": r["cuisine"],
        }
        for r in data
    ]
    out.sort(key=lambda r: len(r["name_lower"]), reverse=True)
    return out


def _match_restaurant_from_catalogue(message: str) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """
    Resolve an explicit restaurant name from restaurants.json.
    Returns (restaurant_id, restaurant_name, unmatched_query_name).
    """
    lower = re.sub(r"\s+", " ", message.strip().lower())
    # Strip possessive 's for matching e.g. "Sweet Corner 85's menu"
    cleaned = re.sub(r"['’]s\b", "", lower)
    restaurants = _load_restaurants_catalogue()

    for r in restaurants:
        if re.search(rf"\b{re.escape(r['name_lower'])}\b", cleaned):
            return r["id"], r["name"], None

    # Check if user explicitly named a restaurant after "menu for/of/at" or "<name> menu"
    m_named = re.search(r"\bmenu\s+(?:for|of|at|from)\s+(?:the\s+)?([a-z0-9][a-z0-9\s\-&']{2,40})", cleaned)
    if not m_named:
        m_named = re.search(r"\b([a-z0-9][a-z0-9\s\-&']{2,40})\s+menu\b", cleaned)
    if m_named:
        candidate = m_named.group(1).strip(" .?!'\"")
        generic_refs = {
            "the", "this", "that", "their", "its", "restaurant", "restaurants",
            "same restaurant", "here", "available", "full", "dinner", "lunch",
        }
        if candidate and candidate not in generic_refs and not any(
            candidate == c for c in KNOWN_CUISINES
        ):
            # Try high-confidence fuzzy match against real restaurant names
            names_lower = [r["name_lower"] for r in restaurants]
            close = get_close_matches(candidate, names_lower, n=1, cutoff=0.84)
            if close:
                for r in restaurants:
                    if r["name_lower"] == close[0]:
                        return r["id"], r["name"], None
            return None, None, candidate

    return None, None, None


@dataclass
class ParsedQuery:
    intent: AgentIntent
    cuisine: Optional[str] = None
    dish_name: Optional[str] = None
    dish_keywords: list[str] = field(default_factory=list)
    spelling_corrected_from: Optional[str] = None
    food_category: Optional[str] = None
    diet: Optional[str] = None
    jain: bool = False
    excluded_allergens: set[str] = field(default_factory=set)
    max_price: Optional[float] = None
    spice_preference: Optional[str] = None  # "spicy" | "mild"
    min_spice: Optional[int] = None
    max_spice: Optional[int] = None
    max_eta: Optional[int] = None
    quantity: int = 1
    restaurant_id: Optional[str] = None
    restaurant_name: Optional[str] = None
    unmatched_restaurant_query: Optional[str] = None
    referenced_ordinal: Optional[int] = None
    is_cheaper_ref: bool = False
    is_anaphoric_ref: bool = False
    is_same_restaurant: bool = False
    is_followup_filter: bool = False
    is_slang_jk: bool = False


def _singularize(word: str) -> str:
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return word


def _match_dish_from_catalogue(lower: str) -> tuple[Optional[str], list[str], Optional[str]]:
    """
    Match user message against actual dataset dish names/tokens.
    Supports case-insensitive, singular/plural, known typos, and high-confidence fuzzy match (>=0.82).
    Returns (primary_dish_name, keywords_list, corrected_from_typo).
    """
    base_names, dish_tokens = _load_dish_vocabulary()

    # 1. Exact multi-word base dish match (longest first)
    for base in sorted(base_names, key=len, reverse=True):
        if re.search(rf"\b{re.escape(base)}s?\b", lower):
            return base, [base], None

    # 2. Word-level token / typo / fuzzy match against actual dish tokens
    words = re.findall(r"[a-z]+", lower)
    corrected_from: Optional[str] = None
    matched_tokens: list[str] = []

    for w in words:
        if w in _NON_DISH_STOPWORDS:
            continue
        if w in KNOWN_CUISINES and w != "biryani":
            continue
        if w in _ALLERGEN_WORDS and not any(x in w for x in ("egg", "prawn")):
            continue
        w_sing = _singularize(w)

        if w in COMMON_TYPOS:
            target = COMMON_TYPOS[w]
            if target in dish_tokens or target in KNOWN_CUISINES:
                corrected_from = w
                if target in dish_tokens:
                    matched_tokens.append(target)
                continue

        if w in dish_tokens:
            matched_tokens.append(w)
            continue
        if w_sing in dish_tokens:
            matched_tokens.append(w_sing)
            continue

        # Restricted high-confidence fuzzy match against real dish tokens only
        if len(w) >= 5:
            close = get_close_matches(w, list(dish_tokens), n=1, cutoff=0.82)
            if close:
                corrected_from = w
                matched_tokens.append(close[0])

    # Also handle explicit out-of-catalogue dish requests like "pizza" or "pasta"
    for external_dish in ("pizza", "pasta", "burger", "sushi", "tacos"):
        if re.search(rf"\b{external_dish}s?\b", lower) and external_dish not in matched_tokens:
            matched_tokens.append(external_dish)

    if matched_tokens:
        primary = " ".join(matched_tokens) if len(matched_tokens) <= 2 else matched_tokens[0]
        return primary, matched_tokens, corrected_from

    return None, [], corrected_from


def resolve_ordinal_index(text: str) -> Optional[int]:
    lower = text.lower()
    if re.search(r"\b(first|1st|#1)\b", lower):
        return 0
    if re.search(r"\b(second|2nd|#2)\b", lower):
        return 1
    if re.search(r"\b(third|3rd|#3)\b", lower):
        return 2
    if re.search(r"\b(fourth|4th|#4)\b", lower):
        return 3
    return None


def parse_user_query(
    message: str,
    has_pending_confirmation: bool = False,
    has_prior_search: bool = False,
) -> ParsedQuery:
    lower = re.sub(r"\s+", " ", message.strip().lower())
    parsed = ParsedQuery(intent=AgentIntent.CLARIFICATION)

    # 0. Slang / casual dismissal ("jk", "just kidding", "never mind")
    if lower in ("jk", "just kidding", "never mind", "nevermind", "nvm", "lol"):
        parsed.intent = AgentIntent.CLARIFICATION
        parsed.is_slang_jk = True
        return parsed

    if lower in ("hi", "hello", "hey", "help", "thanks", "thank you"):
        parsed.intent = AgentIntent.GENERAL_CONVERSATION
        return parsed

    # 1. Extract entities first so intent classification has full context
    # Restaurant ID or Restaurant Name from actual dataset
    m_rid = re.search(r"\b(R\d{3})\b", message, re.IGNORECASE)
    if m_rid:
        parsed.restaurant_id = m_rid.group(1).upper()
        for r in _load_restaurants_catalogue():
            if r["id"] == parsed.restaurant_id:
                parsed.restaurant_name = r["name"]
                break
    else:
        rid, rname, unmatched_rest = _match_restaurant_from_catalogue(message)
        parsed.restaurant_id = rid
        parsed.restaurant_name = rname
        parsed.unmatched_restaurant_query = unmatched_rest

    # Price (handles "under Rs.500", "under ₹700", "below INR 400", "budget 500")
    m_price = re.search(
        r"(?:(?:under|below|within|max|budget(?:\s+of)?)\s*)?(?:rs\.?|inr|₹)\s*(\d{2,5})|(?:under|below|within|max|budget(?:\s+of)?)\s+(\d{2,5})",
        lower,
    )
    if m_price:
        parsed.max_price = float(m_price.group(1) or m_price.group(2))

    # ETA
    m_eta = re.search(r"(?:in|within|under)\s*(\d{1,3})\s*(?:min|mins|minutes)", lower)
    if m_eta:
        parsed.max_eta = int(m_eta.group(1))

    # Spice
    if any(w in lower for w in ["less spicy", "not spicy", "mild", "light"]):
        parsed.spice_preference = "mild"
        parsed.max_spice = 2
    elif any(w in lower for w in ["more spicy", "spicier", "extra spicy", "spicy", "hot"]):
        parsed.spice_preference = "spicy"
        parsed.min_spice = 3

    # Quantity
    m_qty = re.search(
        r"\b(\d{1,2})\s+(?:[a-z]+\s+){0,2}(?:biryani|dosa|idli|paneer|curry|rice|naan|roti|thali|noodles|pizza|burger|dessert|gulab|halwa)s?\b",
        lower,
    )
    if m_qty:
        parsed.quantity = int(m_qty.group(1))
    elif "for two" in lower or "for 2" in lower or "make it two" in lower or "make it 2" in lower:
        parsed.quantity = 2
    elif "for three" in lower or "make it three" in lower or "make it 3" in lower:
        parsed.quantity = 3

    # Diet & Jain
    if "jain" in lower:
        parsed.jain = True
        parsed.diet = "jain"
    elif "eggetarian" in lower:
        parsed.diet = "eggetarian"
    elif "non-veg" in lower or "nonveg" in lower or "non veg" in lower:
        parsed.diet = "nonveg"
    elif "vegetarian" in lower or re.search(r"\bveg\b", lower):
        parsed.diet = "veg"

    # Allergens (extract ALL mentioned allergens)
    lower_for_dish = lower
    for word in _ALLERGEN_WORDS:
        if re.search(rf"(?:without|no|allergic to|allergy to|free)\s+{word}s?|{word}s?\s+free", lower):
            parsed.excluded_allergens.add(normalize_allergen(word))
            lower_for_dish = re.sub(
                rf"(?:without|no|allergic to|allergy to|free)\s+{word}s?|{word}s?\s+free",
                " ",
                lower_for_dish,
            )

    # Cuisine (match longest keys first so "south indian" beats "indian")
    for key in sorted(KNOWN_CUISINES.keys(), key=len, reverse=True):
        canonical = KNOWN_CUISINES[key]
        if key in ("dessert", "desserts"):
            continue
        if re.search(rf"\b{re.escape(key)}\b", lower):
            if key == "biryani" and "restaurant" not in lower and "cuisine" not in lower:
                continue
            parsed.cuisine = canonical
            if key in ("chineese", "chines", "japaneese", "japanes", "westren", "italain", "italien", "continetal", "mexcan"):
                parsed.spelling_corrected_from = key
            break

    # Food / Dish Category (extracted independently of cuisine so "South Indian dessert" captures BOTH)
    if any(re.search(rf"\b{w}\b", lower) for w in ["dessert", "desserts", "sweet", "sweets", "mithai"]):
        parsed.food_category = "dessert"
        if parsed.cuisine is None and any(w in lower for w in ["dessert", "desserts"]):
            parsed.cuisine = "Desserts"
    elif any(re.search(rf"\b{w}\b", lower) for w in ["beverage", "beverages", "drink", "drinks", "chai", "tea", "coffee", "juice", "lassi", "smoothie", "shake", "soda", "cola"]):
        parsed.food_category = "beverage"
    elif any(p in lower for p in ["meat varieties", "meat variety", "meat categories", "meat category", "meat options", "meat dishes", "non-veg", "nonveg", "non veg"]):
        parsed.food_category = "nonveg"
    elif any(w in lower for w in ["seafood", "fish"]):
        parsed.food_category = "seafood"
        if parsed.cuisine is None and "seafood" in lower:
            parsed.cuisine = "Seafood"
    elif "chicken" in lower:
        parsed.food_category = "chicken"
    elif "mutton" in lower:
        parsed.food_category = "mutton"
    elif "eggetarian" in lower or "egg dishes" in lower:
        parsed.food_category = "egg"

    # Dish matching from actual dataset
    dish_name, dish_kws, typo_src = _match_dish_from_catalogue(lower_for_dish)
    parsed.dish_name = dish_name
    parsed.dish_keywords = dish_kws
    if typo_src and not parsed.spelling_corrected_from:
        parsed.spelling_corrected_from = typo_src

    # References
    parsed.referenced_ordinal = resolve_ordinal_index(lower)
    parsed.is_cheaper_ref = bool(re.search(r"\b(cheaper|cheapest)\b", lower))
    parsed.is_anaphoric_ref = bool(re.search(r"\b(that|this|it)\b", lower)) and not parsed.dish_keywords
    parsed.is_same_restaurant = "same restaurant" in lower

    # 2. Classify Intent
    if any(p in lower for p in ["where is my order", "track order", "track my order", "order status"]):
        parsed.intent = AgentIntent.ORDER_TRACKING
        return parsed

    if "cancel" in lower and "order" in lower:
        parsed.intent = AgentIntent.ORDER_CANCELLATION
        return parsed

    if re.search(r"\b(view|show|check|see|what'?s in)\s+(my\s+)?cart\b", lower) or lower in ("my cart", "cart"):
        parsed.intent = AgentIntent.VIEW_CART
        return parsed

    if any(p in lower for p in ["remove", "delete from cart", "clear cart", "take off"]):
        parsed.intent = AgentIntent.REMOVE_FROM_CART
        return parsed

    if (
        "make it two" in lower
        or "make it 2" in lower
        or "make it three" in lower
        or "make it 3" in lower
        or "make it less spicy" in lower
        or re.search(r"\b(increase|decrease|change|update)\s+(the\s+)?quantity\b", lower)
        or "swap" in lower
        or re.search(r"\breplace\s+(that|it|the)\b", lower)
    ):
        parsed.intent = AgentIntent.MODIFY_CART
        return parsed

    confirm_phrases = ["confirm", "yes", "go ahead", "proceed", "place the order", "place order"]
    if has_pending_confirmation and any(
        lower == p or lower.startswith(p + " ") or lower.startswith(p + ",") or "confirm" in lower
        for p in confirm_phrases
    ):
        parsed.intent = AgentIntent.ORDER_CONFIRMATION
        return parsed

    if re.search(r"\b(place\s+(my\s+|the\s+)?order|checkout|preview\s+order|ready\s+to\s+order)\b", lower):
        parsed.intent = AgentIntent.ORDER_PREVIEW
        return parsed

    if (
        re.search(r"\b(tell me more|more about|details? (?:on|about|of)|what'?s in|describe)\b", lower)
        and (parsed.referenced_ordinal is not None or re.search(_ORDINAL_OR_REF, lower))
    ) or (
        re.search(r"\bshow\b", lower)
        and parsed.referenced_ordinal is not None
        and not re.search(r"\badd\b|\border\b|\bbuy\b", lower)
    ) or re.search(r"\b(which\s+one\s+is\s+)?(the\s+)?(cheaper|cheapest)\s*(one|option|dish|item)?(\s+here)?[?.!]*$", lower):
        parsed.intent = AgentIntent.CLARIFICATION
        return parsed

    # Explicit cart / order mutation (only when a specific dish or ordinal/anaphoric ref is present)
    has_add_verb = bool(re.search(r"\badd\b", lower) or re.search(r"\bput\b.*\bcart\b", lower))
    has_specific_target = bool(parsed.dish_keywords or parsed.referenced_ordinal is not None or parsed.is_anaphoric_ref)
    is_vague = any(re.search(rf"\b{w}\b", lower) for w in _VAGUE_DISH_MARKERS)

    if has_add_verb and has_specific_target and not is_vague:
        parsed.intent = AgentIntent.ADD_TO_CART
        return parsed

    has_explicit_order_verb = bool(
        re.search(r"^(order|get me|buy|send me)\b", lower)
        or re.search(r"\bplease\b[.!?]*$", lower)
        or re.search(r"\bfor two\b", lower)
        or re.search(r"\border\s+\d+\b", lower)
    )
    if has_explicit_order_verb and parsed.dish_keywords and not is_vague:
        parsed.intent = AgentIntent.ADD_TO_CART
        return parsed

    # Discovery & Search intents (ZERO cart mutations)
    has_restaurant_word = bool(re.search(r"\brestaurants?\b|\bplaces?\b|\bspots?\b", lower))
    has_menu_word = bool(re.search(r"\bmenu\b", lower))

    if has_menu_word or parsed.restaurant_id is not None or parsed.unmatched_restaurant_query is not None:
        parsed.intent = AgentIntent.MENU_DISCOVERY
        return parsed

    if any(p in lower for p in ["meat varieties", "meat variety", "meat categories", "meat category", "meat options", "food categories", "categories"]):
        parsed.intent = AgentIntent.FOOD_CATEGORY_DISCOVERY
        return parsed

    if parsed.food_category in ("dessert", "beverage"):
        parsed.intent = AgentIntent.FOOD_CATEGORY_DISCOVERY
        if has_prior_search and ("more" in lower or len(lower.split()) <= 4):
            parsed.is_followup_filter = True
        return parsed

    if parsed.cuisine and has_restaurant_word and not parsed.dish_keywords:
        parsed.intent = AgentIntent.CUISINE_DISCOVERY
        return parsed

    if has_restaurant_word and not parsed.dish_keywords:
        parsed.intent = AgentIntent.RESTAURANT_DISCOVERY
        return parsed

    if parsed.cuisine:
        parsed.intent = AgentIntent.CUISINE_DISCOVERY
        return parsed

    if parsed.dish_keywords:
        parsed.intent = AgentIntent.DISH_SEARCH
        return parsed

    if parsed.excluded_allergens:
        parsed.intent = AgentIntent.ALLERGEN_FILTER_SEARCH
        return parsed

    if parsed.food_category:
        parsed.intent = AgentIntent.FOOD_CATEGORY_DISCOVERY
        return parsed

    if parsed.max_eta is not None:
        parsed.intent = AgentIntent.ETA_FILTER_SEARCH
        if has_prior_search:
            parsed.is_followup_filter = True
        return parsed

    if any(w in lower for w in ["suggest", "recommend", "what should i eat", "ideas", "options", "tasty", "hungry", "craving", "something", "dinner", "lunch", "breakfast"]):
        parsed.intent = AgentIntent.DISH_RECOMMENDATION
        return parsed

    if parsed.max_price is not None:
        parsed.intent = AgentIntent.PRICE_FILTER_SEARCH
        if has_prior_search:
            parsed.is_followup_filter = True
        return parsed

    if parsed.spice_preference is not None:
        if any(w in lower for w in ["suggest", "recommend", "something", "dinner", "lunch", "breakfast", "dishes", "meals", "food"]):
            parsed.intent = AgentIntent.DISH_RECOMMENDATION
            if has_prior_search and not parsed.cuisine and not parsed.dish_keywords:
                parsed.is_followup_filter = True
        else:
            parsed.intent = AgentIntent.SPICE_FILTER_SEARCH
            if has_prior_search and len(lower.split()) <= 4:
                parsed.is_followup_filter = True
        return parsed

    if parsed.diet is not None:
        parsed.intent = AgentIntent.DIETARY_FILTER_SEARCH
        if has_prior_search and not parsed.cuisine and not parsed.dish_keywords and len(lower.split()) <= 4:
            parsed.is_followup_filter = True
        return parsed

    if any(w in lower for w in ["suggest", "recommend", "what should i eat", "ideas", "options", "tasty", "hungry", "craving", "dishes", "meals", "food", "lunch", "dinner", "dessert", "same restaurant"]):
        parsed.intent = AgentIntent.DISH_RECOMMENDATION
        return parsed

    parsed.intent = AgentIntent.CLARIFICATION
    return parsed
