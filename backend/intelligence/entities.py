"""
Commerce Intelligence Layer — Entity Extractor
backend/intelligence/entities.py

Deterministic extraction of structured commerce entities from free text.
No ML model. Pure regex + lookup tables.

Handles:
- Price (INR, Rs, ₹, k, thousand, lakh — with contextual direction)
- Category (canonical mapping)
- Brand (known brand list)
- Product name (fuzzy match, optionally against live catalog)
- RAM / storage (GB / TB)
- Discount percent
- Quantity
- Use case / preference keywords
- Color

Inference time target: <1ms
"""
from __future__ import annotations

import re
import json
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Optional


# ── Canonical mappings ─────────────────────────────────────────────────────────

CATEGORY_MAP: dict[str, str] = {
    # Laptops
    "laptop": "Laptops", "laptops": "Laptops", "notebook": "Laptops",
    "notebooks": "Laptops", "computer": "Laptops", "computers": "Laptops",
    "ultrabook": "Laptops", "pc": "Laptops", "macbook": "Laptops",
    # Audio
    "earbuds": "Audio", "earbud": "Audio", "headphone": "Audio",
    "headphones": "Audio", "earphone": "Audio", "earphones": "Audio",
    "headset": "Audio", "speaker": "Audio", "speakers": "Audio",
    "audio": "Audio", "tws": "Audio", "airpod": "Audio", "airpods": "Audio",
    "neckband": "Audio", "iem": "Audio",
    # Wearables
    "watch": "Wearables", "smartwatch": "Wearables", "wearable": "Wearables",
    "wearables": "Wearables", "fitness": "Wearables", "tracker": "Wearables",
    "band": "Wearables", "fitband": "Wearables",
    # Phones
    "phone": "Phones", "phones": "Phones", "smartphone": "Phones",
    "mobile": "Phones", "android": "Phones", "iphone": "Phones",
    # Accessories
    "keyboard": "Accessories", "mouse": "Accessories", "webcam": "Accessories",
    "charger": "Accessories", "cable": "Accessories", "hub": "Accessories",
    "monitor": "Accessories", "display": "Accessories", "stand": "Accessories",
    "bag": "Accessories", "backpack": "Accessories", "case": "Accessories",
    "screen protector": "Accessories",
    # Lighting
    "lamp": "Lighting", "light": "Lighting", "led": "Lighting",
    "desk lamp": "Lighting", "study lamp": "Lighting",
}

BRAND_MAP: dict[str, str] = {
    "nova": "Nova", "novabook": "Nova",
    "sonic": "SonicPods", "sonicpods": "SonicPods",
    "fitpulse": "FitPulse",
    "deskrise": "DeskRise",
    "arclight": "ArcLight", "arc light": "ArcLight",
    "vibegear": "VibeGear", "vibe gear": "VibeGear",
    "typex": "TypeX", "type x": "TypeX",
    "nexlink": "NexLink", "nex link": "NexLink",
    "apple": "Apple", "samsung": "Samsung", "sony": "Sony",
    "lg": "LG", "hp": "HP", "dell": "Dell", "lenovo": "Lenovo",
    "asus": "Asus", "acer": "Acer", "msi": "MSI", "boAt": "boAt",
    "boat": "boAt", "jbl": "JBL", "bose": "Bose", "sennheiser": "Sennheiser",
    "oneplus": "OnePlus", "one plus": "OnePlus",
    "mi": "Xiaomi", "xiaomi": "Xiaomi", "redmi": "Xiaomi",
}

USE_CASE_KEYWORDS: dict[str, str] = {
    "programming": "programming", "coding": "programming",
    "developer": "programming", "development": "programming",
    "gaming": "gaming", "gamer": "gaming", "games": "gaming",
    "travel": "travel", "travelling": "travel", "portable": "travel",
    "student": "student", "college": "student", "school": "student",
    "office": "office", "work": "office", "business": "office",
    "content creation": "content_creation", "video editing": "content_creation",
    "photo editing": "content_creation", "design": "content_creation",
    "music": "music", "audio production": "music",
    "fitness": "fitness", "workout": "fitness", "gym": "fitness",
    "home": "home", "everyday": "everyday",
}

