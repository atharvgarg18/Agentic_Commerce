"""
Unit tests — EntityExtractor (Phase B)
backend/tests/test_intelligence/test_entities.py

Covers 80+ test cases across:
- Price extraction (INR, Rs, ₹, k, thousand, lakh, word forms, ranges)
- Category mapping (canonical names, aliases)
- Brand recognition
- RAM / storage extraction
- Discount percent
- Quantity
- Use cases
- Preferences
- Product name fuzzy matching
"""
import pytest
from backend.intelligence.entities import EntityExtractor, Entities

extractor = EntityExtractor()


# ── Helpers ────────────────────────────────────────────────────────────────────

def extract(text: str) -> Entities:
    return extractor.extract(text)


# ── PRICE EXTRACTION ───────────────────────────────────────────────────────────

class TestPriceExtraction:
    """Price max (under/below), min (above/over), and both."""

    # --- price_max ---
    def test_under_digits(self):
        e = extract("laptops under 70000")
        assert e.price_max == 70000.0

    def test_under_with_commas(self):
        e = extract("laptops under 70,000")
        assert e.price_max == 70000.0

    def test_under_k(self):
        e = extract("earbuds under 3k")
        assert e.price_max == 3000.0

    def test_below_k(self):
        e = extract("headphones below 5k")
        assert e.price_max == 5000.0

    def test_less_than(self):
        e = extract("something less than 50000")
        assert e.price_max == 50000.0

    def test_upto(self):
        e = extract("budget upto 60000")
        assert e.price_max == 60000.0

    def test_up_to(self):
        e = extract("budget up to 60000")
        assert e.price_max == 60000.0

    def test_max_price(self):
        e = extract("max 40000")
        assert e.price_max == 40000.0

    def test_within_budget(self):
        e = extract("within 80000")
        assert e.price_max == 80000.0

    def test_rupee_symbol(self):
        e = extract("show me laptops under ₹70,000")
        assert e.price_max == 70000.0

    def test_rs_prefix(self):
        e = extract("under Rs 70000")
        assert e.price_max == 70000.0

    def test_inr_prefix(self):
        e = extract("under INR 70000")
        assert e.price_max == 70000.0

    def test_seventy_thousand_word(self):
        e = extract("show me laptops under seventy thousand")
        assert e.price_max == 70000.0

    def test_fifty_thousand_word(self):
        e = extract("budget of fifty thousand")
        assert e.price_max == 50000.0

    # --- price_min ---
    def test_above(self):
        e = extract("laptops above 50000")
        assert e.price_min == 50000.0

    def test_over(self):
        e = extract("something over 30000")
        assert e.price_min == 30000.0

    def test_more_than(self):
        e = extract("laptops more than 60k")
        assert e.price_min == 60000.0

    def test_at_least(self):
        e = extract("at least 40000")
        assert e.price_min == 40000.0

    # --- price range (between) ---
    def test_between_and(self):
        e = extract("show me laptops between 40000 and 70000")
        assert e.price_min == 40000.0
        assert e.price_max == 70000.0

    def test_between_to(self):
        e = extract("something between 30k to 60k")
        assert e.price_min == 30000.0
        assert e.price_max == 60000.0

    # --- no price ---
    def test_no_price(self):
        e = extract("show me some laptops")
        assert e.price_max is None
        assert e.price_min is None

    def test_price_not_extracted_from_specs(self):
        # 16GB RAM should NOT be extracted as a price
        e = extract("I want a laptop with 16GB RAM")
        assert e.price_max is None


# ── CATEGORY EXTRACTION ────────────────────────────────────────────────────────

class TestCategoryExtraction:
    def test_laptop(self):
        assert extract("show me laptops").category == "Laptops"

    def test_laptop_singular(self):
        assert extract("I need a laptop").category == "Laptops"

    def test_notebook(self):
        assert extract("looking for a notebook").category == "Laptops"

    def test_earbuds(self):
        assert extract("wireless earbuds under 3k").category == "Audio"

    def test_earphone(self):
        assert extract("earphone recommendation").category == "Audio"

    def test_headphone(self):
        assert extract("over-ear headphones").category == "Audio"

    def test_smartwatch(self):
        assert extract("looking for a smartwatch").category == "Wearables"

    def test_watch(self):
        assert extract("fitness watch for running").category == "Wearables"

    def test_phone(self):
        assert extract("best smartphone under 20k").category == "Phones"

    def test_keyboard(self):
        assert extract("mechanical keyboard").category == "Accessories"

    def test_lamp(self):
        assert extract("desk lamp for studying").category == "Lighting"

    def test_no_category(self):
        assert extract("show me something good").category is None


# ── BRAND EXTRACTION ───────────────────────────────────────────────────────────

class TestBrandExtraction:
    def test_nova(self):
        assert extract("nova laptop").brand == "Nova"

    def test_sonicpods(self):
        assert extract("sonicpods earbuds").brand == "SonicPods"

    def test_sonic_only(self):
        assert extract("I want sonic earbuds").brand == "SonicPods"

    def test_fitpulse(self):
        assert extract("fitpulse smartwatch").brand == "FitPulse"

    def test_apple(self):
        assert extract("apple macbook").brand == "Apple"

    def test_sony(self):
        assert extract("sony headphones").brand == "Sony"

    def test_no_brand(self):
        assert extract("show me laptops under 50k").brand is None


# ── RAM EXTRACTION ────────────────────────────────────────────────────────────

