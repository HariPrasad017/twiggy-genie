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
    "non-wich": "nonveg",
    "non wich": "nonveg",
    "nonwich": "nonveg",
    "non-wetch": "nonveg",
}

_ALLERGEN_WORDS = (
    "peanut", "peanuts", "p nut", "p-nut", "pnut", "groundnut",
    "dairy", "milk", "gluten", "wheat",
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


_SPOKEN_NUMS: dict[str, str] = {
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
}


def _normalize_restaurant_text(text: str) -> str:
    lower = re.sub(r"\s+", " ", text.strip().lower())
    lower = re.sub(r"['’]s\b", "", lower)
    lower = re.sub(r"\bchat\s+hub\b", "chaat hub", lower)
    # Normalize spoken number right after a restaurant prefix word (e.g. "chaat hub one" -> "chaat hub 1")
    for word, digit in _SPOKEN_NUMS.items():
        lower = re.sub(rf"\b([a-z]+\s+(?:hub|cafe|kitchen|corner|express|junction|co|house|point|bites|palace|bistro|darbar|dhaba))\s+{word}\b", rf"\1 {digit}", lower)
    return lower


def _match_restaurant_from_catalogue(
    message: str,
    user_city: Optional[str] = None,
) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """
    Resolve an explicit restaurant name from restaurants.json.
    Supports full names (e.g. 'Royal Co 19'), STT variants ('chat Hub one' -> 'Chaat Hub 1'),
    and unique city-scoped base names (e.g. 'Urban Junction' -> 'Urban Junction 109' in Bengaluru).
    Returns (restaurant_id, restaurant_name, unmatched_or_ambiguous_query_name).
    """
    cleaned = _normalize_restaurant_text(message)
    restaurants = _load_restaurants_catalogue()

    # 1. Exact full name match (longest first)
    for r in restaurants:
        if re.search(rf"\b{re.escape(r['name_lower'])}\b", cleaned):
            return r["id"], r["name"], None

    # 2. Check base-name (without trailing numeric suffix) matches conservatively
    base_map: dict[str, list[dict[str, str]]] = {}
    for r in restaurants:
        base = re.sub(r"\s+\d+$", "", r["name_lower"]).strip()
        if len(base) >= 5:
            base_map.setdefault(base, []).append(r)

    for base in sorted(base_map.keys(), key=len, reverse=True):
        if re.search(rf"\b{re.escape(base)}\b", cleaned):
            candidates = base_map[base]
            # Prefer user's city if provided
            if user_city:
                in_city = [c for c in candidates if c["city"].lower() == user_city.lower()]
                if len(in_city) == 1:
                    return in_city[0]["id"], in_city[0]["name"], None
                if len(in_city) > 1:
                    # Ambiguous within user's city — refuse to guess!
                    return None, None, base
            if len(candidates) == 1:
                return candidates[0]["id"], candidates[0]["name"], None
            # Multiple restaurants across cities and no unique city match -> ambiguous
            return None, None, base

    # 3. Check if user explicitly named a restaurant after "menu for/of/at", "in <name> menu", or "<name> menu"
    m_named = re.search(r"\bmenu\s+(?:for|of|at|from)\s+(?:the\s+)?([a-z0-9][a-z0-9\s\-&']{2,40})", cleaned)
    if not m_named:
        m_named = re.search(r"\b(?:in|from|at)\s+(?:the\s+)?([a-z0-9][a-z0-9\s\-&']{2,35}?)\s+menu\b", cleaned)
    if not m_named:
        m_named = re.search(r"\b([a-z0-9][a-z0-9\s\-&']{2,40})\s+menu\b", cleaned)
    if m_named:
        candidate = m_named.group(1).strip(" .?!'\"")
        candidate = re.sub(
            r"^(?:please\s+)?(?:show|display|open|get|give|find|view|check|see)(?:\s+me)?(?:\s+the|\s+a|\s+my)?\s+",
            "",
            candidate,
        ).strip(" .?!'\"")
        generic_refs = {
            "the", "this", "that", "their", "its", "restaurant", "restaurants",
            "same restaurant", "here", "available", "full", "dinner", "lunch",
            "nonveg", "non-veg", "non veg", "veg", "vegetarian", "jain", "eggetarian",
            "above", "current", "that restaurant", "the nonveg", "the veg",
            "the non-veg", "the non veg", "the vegetarian", "the jain",
            "non-veg food", "veg food", "non veg food", "spicy", "mild",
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
    confidence: float = 0.85
    city: Optional[str] = None
    cuisine: Optional[str] = None
    dish_name: Optional[str] = None
    dish_keywords: list[str] = field(default_factory=list)
    spelling_corrected_from: Optional[str] = None
    food_category: Optional[str] = None
    diet: Optional[str] = None
    jain: bool = False
    excluded_allergens: set[str] = field(default_factory=set)
    excluded_dishes: set[str] = field(default_factory=set)
    excluded_cuisines: set[str] = field(default_factory=set)
    is_full_menu: bool = False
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
    category_only: bool = False
    wants_all_items: bool = False
    is_short_ingredient_query: bool = False
    dish_variant: Optional[str] = None
    raw_add_dish_phrase: Optional[str] = None
    ranking_mode: Optional[str] = None  # "most_spicy" | "best"
    result_limit: Optional[int] = None
    requested_ordering_mode: Optional[str] = None  # "individual" | "mixed"
    member_label: Optional[str] = None
    bulk_mode: Optional[str] = None  # "all" | "first_n" | "last_n" | "indices" | "veg_only" | "nonveg_only" | "egg_only"
    bulk_count: Optional[int] = None
    bulk_indices: list[int] = field(default_factory=list)
    bulk_per_item_qty: int = 1
    is_correction_recovery: bool = False
    secondary_intent: Optional[str] = None
    is_conflict_followup: bool = False
    is_clear_consent: bool = False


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
    if re.search(r"\b(last|final|bottom)\s+(?:one|dish|item|option|choice)\b|\bthe\s+last\b|\blast\s+one\b|\blast\s+dish\b|\blast\s+item\b", lower):
        return -1
    if re.search(r"\b(first|1st|#1|option\s*1)\b", lower):
        return 0
    if re.search(r"\b(second|2nd|#2|option\s*2)\b", lower):
        return 1
    if re.search(r"\b(third|3rd|#3|option\s*3)\b", lower):
        return 2
    if re.search(r"\b(fourth|4th|#4|option\s*4)\b", lower):
        return 3
    if re.search(r"\b(fifth|5th|#5|option\s*5)\b", lower):
        return 4
    if re.search(r"\b(sixth|6th|#6|option\s*6)\b", lower):
        return 5
    return None


def parse_user_query(
    message: str,
    has_pending_confirmation: bool = False,
    has_prior_search: bool = False,
    user_city: Optional[str] = None,
    pending_clarification: Optional[str] = None,
) -> ParsedQuery:
    lower = re.sub(r"\s+", " ", message.strip().lower())
    # Normalize common STT/typing mistakes in food context
    if re.search(r"\b(veg|nonveg|non-veg|non veg|nonvegetarian|vegetarian|chicken|spicy|dairy|peanut|under|suggest|find|want|show)\b", lower):
        lower = re.sub(r"\bmales\b", "meals", lower)
    lower = re.sub(r"\bnon[\s\-]*(?:wich|wetch|witch|widge|vege)\b", "nonveg", lower)
    lower = re.sub(r"\b(show\s+(?:me\s+)?(?:the\s+|my\s+)?|view\s+(?:my\s+|the\s+)?|check\s+(?:my\s+|the\s+)?|what'?s\s+in\s+(?:my\s+|the\s+)?)card\b", r"\1cart", lower)
    parsed = ParsedQuery(intent=AgentIntent.CLARIFICATION)

    # 0. Slang / casual dismissal ("jk", "just kidding", "never mind")
    if lower in ("jk", "just kidding", "never mind", "nevermind", "nvm", "lol"):
        parsed.intent = AgentIntent.CLARIFICATION
        parsed.is_slang_jk = True
        return parsed

    # 0b. Complaint / meta-question ("why are you suggesting me veg?", "is that restaurant open?")
    if re.search(r"\bwhy\s+(are\s+you|did\s+you|r\s+u)\s+(suggesting|showing|recommending|giving)\b", lower):
        parsed.intent = AgentIntent.CLARIFICATION
        parsed.confidence = 0.94
        parsed.is_followup_filter = True
        return parsed

    if re.search(r"\bis\s+(that|this|the)\s+(restaurant|place)\s+open\b|\bis\s+it\s+open\b", lower):
        parsed.intent = AgentIntent.CLARIFICATION
        parsed.confidence = 0.94
        parsed.is_anaphoric_ref = True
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
        rid, rname, unmatched_rest = _match_restaurant_from_catalogue(message, user_city=user_city)
        parsed.restaurant_id = rid
        parsed.restaurant_name = rname
        parsed.unmatched_restaurant_query = unmatched_rest

    # Explicit city extraction (6 supported cities)
    city_map = {
        "bengaluru": "Bengaluru",
        "bangalore": "Bengaluru",
        "mumbai": "Mumbai",
        "delhi": "Delhi",
        "hyderabad": "Hyderabad",
        "chennai": "Chennai",
        "pune": "Pune",
    }
    for ck, cv in city_map.items():
        if re.search(rf"\b{ck}\b", lower):
            parsed.city = cv
            break

    # Normalize comma-separated numbers like "10,000" -> "10000" for price/budget extraction
    lower_nums = re.sub(r"(?<=\d),(?=\d{3}\b)", "", lower)

    # Price / budget (handles "under Rs.500", "₹10,000", "10000 rs", "to 7000", Tamil "₹300 kulla")
    m_price = re.search(
        r"(?:(?:under|below|within|max|to|budget(?:\s+of)?)\s*)?(?:rs\.?|inr|₹)\s*(\d{2,6})(?:\s+kulla)?|(\d{2,6})\s*(?:rs\.?|inr|₹|rupees?)|(?:under|below|within|max|to|budget(?:\s+of)?)\s+(\d{2,6})|(\d{2,6})\s*(?:rs\.?|inr|₹)?\s*kulla\b",
        lower_nums,
    )
    if m_price:
        parsed.max_price = float(m_price.group(1) or m_price.group(2) or m_price.group(3) or m_price.group(4))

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

    # Quantity (supports English, numeric, and Tamil "oru"/"rendu")
    m_qty = re.search(
        r"\b(\d{1,2})\s+(?:[a-z]+\s+){0,2}(?:biryani|dosa|idli|paneer|curry|rice|naan|roti|thali|noodles|pizza|burger|dessert|gulab|halwa)s?\b",
        lower,
    )
    if m_qty:
        parsed.quantity = int(m_qty.group(1))
    elif re.search(r"\b(?:add\s+)?(?:two|2)\s+of\s+(?:those|them|these|that|it)\b", lower):
        parsed.quantity = 2
    elif re.search(r"\b(?:add\s+)?(?:three|3)\s+of\s+(?:those|them|these|that|it)\b", lower):
        parsed.quantity = 3
    elif "for two" in lower or "for 2" in lower or "make it two" in lower or "make it 2" in lower or re.search(r"\brendu\b", lower):
        parsed.quantity = 2
    elif "for three" in lower or "make it three" in lower or "make it 3" in lower:
        parsed.quantity = 3
    elif re.search(r"\btwo\b", lower) and re.search(r"\b(add|order|get)\b", lower):
        parsed.quantity = 2
    elif re.search(r"\bthree\b", lower) and re.search(r"\b(add|order|get)\b", lower):
        parsed.quantity = 3
    elif re.search(r"\boru\b", lower):
        parsed.quantity = 1

    # Mixed / Family ordering mode detection
    if re.search(
        r"\b(?:switch\s+to\s+individual(?:\s+mode|\s+ordering)?|individual\s+(?:mode|ordering)|only\s+for\s+me)\b",
        lower,
    ):
        parsed.requested_ordering_mode = "individual"
    elif re.search(
        r"\b(?:switch\s+to\s+(?:family|mixed)(?:\s+mode|\s+ordering)?|(?:family|mixed)\s+(?:mode|ordering)|ordering\s+for\s+(?:my\s+)?family|both\s+veg(?:etarians?)?\s+and\s+non[\s\-]?veg(?:etarians?)?|veg\s+and\s+non[\s\-]?veg\s+(?:dishes|items|options|together)|order\s+for\s+(?:\d+|two|three|four|five|six|several)\s+people)\b",
        lower,
    ):
        parsed.requested_ordering_mode = "mixed"

    # Optional family member attribution: "add chicken biryani for my brother" / "for dad" / "for mom"
    m_member = re.search(
        r"\bfor\s+(?:my\s+)?(dad|father|mom|mother|brother|sister|wife|husband|son|daughter|kid|kids|child|parents|friend|grandpa|grandma|uncle|aunt)\b",
        lower,
    )
    if m_member:
        parsed.member_label = m_member.group(1).title()

    # Diet & Jain
    if parsed.requested_ordering_mode == "mixed":
        # In mixed/family mode request, do not restrict to only veg or only nonveg.
        parsed.diet = None
    elif "jain" in lower:
        parsed.jain = True
        parsed.diet = "jain"
    elif "eggetarian" in lower:
        parsed.diet = "eggetarian"
    elif "non-veg" in lower or "nonveg" in lower or "non veg" in lower or "nonvegetarian" in lower or "non-vegetarian" in lower:
        parsed.diet = "nonveg"
    elif "vegetarian" in lower or re.search(r"\bveg\b", lower):
        parsed.diet = "veg"

    # Explicit negative dish/ingredient/cuisine exclusions
    # Handles: "no biryani", "other than chicken", "other than indian", "don't want fish",
    # "without chicken", "except chicken", "exclude masala dosa", "non-indian", "don't show biryani again"
    lower_for_dish = lower
    lower_for_cuisine = lower
    # Strip matched restaurant name BEFORE food category / cuisine / dish extraction so e.g.
    # "Show me the menu of Sweet Corner 85" never triggers food_category="dessert".
    if parsed.restaurant_name:
        r_pat = rf"\b{re.escape(parsed.restaurant_name.lower())}\b"
        lower_for_dish = re.sub(r_pat, " ", lower_for_dish)
        lower_for_cuisine = re.sub(r_pat, " ", lower_for_cuisine)
    _base_dish_vocab, _ = _load_dish_vocabulary()
    _neg_dish_nouns = (
        "biryani", "dosa", "idli", "paneer", "sambar", "noodles", "fried rice",
        "manchurian", "curry", "paratha", "roti", "naan", "halwa", "brownie", "vada",
        "pulao", "khichdi", "salad", "bowl", "tikka", "masala",
        "chicken", "fish", "mutton", "lamb", "prawn", "shrimp", "seafood", "egg",
    )
    if re.search(r"\bnon[\s\-]+indian\b", lower):
        parsed.excluded_cuisines.add("Indian")
        lower_for_cuisine = re.sub(r"\bnon[\s\-]+indian\b", " ", lower_for_cuisine)

    _neg_targets = re.findall(
        r"\b(?:no|not|without|except|other\s+than|anything\s+but|anything\s+except|don't\s+show|do\s+not\s+show|don't\s+want|do\s+not\s+want|skip|exclude)\s+(?:more\s+)?([a-z][a-z\s]{2,25}?)(?=\s*(?:[.,;!?]|$|under|below|in|and|or|please|again|i\s+want|research|suggest|show|give|find|dishes?|food|meals?|options?))",
        lower,
    )
    for raw_target in _neg_targets:
        tgt = raw_target.strip()
        if any(a in tgt for a in ("peanut", "p nut", "p-nut", "dairy", "milk", "gluten", "soy", "shellfish", "tree nut")):
            continue
        if tgt in ("restaurants", "restaurant", "temporary", "problem", "more of that cuisine", "that", "spicy", "mild"):
            continue
        if tgt in ("indian", "south indian", "north indian"):
            canon = KNOWN_CUISINES.get(tgt, tgt.title())
            parsed.excluded_cuisines.add(canon)
            lower_for_cuisine = re.sub(rf"\b{re.escape(tgt)}\b", " ", lower_for_cuisine)
            continue
        if tgt in KNOWN_CUISINES:
            parsed.excluded_cuisines.add(KNOWN_CUISINES[tgt])
            lower_for_cuisine = re.sub(rf"\b{re.escape(tgt)}\b", " ", lower_for_cuisine)
        if tgt in _base_dish_vocab or tgt in _neg_dish_nouns or any(tgt.endswith(f" {n}") for n in _neg_dish_nouns):
            parsed.excluded_dishes.add(tgt)
            if tgt == "biryani":
                parsed.excluded_cuisines.add("Biryani")
            lower_for_dish = re.sub(rf"\b{re.escape(tgt)}\b", " ", lower_for_dish)

    # Also strip trailing negated single noun like "other than chicken" or "other than indian"
    for m_other in re.finditer(r"\b(?:other\s+than|except|without|exclude)\s+(chicken|fish|mutton|lamb|prawn|seafood|egg|biryani|dosa|paratha|indian|south\s+indian|north\s+indian|chinese)\b", lower):
        tgt = re.sub(r"\s+", " ", m_other.group(1).strip())
        if tgt in ("indian", "south indian", "north indian", "chinese"):
            parsed.excluded_cuisines.add(KNOWN_CUISINES.get(tgt, tgt.title()))
            lower_for_cuisine = re.sub(rf"\b{re.escape(tgt)}\b", " ", lower_for_cuisine)
        else:
            parsed.excluded_dishes.add(tgt)
            lower_for_dish = re.sub(rf"\b{re.escape(tgt)}\b", " ", lower_for_dish)
    if "full menu" in lower or "complete menu" in lower or "entire menu" in lower:
        parsed.is_full_menu = True

    # Allergens (extract ALL mentioned allergens, including hyphenated e.g. "peanut-free" and Tamil "illama"/"vendam")
    for word in _ALLERGEN_WORDS:
        pat = rf"(?:without|no|allergic to|allergy to|free)[\s\-]+{word}s?|{word}s?[\s\-]+(?:free|illama|illaama|vendam)"
        if re.search(pat, lower):
            parsed.excluded_allergens.add(normalize_allergen(word))
            lower_for_dish = re.sub(pat, " ", lower_for_dish)

    # Cuisine (match longest keys first on lower_for_cuisine so negated cuisines are never selected)
    for key in sorted(KNOWN_CUISINES.keys(), key=len, reverse=True):
        canonical = KNOWN_CUISINES[key]
        if key in ("dessert", "desserts"):
            continue
        if canonical in parsed.excluded_cuisines:
            continue
        if re.search(rf"\b{re.escape(key)}\b", lower_for_cuisine):
            if key == "biryani" and "restaurant" not in lower_for_cuisine and "cuisine" not in lower_for_cuisine:
                continue
            parsed.cuisine = canonical
            if key in ("chineese", "chines", "japaneese", "japanes", "westren", "italain", "italien", "continetal", "mexcan"):
                parsed.spelling_corrected_from = key
            break

    # Food / Dish Category (respect excluded_dishes so "other than chicken" never sets food_category="chicken")
    if any(re.search(rf"\b{w}\b", lower_for_dish) for w in ["dessert", "desserts", "sweet", "sweets", "mithai"]):
        parsed.food_category = "dessert"
        if parsed.cuisine is None and any(w in lower_for_dish for w in ["dessert", "desserts"]):
            parsed.cuisine = "Desserts"
    elif any(re.search(rf"\b{w}\b", lower_for_dish) for w in ["beverage", "beverages", "drink", "drinks", "chai", "tea", "coffee", "juice", "lassi", "smoothie", "shake", "soda", "cola"]):
        parsed.food_category = "beverage"
    elif any(p in lower for p in ["meat varieties", "meat variety", "meat categories", "meat category", "meat options", "meat dishes", "non-veg", "nonveg", "non veg"]):
        parsed.food_category = "nonveg"
    elif any(w in lower_for_dish for w in ["seafood", "fish"]):
        parsed.food_category = "seafood"
        if parsed.cuisine is None and "seafood" in lower_for_dish:
            parsed.cuisine = "Seafood"
    elif "chicken" in lower_for_dish and "chicken" not in parsed.excluded_dishes:
        parsed.food_category = "chicken"
    elif ("mutton" in lower_for_dish or "lamb" in lower_for_dish) and "mutton" not in parsed.excluded_dishes:
        parsed.food_category = "mutton"
    elif "eggetarian" in lower or "egg dishes" in lower_for_dish:
        parsed.food_category = "egg"

    # Dish matching from actual dataset (restaurant name already stripped above)
    dish_name, dish_kws, typo_src = _match_dish_from_catalogue(lower_for_dish)
    parsed.dish_name = dish_name
    parsed.dish_keywords = dish_kws
    if typo_src and not parsed.spelling_corrected_from:
        parsed.spelling_corrected_from = typo_src

    # Variant extraction (Regular / Large / Special / Combo)
    m_var = re.search(r"\b(regular|large|special|combo)\b", lower_for_dish)
    if m_var:
        parsed.dish_variant = m_var.group(1).lower()

    # Raw dish phrase for explicit "add <phrase> to cart" validation (prevents silent fuzzy substitution)
    m_add_phrase = re.search(
        r"\b(?:add|at)\s+(?:the\s+|a\s+|an\s+)?([a-z0-9][a-z0-9\s\-&()]{1,45}?)\s+(?:to|in|into)\s+(?:the\s+|my\s+)?cart\b",
        lower,
    )
    if m_add_phrase:
        cand_phrase = re.sub(
            r"\bfor\s+(?:my\s+)?(dad|father|mom|mother|brother|sister|wife|husband|son|daughter|kid|kids|child|parents|friend|grandpa|grandma|uncle|aunt)\b",
            "",
            m_add_phrase.group(1),
        ).strip()
        cand_phrase = re.sub(r"\s+", " ", cand_phrase)
        if cand_phrase and resolve_ordinal_index(cand_phrase) not in (-1, 0, 1, 2, 3, 4, 5):
            parsed.raw_add_dish_phrase = cand_phrase

    # References
    parsed.referenced_ordinal = resolve_ordinal_index(lower)
    parsed.is_cheaper_ref = bool(re.search(r"\b(cheaper|cheapest)\b", lower))
    parsed.is_anaphoric_ref = bool(re.search(r"\b(that|this|it|those|them|these)\b", lower)) and not parsed.dish_keywords
    parsed.is_same_restaurant = "same restaurant" in lower

    # Bulk selection extraction ("add all four", "first three dishes", "last two dishes", "dishes 2 and 4", "two of each")
    _WORD_NUMS = {
        "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
        "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    }
    def _to_int(tok: str) -> Optional[int]:
        t = tok.strip().lower()
        if t.isdigit():
            return int(t)
        return _WORD_NUMS.get(t)

    m_each = re.search(r"\b(\d+|one|two|three|four|five)\s+of\s+each\b", lower)
    if m_each:
        parsed.bulk_per_item_qty = _to_int(m_each.group(1)) or 1
        parsed.bulk_mode = "all"

    m_first_n = re.search(r"\bfirst\s+(\d+|two|three|four|five|six)\s+(?:dishes?|items?|options?|ones?)?\b", lower)
    m_last_n = re.search(r"\blast\s+(\d+|two|three|four|five|six)\s+(?:dishes?|items?|options?|ones?)?\b", lower)
    m_multi_idx = re.findall(r"\b(?:dishes?|items?|options?|#)?\s*(\d+|first|second|third|fourth|fifth|sixth|1st|2nd|3rd|4th|5th|6th)\b", lower)

    if m_first_n:
        parsed.bulk_mode = "first_n"
        parsed.bulk_count = _to_int(m_first_n.group(1))
        parsed.referenced_ordinal = None
    elif m_last_n:
        parsed.bulk_mode = "last_n"
        parsed.bulk_count = _to_int(m_last_n.group(1))
        parsed.referenced_ordinal = None
    elif re.search(r"\b(?:dishes?|items?|options?)\s+\d+(?:\s*(?:,|and)\s*\d+)+\b", lower) or re.search(
        r"\b(?:first|second|third|fourth|fifth|sixth|1st|2nd|3rd|4th|5th|6th)\s+and\s+(?:the\s+)?(?:first|second|third|fourth|fifth|sixth|1st|2nd|3rd|4th|5th|6th)\b",
        lower,
    ):
        idx_map = {
            "first": 0, "1st": 0,
            "second": 1, "2nd": 1,
            "third": 2, "3rd": 2,
            "fourth": 3, "4th": 3,
            "fifth": 4, "5th": 4,
            "sixth": 5, "6th": 5,
        }
        picked: list[int] = []
        for tok in m_multi_idx:
            t_low = tok.lower().strip()
            idx_val: Optional[int] = (int(t_low) - 1) if t_low.isdigit() else idx_map.get(t_low)
            if idx_val is not None and idx_val not in picked:
                picked.append(idx_val)
        if len(picked) >= 2:
            parsed.bulk_mode = "indices"
            parsed.bulk_indices = picked
            parsed.referenced_ordinal = None
    elif re.search(r"\ball\s+(?:the\s+)?(?:veg(?:etarian)?)\s+(?:dishes?|items?|options?)\b", lower):
        parsed.bulk_mode = "veg_only"
    elif re.search(r"\ball\s+(?:the\s+)?(?:non[\s\-]?veg(?:etarian)?)\s+(?:dishes?|items?|options?)\b", lower):
        parsed.bulk_mode = "nonveg_only"
    elif re.search(r"\ball\s+(?:the\s+)?(?:egg(?:etarian)?)\s+(?:dishes?|items?|options?)\b", lower):
        parsed.bulk_mode = "egg_only"
    elif re.search(
        r"\b(?:add|order|remove|delete|clear|empty)\s+(?:all|every)\s+(?:the\s+|these\s+|those\s+)?(?:(\d+|two|three|four|five|six)\s+)?(?:dishes?|items?|options?|food|meals?|of\s+them|from\s+(?:this|the|my)\s+(?:list|menu|cart))?\b|\b(?:add|remove)\s+everything\b|\b(?:clear|empty)\s+(?:the\s+|my\s+)?cart\b|\b(?:add|remove)\s+(?:the|those|these)\s+(?:dishes|items|food)\b|\ball\s+(?:the\s+|these\s+|those\s+)?(?:dishes?|items?|food)\b|\bevery\s+dish\s+from\s+this\s+list\b",
        lower,
    ):
        parsed.bulk_mode = "all"
        m_all_cnt = re.search(r"\ball\s+(?:the\s+)?(\d+|two|three|four|five|six)\b", lower)
        if m_all_cnt:
            parsed.bulk_count = _to_int(m_all_cnt.group(1))
    elif re.search(r"\bremove\s+last\s+(?:dishes?|items?|ones?)\b", lower):
        parsed.bulk_mode = "last_n"
        parsed.bulk_count = 1
        parsed.referenced_ordinal = None
    if parsed.bulk_mode:
        parsed.raw_add_dish_phrase = None

    # Quantity for single-item removal like "Remove 2 Medu Vada"
    m_rem_qty = re.search(r"\bremove\s+(\d{1,2})\s+[a-z]", lower)
    if m_rem_qty:
        parsed.quantity = int(m_rem_qty.group(1))

    if re.search(r"\b(?:do\s+what\s+i\s+asked|i\s+told\s+you\s+to|i\s+asked\s+you\s+to)\b", lower):
        parsed.is_correction_recovery = True

    # Short single-word ingredient/item queries ("soup", "garlic")
    if lower in ("soup", "soups"):
        parsed.intent = AgentIntent.DISH_SEARCH
        parsed.dish_name = "soup"
        parsed.dish_keywords = ["soup"]
        parsed.is_short_ingredient_query = True
        parsed.confidence = 0.90
        return parsed
    if lower in ("garlic",):
        parsed.intent = AgentIntent.CLARIFICATION
        parsed.dish_name = "garlic"
        parsed.is_short_ingredient_query = True
        parsed.confidence = 0.90
        return parsed

    # Category-only / variety listing flags
    no_dishes_requested = bool(
        re.search(r"\bdon'?t\s+show\s+(?:the\s+)?(?:food|dishes?|items?)\b|\bwithout\s+(?:showing\s+)?(?:the\s+)?(?:food|dishes?|items?)\b|\bjust\s+(?:tell|list|show)\s+(?:me\s+)?(?:the\s+)?(?:variet(?:y|ies)|categor(?:y|ies)|cuisines?|types?)\b|\bonly\s+(?:the\s+)?(?:variet(?:y|ies)|categor(?:y|ies)|cuisines?)\b", lower)
    )
    asks_varieties = bool(
        re.search(r"\b(?:variet(?:y|ies)|food\s+categories|categories|what\s+types?\s+of|which\s+cuisines?|what\s+cuisines?|available\s+cuisines?)\b", lower)
    )
    if no_dishes_requested or asks_varieties:
        parsed.category_only = True
    if re.search(r"\b(?:all\s+(?:the\s+)?(?:items?|dishes?|options?|veg(?:etarian)?\s+dishes?|non[\s\-]?veg(?:etarian)?\s+dishes?)|what\s+are\s+all\s+the\s+items?)\b", lower):
        parsed.wants_all_items = True

    # Recommendation cardinality & ranking modes ("most spiciest dish", "only one best non veg dish")
    if re.search(r"\b(?:most\s+spic(?:y|iest)|spiciest|hottest)\b", lower):
        parsed.ranking_mode = "most_spicy"
        parsed.spice_preference = "spicy"
        parsed.result_limit = 1
    elif re.search(r"\b(?:only\s+(?:one|1)|just\s+(?:one|1)|single\s+best|one\s+best)\b", lower):
        parsed.ranking_mode = "best"
        parsed.result_limit = 1
    elif re.search(r"\b(?:best\s+(?:veg|nonveg|non-veg|non\s+veg|dish|option|item))\b", lower):
        parsed.ranking_mode = "best"

    # 2. Classify Intent
    if any(
        p in lower
        for p in [
            "where is my order",
            "where is my food",
            "track order",
            "track my order",
            "track the order",
            "order status",
            "status of order",
            "status of my order",
            "status of the order",
            "status about the order",
            "status about my order",
            "order details",
            "details about the order",
            "details about my order",
            "details of the order",
            "details of my order",
            "honor details",
            "honour details",
            "processed order",
            "processed orders",
            "show my orders",
            "show orders",
            "my orders",
            "has my order been delivered",
            "check my latest order",
            "latest order",
            "previous order",
            "last order",
        ]
    ):
        parsed.intent = AgentIntent.ORDER_TRACKING
        parsed.confidence = 0.96
        return parsed

    if "cancel" in lower and "order" in lower:
        parsed.intent = AgentIntent.ORDER_CANCELLATION
        return parsed

    # Budget / order-limit profile update (checked before VIEW_CART / ORDER_PREVIEW so compound
    # requests like "change my budget to 10000 and show my cart" execute both safely)
    if re.search(
        r"\b(?:change|set|update|increase|decrease|raise|lower|make)\s+(?:my\s+|the\s+)?(?:budget|order\s+limit|spending\s+limit|meal\s+budget)\b",
        lower,
    ):
        parsed.intent = AgentIntent.BUDGET_UPDATE
        parsed.confidence = 0.95
        if re.search(r"\b(?:show|view|check)\s+(?:my\s+|the\s+)?cart\b", lower):
            parsed.secondary_intent = AgentIntent.VIEW_CART.value
        elif re.search(r"\b(?:place\s+(?:my\s+|the\s+)?order|prepare\s+checkout|checkout|preview\s+(?:my\s+|the\s+)?order)\b", lower):
            parsed.secondary_intent = AgentIntent.ORDER_PREVIEW.value
        return parsed

    if (
        re.search(r"\b(view|show|check|see|what'?s in)\s+(me\s+)?(my\s+|the\s+)?cart\b", lower)
        or re.search(r"\bcart\s+details?\b|\bdetails?\s+(?:of|about)\s+(?:my\s+|the\s+)?cart\b", lower)
        or lower in ("my cart", "cart", "card", "my card")
    ):
        parsed.intent = AgentIntent.VIEW_CART
        return parsed

    is_negated_or_hypothetical_remove = bool(
        re.search(
            r"\b(?:do\s+not|don't|without|never|should\s+i|would\s+i|could\s+i|what\s+happens\s+if\s+i|what\s+if\s+i)\s+(?:remove|delete|clear|empty|take\s+off)\b",
            lower,
        )
    )
    if is_negated_or_hypothetical_remove:
        parsed.intent = AgentIntent.CLARIFICATION
        parsed.confidence = 0.94
        return parsed

    if any(
        p in lower for p in ["remove", "delete from cart", "clear cart", "clear my cart", "clear the cart", "empty cart", "empty my cart", "empty the cart", "take off"]
    ):
        parsed.intent = AgentIntent.REMOVE_FROM_CART
        parsed.confidence = 0.95
        return parsed

    if (
        "make it two" in lower
        or "make it 2" in lower
        or "make it three" in lower
        or "make it 3" in lower
        or "make it less spicy" in lower
        or re.search(r"\b(increase|decrease|change|update)\s+(the\s+|its\s+)?quantity\b", lower)
        or "swap" in lower
        or re.search(r"\breplace\s+(that|it|the)\b", lower)
    ):
        parsed.intent = AgentIntent.MODIFY_CART
        return parsed

    # Pending clarification resolution (strictly scoped so unrelated queries are never captured)
    if pending_clarification == "budget_amount":
        if lower in ("cancel", "never mind", "nevermind", "skip", "no", "stop"):
            parsed.intent = AgentIntent.CLARIFICATION
            parsed.is_slang_jk = True
            return parsed
        m_bare = re.fullmatch(r"(?:rs\.?|inr|₹)?\s*(\d{2,6})\s*(?:rs\.?|inr|₹|rupees?)?", lower_nums)
        if m_bare:
            parsed.intent = AgentIntent.BUDGET_UPDATE
            parsed.max_price = float(m_bare.group(1))
            parsed.confidence = 0.97
            return parsed

    if pending_clarification == "cart_restaurant_conflict":
        if re.search(r"\b(?:clear|empty|replace|reset)\s+(?:the\s+|my\s+|existing\s+|old\s+)?cart\b|\byes,?\s*clear\b", lower):
            parsed.intent = AgentIntent.ADD_TO_CART
            parsed.is_clear_consent = True
            parsed.is_conflict_followup = True
            parsed.confidence = 0.95
            return parsed
        if lower in ("add now", "do it", "continue", "go ahead", "proceed", "yes", "ok", "okay"):
            parsed.intent = AgentIntent.ADD_TO_CART
            parsed.is_conflict_followup = True
            parsed.confidence = 0.95
            return parsed

    # Checkout/preview-only phrases never auto-place an order even when a preview is pending
    if re.search(r"\b(checkout|let'?s\s+checkout|proceed\s+with\s+checkout|proceed\s+to\s+checkout|preview\s+(?:my\s+|the\s+)?order|process\s+(?:my\s+|the\s+)?order|complete\s+(?:my\s+|the\s+)?order|finish\s+ordering|(?:i\s+am\s+)?ready\s+to\s+order)\b", lower):
        parsed.intent = AgentIntent.ORDER_PREVIEW
        parsed.confidence = 0.94
        return parsed

    confirm_phrases = ["confirm", "yes", "ok", "okay", "sure", "go ahead", "proceed", "place the order", "place order", "place my order", "now place the order"]
    if has_pending_confirmation and (
        any(
            lower == p or lower.startswith(p + " ") or lower.startswith(p + ",") or "confirm" in lower
            for p in confirm_phrases
        )
        or re.search(
            r"\b(?:i\s+)?(?:acknowledge|explicitly\s+approve|approve|understand\s+(?:the\s+)?high[\s\-]?value|want\s+to\s+proceed|now\s+place\s+(?:my\s+|the\s+)?order)\b",
            lower,
        )
    ):
        parsed.intent = AgentIntent.ORDER_CONFIRMATION
        return parsed

    # Generic confirm / checkout / preview phrases when NO preview is pending yet ->
    # route to ORDER_PREVIEW (two-phase confirmation is NEVER bypassed).
    if (
        re.search(r"\b(place\s+(my\s+|the\s+)?order)\b", lower)
        or re.search(r"\bconfirm\s+(?:my\s+|the\s+|that\s+)?(?:order|cart)\b", lower)
        or lower in ("confirm", "confirm order", "okay confirm the order", "ok confirm the order")
    ):
        parsed.intent = AgentIntent.ORDER_PREVIEW
        parsed.confidence = 0.94
        return parsed

    if (
        re.search(r"\b(tell me more|more about|details? (?:on|about|of)|what'?s in|describe)\b", lower)
        and (parsed.referenced_ordinal is not None or re.search(_ORDINAL_OR_REF, lower))
    ) or (
        re.search(r"\bshow\b", lower)
        and parsed.referenced_ordinal is not None
        and not re.search(r"\badd\b|\border\b|\bbuy\b|\bcart\b", lower)
    ) or re.search(r"\b(which\s+one\s+is\s+)?(the\s+)?(cheaper|cheapest)\s*(one|option|dish|item)?(\s+here)?[?.!]*$", lower):
        parsed.intent = AgentIntent.CLARIFICATION
        return parsed

    # Explicit cart / order mutation (strict precedence over MENU_DISCOVERY and DISH_RECOMMENDATION;
    # negated or hypothetical requests must NOT mutate the cart).
    is_negated_or_hypothetical_add = bool(
        re.search(r"\b(?:don'?t|do\s+not|never|should\s+i|what\s+if\s+i|would\s+i)\s+add\b", lower)
    )
    has_add_verb = bool(
        re.search(r"\badd\b", lower)
        or re.search(r"\bput\b.*\bcart\b", lower)
        or re.search(r"\bat\s+the\s+(?:last|first|second|third|fourth|fifth|sixth|\d+(?:st|nd|rd|th))\b.*\bcart\b", lower)
    ) and not is_negated_or_hypothetical_add
    has_explicit_bulk_or_ordinal = bool(parsed.bulk_mode is not None or parsed.referenced_ordinal is not None)
    has_specific_target = bool(
        parsed.dish_keywords
        or parsed.raw_add_dish_phrase
        or parsed.referenced_ordinal is not None
        or parsed.bulk_mode is not None
        or parsed.is_anaphoric_ref
    )
    is_vague = (
        any(re.search(rf"\b{w}\b", lower) for w in _VAGUE_DISH_MARKERS)
        and not has_explicit_bulk_or_ordinal
    )

    if has_add_verb and has_specific_target and not is_vague:
        parsed.intent = AgentIntent.ADD_TO_CART
        parsed.confidence = 0.95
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
    has_negated_restaurant = bool(re.search(r"\bnot\s+(?:the\s+)?restaurants?\b|\binstead\s+of\s+restaurants?\b|\bno\s+restaurants?\b", lower))
    has_restaurant_word = bool(re.search(r"\brestaurants?\b|\bplaces?\b|\bspots?\b", lower)) and not has_negated_restaurant
    has_menu_word = bool(re.search(r"\bmenu\b", lower))

    if parsed.requested_ordering_mode and not parsed.dish_keywords and not parsed.restaurant_id and not has_add_verb and not has_menu_word:
        if "both" in lower or "show" in lower or "dishes" in lower or "items" in lower:
            parsed.intent = AgentIntent.DISH_RECOMMENDATION
        else:
            parsed.intent = AgentIntent.CLARIFICATION
        parsed.confidence = 0.95
        return parsed

    if has_menu_word or parsed.restaurant_id is not None or parsed.unmatched_restaurant_query is not None:
        # "Show me the non-veg menu" (no specific restaurant) -> browse eligible non-veg dishes directly!
        if (
            parsed.restaurant_id is None
            and parsed.unmatched_restaurant_query is None
            and (parsed.diet in ("veg", "nonveg", "jain", "eggetarian") or parsed.food_category in ("nonveg", "dessert"))
        ):
            parsed.intent = AgentIntent.DISH_RECOMMENDATION
            parsed.confidence = 0.92
            return parsed
        parsed.intent = AgentIntent.MENU_DISCOVERY
        return parsed

    if (
        (parsed.excluded_dishes or parsed.excluded_cuisines)
        and not parsed.dish_keywords
        and not re.search(r"\badd\b|\border\b", lower)
    ) or re.search(
        r"\b(more\s+(?:[a-z]+\s+){0,3}(?:recommendations?|dishes?|options?|meals?|items?)|show\s+more|give\s+me\s+more|other\s+options?|different\s+dishes?|different\s+food|something\s+else|remaining\s+dishes?)\b",
        lower,
    ):
        parsed.intent = AgentIntent.DISH_RECOMMENDATION
        parsed.is_followup_filter = True
        parsed.confidence = 0.92
        return parsed

    # Generic dish continuation phrases ("give me the dishes", "show me the dishes", "display those dishes",
    # "which dishes are available", "let me see the dishes")
    if re.search(
        r"^(?:please\s+)?(?:give\s+me|show\s+me|show|display|let\s+me\s+see|which)\s+(?:the\s+|those\s+|these\s+)?dishes(?:\s+are\s+available)?[?.!]*$",
        lower,
    ):
        if has_prior_search:
            parsed.intent = AgentIntent.DISH_RECOMMENDATION
            parsed.is_followup_filter = True
            parsed.confidence = 0.93
        else:
            parsed.intent = AgentIntent.CLARIFICATION
            parsed.confidence = 0.88
        return parsed

    if has_negated_restaurant and any(w in lower for w in ("dish", "dishes", "meal", "meals", "food", "option", "options")):
        parsed.intent = AgentIntent.DISH_RECOMMENDATION
        parsed.is_followup_filter = True
        parsed.confidence = 0.94
        return parsed

    if parsed.category_only:
        parsed.intent = AgentIntent.FOOD_CATEGORY_DISCOVERY
        parsed.confidence = 0.94
        return parsed

    if any(p in lower for p in ["meat varieties", "meat variety", "meat categories", "meat category", "meat options", "food categories", "categories"]):
        parsed.intent = AgentIntent.FOOD_CATEGORY_DISCOVERY
        parsed.category_only = True
        return parsed

    if parsed.wants_all_items and parsed.diet is not None:
        parsed.intent = AgentIntent.DIETARY_FILTER_SEARCH
        parsed.confidence = 0.92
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
        # Only treat as a follow-up refinement if the message is short/price-only (not a fresh diet+spice+dish request)
        if has_prior_search and parsed.diet is None and parsed.spice_preference is None and len(lower.split()) <= 4:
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