PREFERENCE_KEYWORDS: list[str] = [
    "lightweight", "light weight", "light-weight", "slim", "thin",
    "durable", "rugged", "waterproof", "water resistant",
    "long battery", "good battery", "all day battery",
    "fast charging", "quick charge", "wireless charging",
    "noise cancellation", "anc", "active noise", "noise cancelling",
    "touch control", "voice assistant",
    "high performance", "powerful", "fast processor",
    "good display", "high resolution", "4k", "oled", "amoled",
    "budget", "affordable", "value for money", "cheap", "inexpensive",
    "premium", "flagship", "high end", "top of the line",
]

COLOR_KEYWORDS: dict[str, str] = {
    "black": "black", "white": "white", "silver": "silver", "gray": "gray",
    "grey": "gray", "gold": "gold", "rose gold": "rose gold",
    "blue": "blue", "navy": "blue", "red": "red", "green": "green",
    "yellow": "yellow", "orange": "orange", "purple": "purple",
    "midnight": "black", "starlight": "white", "space gray": "gray",
}


# ── Price extraction ──────────────────────────────────────────────────────────

# Matches a price value in multiple formats
_PRICE_VALUE = r"""
    (?:₹|rs\.?|inr\s*)?         # optional currency prefix
    \s*
    (\d[\d,]*)                   # digits (with optional commas)
    (?:\.\d+)?                   # optional decimal
    \s*
    (?:
        k\b | thousand\b         # k / thousand multiplier
        | lakh\b | lac\b         # lakh multiplier (rare but possible)
    )?
"""

_PRICE_RE = re.compile(_PRICE_VALUE, re.IGNORECASE | re.VERBOSE)

# Context patterns that qualify the direction (max / min)
_PRICE_MAX_PREFIXES = re.compile(
    r"(?:under|below|within|less\s+than|max(?:imum)?|upto|up\s+to|"
    r"not\s+more\s+than|no\s+more\s+than|budget\s+(?:of\s+)?)"
    r"\s*(?:₹|rs\.?|inr\s*)?\s*(\d[\d,]*(?:\.\d+)?(?:\s*k\b|\s*thousand\b|\s*lakh\b|\s*lac\b)?)",
    re.IGNORECASE,
)
_PRICE_MIN_PREFIXES = re.compile(
    r"(?:above|over|more\s+than|at\s+least|minimum)\s+"
    r"(?:₹|rs\.?|inr\s*)?\s*(\d[\d,]*(?:\.\d+)?(?:\s*k\b|\s*thousand\b|\s*lakh\b|\s*lac\b)?)",
    re.IGNORECASE,
)
_PRICE_BETWEEN = re.compile(
    r"between\s+(?:₹|rs\.?|inr\s*)?\s*(\d[\d,]*(?:\.\d+)?(?:\s*k\b|\s*thousand\b)?)"
    r"\s+(?:and|to)\s+(?:₹|rs\.?|inr\s*)?\s*(\d[\d,]*(?:\.\d+)?(?:\s*k\b|\s*thousand\b)?)",
    re.IGNORECASE,
)

# Word-form numbers (common in spoken Indian English)
_WORD_PRICES: list[tuple[re.Pattern, float]] = [
    (re.compile(r"\bseventy\s*thousand\b", re.I), 70000),
    (re.compile(r"\bsixty\s*thousand\b", re.I), 60000),
    (re.compile(r"\bfifty\s*thousand\b", re.I), 50000),
    (re.compile(r"\bforty\s*thousand\b", re.I), 40000),
    (re.compile(r"\bthirty\s*thousand\b", re.I), 30000),
    (re.compile(r"\btwenty\s*thousand\b", re.I), 20000),
    (re.compile(r"\bten\s*thousand\b", re.I), 10000),
    (re.compile(r"\bone\s*lakh\b", re.I), 100000),
]