class TestRamExtraction:
    def test_16gb_ram(self):
        assert extract("16GB RAM laptop").ram_gb == 16

    def test_8gb_ram(self):
        assert extract("laptop with 8gb ram").ram_gb == 8

    def test_32gb(self):
        assert extract("32GB RAM for video editing").ram_gb == 32

    def test_ram_in_sentence(self):
        assert extract("I need a 16GB laptop for programming").ram_gb == 16

    def test_no_ram(self):
        assert extract("show me some earbuds").ram_gb is None

    def test_ram_not_confused_with_storage(self):
        e = extract("laptop with 16GB RAM and 512GB SSD")
        assert e.ram_gb == 16
        assert e.storage_gb == 512.0


# ── STORAGE EXTRACTION ────────────────────────────────────────────────────────

class TestStorageExtraction:
    def test_512gb_ssd(self):
        assert extract("512GB SSD laptop").storage_gb == 512.0

    def test_1tb(self):
        assert extract("1TB storage").storage_gb == 1024.0

    def test_256gb(self):
        assert extract("256GB storage laptop").storage_gb == 256.0

    def test_no_storage(self):
        assert extract("show me some laptops").storage_gb is None


# ── DISCOUNT EXTRACTION ───────────────────────────────────────────────────────

class TestDiscountExtraction:
    def test_10_percent_off(self):
        assert extract("can I get 10% off?").discount_percent == 10.0

    def test_15_percent_discount(self):
        assert extract("give me 15% discount").discount_percent == 15.0

    def test_20_percent(self):
        assert extract("I want 20% off this").discount_percent == 20.0

    def test_no_discount(self):
        assert extract("show me some laptops").discount_percent is None


# ── QUANTITY EXTRACTION ───────────────────────────────────────────────────────

class TestQuantityExtraction:
    def test_two_units(self):
        assert extract("I want 2 units").quantity == 2

    def test_three_pieces(self):
        assert extract("add 3 pieces").quantity == 3

    def test_no_quantity(self):
        assert extract("add this to cart").quantity is None


# ── USE CASE EXTRACTION ───────────────────────────────────────────────────────

class TestUseCaseExtraction:
    def test_programming(self):
        assert "programming" in extract("laptop for programming").use_cases

    def test_coding(self):
        assert "programming" in extract("laptop for coding").use_cases

    def test_gaming(self):
        assert "gaming" in extract("gaming laptop").use_cases

    def test_travel(self):
        assert "travel" in extract("laptop for travel").use_cases

    def test_student(self):
        assert "student" in extract("laptop for college students").use_cases

    def test_multiple_use_cases(self):
        e = extract("laptop for programming and gaming")
        assert "programming" in e.use_cases
        assert "gaming" in e.use_cases

    def test_no_use_case(self):
        assert extract("show me laptops under 70k").use_cases == []


# ── PREFERENCE EXTRACTION ─────────────────────────────────────────────────────

class TestPreferenceExtraction:
    def test_lightweight(self):
        assert "lightweight" in extract("I need a lightweight laptop").preferences

    def test_durable(self):
        assert "durable" in extract("something durable").preferences

    def test_anc(self):
        assert "noise cancellation" in extract("earbuds with noise cancellation").preferences

    def test_no_preference(self):
        assert extract("show me laptops").preferences == []


# ── PRODUCT NAME FUZZY MATCHING ───────────────────────────────────────────────

class TestProductNameFuzzyMatch:
    @pytest.fixture(autouse=True)
    def load_products(self):
        extractor.load_products([
            ("ProBook Max", 1),
            ("ProBook Lite", 2),
            ("SonicPods Pro", 4),
            ("SonicPods SE", 5),
            ("FitPulse Band", 6),
        ])
        yield
        extractor.load_products([])  # Clean up after test

    def test_exact_match(self):
        e = extract("tell me about the ProBook Max")
        assert e.product_name == "probook max"
        assert e.product_id == 1

    def test_exact_match_lowercase(self):
        e = extract("tell me about the probook max")
        assert e.product_id == 1

    def test_fuzzy_match(self):
        e = extract("the ProBook Max laptop")
        assert e.product_id == 1

    def test_sonicpods(self):
        e = extract("is the SonicPods Pro available?")
        assert e.product_id == 4

    def test_no_match(self):
        e = extract("show me some random product")
        assert e.product_id is None
        assert e.product_name is None


# ── COMBINED EXTRACTION ───────────────────────────────────────────────────────

class TestCombinedExtraction:
    """Test that multiple entities are extracted simultaneously."""

    def test_full_laptop_query(self):
        e = extract("I need a lightweight 16GB laptop for programming under 70k")
        assert e.category == "Laptops"
        assert e.price_max == 70000.0
        assert e.ram_gb == 16
        assert "programming" in e.use_cases
        assert "lightweight" in e.preferences

    def test_earbuds_budget(self):
        e = extract("wireless earbuds under 3000 rupees")
        assert e.category == "Audio"
        assert e.price_max == 3000.0

    def test_discount_with_product(self):
        e = extract("can I get 10% off on the SonicPods Pro?")
        assert e.discount_percent == 10.0

    def test_brand_and_category(self):
        e = extract("Sony headphones under 20000")
        assert e.brand == "Sony"
        assert e.category == "Audio"
        assert e.price_max == 20000.0

    def test_has_any_empty(self):
        assert not extract("hi there").has_any()

    def test_has_any_with_data(self):
        assert extract("laptops under 70k").has_any()