# Specs
# Specs — RAM: must be followed by ram/memory/ddr OR be a bare spec before a product noun
_RAM_RE = re.compile(
    r"(\d+)\s*gb?\s*ram\b"                       # "16GB RAM", "8gb ram"
    r"|(\d+)\s*gb?\s*memory\b"                   # "16GB memory"
    r"|(\d+)\s*gb?\s*ddr\w*"                      # "16GB DDR5"
    r"|(\d+)\s*(?:gigabyte)s?\s*(?:of\s+)?ram\b" # "16 gigabytes RAM"
    r"|(\d+)\s*gb?\s+(?=laptop|phone|tablet|notebook|computer|pc\b)", # "16GB laptop"
    re.I,
)
_STORAGE_RE = re.compile(
    # Must have GB/TB + storage context word OR standalone large GB value
    r"(\d+(?:\.\d+)?)\s*(gb|tb|gig(?:abyte)?|tera(?:byte)?)\s*"
    r"(?:ssd|hdd|nvme|emmc|storage|disk|drive|flash)?",
    re.I,
)
_DISCOUNT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%\s*(?:off|discount)?", re.I)
_QUANTITY_RE = re.compile(
    r"(\d+)\s*(?:units?|pieces?|qty|quantity|pcs?|nos?\.?|numbers?)\b"
    r"|(?:^|\s)(\d+)\s+of\b",
    re.I,
)


def _parse_price_value(raw: str) -> float:
    """Convert a raw matched price string to a float INR value."""
    raw = raw.strip()
    multiplier = 1.0
    raw_lower = raw.lower()

    # Remove currency prefix
    raw_clean = re.sub(r"[₹]|rs\.?|inr", "", raw_lower, flags=re.I).strip().replace(",", "")

    # Detect multiplier suffix BEFORE stripping — order matters
    if re.search(r"lakh|lac", raw_clean):
        multiplier = 100_000.0
        raw_clean = re.sub(r"\s*(lakh|lac)\s*", "", raw_clean).strip()
    elif re.search(r"thousand", raw_clean):
        multiplier = 1_000.0
        raw_clean = re.sub(r"\s*thousand\s*", "", raw_clean).strip()
    elif re.search(r"\d\s*k\s*$", raw_clean):
        # '3k', '60k', '5 k' — k suffix at end
        multiplier = 1_000.0
        raw_clean = re.sub(r"\s*k\s*$", "", raw_clean).strip()

    try:
        return float(raw_clean) * multiplier
    except ValueError:
        return 0.0


# ── Entities dataclass ────────────────────────────────────────────────────────

@dataclass
class Entities:
    """Structured commerce entities extracted from a customer message."""
    # Catalog filters
    category: Optional[str] = None
    brand: Optional[str] = None
    product_name: Optional[str] = None      # raw mention (not yet resolved to ID)
    product_id: Optional[int] = None        # resolved after catalog lookup

    # Price constraints
    price_min: Optional[float] = None
    price_max: Optional[float] = None
    discount_percent: Optional[float] = None

    # Specs
    ram_gb: Optional[int] = None
    storage_gb: Optional[float] = None      # float to handle 0.5TB = 500GB
    quantity: Optional[int] = None

    # Qualitative
    use_cases: list[str] = field(default_factory=list)
    preferences: list[str] = field(default_factory=list)
    color: Optional[str] = None

    def has_any(self) -> bool:
        """True if at least one entity was extracted."""
        return any([
            self.category, self.brand, self.product_name,
            self.price_min is not None, self.price_max is not None,
            self.ram_gb is not None, self.storage_gb is not None,
            self.discount_percent is not None, self.quantity is not None,
            self.use_cases, self.preferences, self.color,
        ])

    def to_dict(self) -> dict:
        d = {}
        for k, v in self.__dict__.items():
            if v is not None and v != [] and v != ():
                d[k] = v
        return d

    def __repr__(self) -> str:
        return f"Entities({self.to_dict()})"


# ── Extractor ─────────────────────────────────────────────────────────────────

class EntityExtractor:
    """
    Deterministic entity extractor using regex and lookup tables.

    Optionally accepts a list of known (product_name, product_id) pairs
    to resolve product mentions to IDs via fuzzy matching.
    Known products should be injected at startup from the live catalog.
    """

    def __init__(self, known_products: list[tuple[str, int]] | None = None):
        """
        Args:
            known_products: list of (product_name_lower, product_id) tuples.
                            Load from DB at startup for name→ID resolution.
        """
        self._known_products: list[tuple[str, int]] = known_products or []

    def load_products(self, products: list[tuple[str, int]]) -> None:
        """Update the known product list (e.g. after catalog change)."""
        self._known_products = [(name.lower(), pid) for name, pid in products]

    # ── Public API ─────────────────────────────────────────────────────────────

    def extract(self, text: str) -> Entities:
        """Extract all commerce entities from text. Always returns an Entities object."""
        t = text.lower()
        e = Entities()

        e.price_min, e.price_max = self._extract_price(t)
        e.category = self._extract_category(t)
        e.brand = self._extract_brand(t)
        e.ram_gb = self._extract_ram(t)
        e.storage_gb = self._extract_storage(t)
        e.discount_percent = self._extract_discount(t)
        e.quantity = self._extract_quantity(t)
        e.use_cases = self._extract_use_cases(t)
        e.preferences = self._extract_preferences(t)
        e.color = self._extract_color(t)

        # Product name fuzzy match — only if known_products loaded
        if self._known_products:
            e.product_name, e.product_id = self._extract_product_name(t)

        return e

    # ── Price ──────────────────────────────────────────────────────────────────

    def _extract_price(self, text: str) -> tuple[Optional[float], Optional[float]]:
        price_min: Optional[float] = None
        price_max: Optional[float] = None

        # Word-form prices first (check context around match position)
        for pat, value in _WORD_PRICES:
            m = pat.search(text)
            if m:
                before = text[max(0, m.start() - 40): m.start()]
                if re.search(r"\b(?:under|below|less\s+than|upto|up\s+to|max|within|budget(?:\s+of)?)\b", before, re.I):
                    price_max = value
                elif re.search(r"\b(?:over|above|more\s+than|at\s+least)\b", before, re.I):
                    price_min = value
                # If no directional context but price word found alone, treat as max
                elif not price_max and not price_min:
                    price_max = value

        # Between X and Y / between X to Y
        m = _PRICE_BETWEEN.search(text)
        if m:
            g1, g2 = m.group(1), m.group(2)
            if g1 and g2:
                v1 = _parse_price_value(g1)
                v2 = _parse_price_value(g2)
                if v1 > 0 and v2 > 0:
                    price_min = min(v1, v2)
                    price_max = max(v1, v2)
                    return round(price_min, 2), round(price_max, 2)

        # Max prefix (under / below etc.)
        m = _PRICE_MAX_PREFIXES.search(text)
        if m:
            groups = [g for g in m.groups() if g is not None]
            if groups:
                val = _parse_price_value(groups[0])
                if val > 0:
                    price_max = val

        # Min prefix (above / over / more than etc.)
        m = _PRICE_MIN_PREFIXES.search(text)
        if m:
            groups = [g for g in m.groups() if g is not None]
            if groups:
                val = _parse_price_value(groups[0])
                if val > 0:
                    price_min = val

        # Bare standalone price (₹3,999 etc.) — only if no min/max found yet
        if price_min is None and price_max is None:
            bare = re.search(r"(?:₹|rs\.?\s*|inr\s*)(\d[\d,]+(?:\.\d+)?(?:\s*k\b|\s*thousand\b|\s*lakh\b)?)", text, re.I)
            if bare:
                val = _parse_price_value(bare.group(1))
                if val > 0:
                    price_max = val  # treat bare price as "around this price"

        return (
            round(price_min, 2) if price_min else None,
            round(price_max, 2) if price_max else None,
        )


    # ── Category ──────────────────────────────────────────────────────────────

    def _extract_category(self, text: str) -> Optional[str]:
        for keyword in sorted(CATEGORY_MAP.keys(), key=len, reverse=True):
            if re.search(r"\b" + re.escape(keyword) + r"\b", text, re.I):
                return CATEGORY_MAP[keyword]
        return None

    # ── Brand ─────────────────────────────────────────────────────────────────

    def _extract_brand(self, text: str) -> Optional[str]:
        for keyword in sorted(BRAND_MAP.keys(), key=len, reverse=True):
            if re.search(r"\b" + re.escape(keyword) + r"\b", text, re.I):
                return BRAND_MAP[keyword]
        return None

    # ── RAM ───────────────────────────────────────────────────────────────────

    def _extract_ram(self, text: str) -> Optional[int]:
        m = _RAM_RE.search(text)
        if m:
            val = int(next(g for g in m.groups() if g is not None))
            # Sanity: realistic RAM values
            if val in (2, 4, 6, 8, 12, 16, 24, 32, 48, 64, 128):
                return val
        return None

    # ── Storage ───────────────────────────────────────────────────────────────

    def _extract_storage(self, text: str) -> Optional[float]:
        # First remove RAM matches so we don't pick them up as storage
        ram_match = _RAM_RE.search(text)
        cleaned = text
        if ram_match:
            cleaned = text[:ram_match.start()] + " " + text[ram_match.end():]

        # Now find storage in the cleaned text
        for m in _STORAGE_RE.finditer(cleaned):
            val = float(m.group(1))
            unit = m.group(2).lower()
            if unit.startswith("t"):
                val *= 1024  # TB → GB
            # Sanity: realistic storage values (exclude RAM-sized values when no context)
            # Need storage context word OR value >= 32 to distinguish from RAM
            storage_context = bool(re.search(r"ssd|hdd|nvme|emmc|storage|disk|drive|flash", m.group(0), re.I))
            if storage_context and 16 <= val <= 16384:
                return val
            elif not storage_context and 128 <= val <= 16384:
                return val
        return None


    # ── Discount ──────────────────────────────────────────────────────────────

    def _extract_discount(self, text: str) -> Optional[float]:
        m = _DISCOUNT_RE.search(text)
        if m:
            val = float(m.group(1))
            if 0 < val <= 100:
                return val
        return None

    # ── Quantity ──────────────────────────────────────────────────────────────

    def _extract_quantity(self, text: str) -> Optional[int]:
        m = _QUANTITY_RE.search(text)
        if m:
            val = int(m.group(1) or m.group(2))
            if 1 <= val <= 100:
                return val
        return None

    # ── Use cases ─────────────────────────────────────────────────────────────

    def _extract_use_cases(self, text: str) -> list[str]:
        found = []
        for keyword, canonical in USE_CASE_KEYWORDS.items():
            if re.search(r"\b" + re.escape(keyword) + r"\b", text, re.I):
                if canonical not in found:
                    found.append(canonical)
        return found

    # ── Preferences ───────────────────────────────────────────────────────────

    def _extract_preferences(self, text: str) -> list[str]:
        found = []
        for pref in PREFERENCE_KEYWORDS:
            if re.search(r"\b" + re.escape(pref) + r"\b", text, re.I):
                if pref not in found:
                    found.append(pref)
        return found

    # ── Color ─────────────────────────────────────────────────────────────────

    def _extract_color(self, text: str) -> Optional[str]:
        for keyword in sorted(COLOR_KEYWORDS.keys(), key=len, reverse=True):
            if re.search(r"\b" + re.escape(keyword) + r"\b", text, re.I):
                return COLOR_KEYWORDS[keyword]
        return None

    # ── Product name fuzzy match ───────────────────────────────────────────────

    def _extract_product_name(self, text: str) -> tuple[Optional[str], Optional[int]]:
        """
        Attempt to match a known product name in the text using fuzzy similarity.
        Returns (product_name, product_id) or (None, None).

        Uses SequenceMatcher — works well for "ProBook Max" → product_id=1.
        Minimum similarity: 0.75
        """
        best_name: Optional[str] = None
        best_id: Optional[int] = None
        best_score = 0.0

        for name_lower, pid in self._known_products:
            # Exact substring match first
            if name_lower in text:
                return name_lower, pid

            # Fuzzy match against any N-gram of similar length
            words = name_lower.split()
            n = len(words)
            text_words = text.split()
            for i in range(len(text_words) - n + 1):
                chunk = " ".join(text_words[i: i + n])
                score = SequenceMatcher(None, name_lower, chunk).ratio()
                if score > best_score:
                    best_score = score
                    best_name = name_lower
                    best_id = pid

        if best_score >= 0.75:
            return best_name, best_id
        return None, None
