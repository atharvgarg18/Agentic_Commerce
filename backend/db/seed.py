"""
Seed — 22-product enriched catalog + 5 recovery demo scenarios.

Product schema fields used by:
  Phase 1 — conversational agent reasoning (attributes, compatibility, margin)
  Phase 2 — agent-readable catalog API (subcategory, use_cases, substitutes, warranty, sku)
  Phase 3 — AI Buyer product selection and comparison
  Phase 4 — profit-aware Next Best Action (margin_percent)

FROZEN product IDs (used by recovery demo admin.py):
  1  SonicPods Pro
  2  SonicPods Carrying Case
  3  BassWave Bluetooth Speaker
  5  ProBook Max
  9  ErgoFlow Wireless Mouse
  14 FitPulse Smart Watch
  15 FlexCable USB-C

DO NOT renumber or delete these IDs. New products start at ID 16.

Recovery scenarios are unchanged — Priya/Rahul/Ananya/Vikram/Meera still produce
10%/15%/40%/NO_ACTION/DO_NOTHING for the three-tier trust-layer demo.
"""
import json
from datetime import datetime, timedelta
from backend.db.database import SessionLocal, create_tables
from backend.db.models import (
    Customer, Product, Cart, CartItem, PurchaseHistory,
    PreviousAction, MerchantPolicy, Opportunity
)


# ── Product catalog ─────────────────────────────────────────────────────────────
# IDs are fixed so compatible_with_json / substitute_ids_json refs are stable.
#
# INTERNAL fields (margin_percent, discount_ceiling) are NEVER exposed to customers.
# They are used only by:
#   - calculate_offer (policy engine enforcement)
#   - /api/catalog/agent endpoint (merchant/AI Buyer internal view)
#   - Phase 4 profit-aware reasoning

PRODUCTS = [
    # ══════════════════════════════════════════════════════════════════════════
    # AUDIO (IDs 1–3, 17–18)
    # ══════════════════════════════════════════════════════════════════════════
    dict(
        id=1, sku="SPP-001",
        name="SonicPods Pro", brand="SonicPods",
        category="Audio", subcategory="True Wireless Earbuds",
        price=3999.0, inventory_count=45,
        description=(
            "True wireless earbuds with Active Noise Cancellation, 30-hour total battery life "
            "(8h buds + 22h case), and IPX5 water resistance. Ideal for commuters and gym use. "
            "Multipoint connection to two devices simultaneously."
        ),
        attributes_json=json.dumps({
            "type": "True Wireless", "anc": True, "battery_buds_h": 8,
            "battery_case_h": 22, "total_battery_h": 30,
            "water_resistance": "IPX5", "connectivity": "Bluetooth 5.3",
            "codec": "AAC/SBC", "driver_size_mm": 11, "weight_g": 5.4,
            "multipoint": True, "touch_controls": True
        }),
        compatible_with_json=json.dumps([2, 15]),        # case, USB-C cable
        substitute_ids_json=json.dumps([17]),             # NovaBuds SE (budget)
        tags_json=json.dumps(["audio", "wireless", "anc", "gym", "commute", "earbuds"]),
        use_cases_json=json.dumps(["commuting", "gym", "work-from-home", "travel"]),
        margin_percent=42.0, discount_ceiling=15.0,
        warranty_months=12, return_days=7, delivery_days=3,
    ),
    dict(
        id=2, sku="SPC-001",
        name="SonicPods Carrying Case", brand="SonicPods",
        category="Audio Accessories", subcategory="Cases & Protection",
        price=699.0, inventory_count=80,
        description=(
            "Hard-shell carrying case designed for SonicPods Pro. "
            "Fits the charging case with room for a spare cable. "
            "EVA hard shell with carabiner loop."
        ),
        attributes_json=json.dumps({
            "compatible_model": "SonicPods Pro", "material": "EVA hard shell",
            "carabiner": True, "color": "Matte Black"
        }),
        compatible_with_json=json.dumps([1]),
        substitute_ids_json=json.dumps([]),
        tags_json=json.dumps(["accessory", "audio", "case", "protection"]),
        use_cases_json=json.dumps(["travel", "gym", "commute"]),
        margin_percent=60.0, discount_ceiling=10.0,
        warranty_months=6, return_days=7, delivery_days=3,
    ),
    dict(
        id=3, sku="BWS-001",
        name="BassWave Bluetooth Speaker", brand="BassWave",
        category="Audio", subcategory="Portable Speaker",
        price=4499.0, inventory_count=28,
        description=(
            "Portable Bluetooth 5.2 speaker with 360° surround sound, 20-hour battery, "
            "and IPX7 full waterproofing. Connects to two devices simultaneously. "
            "Built-in microphone for speakerphone calls. Ideal for outdoor use."
        ),
        attributes_json=json.dumps({
            "battery_h": 20, "water_resistance": "IPX7",
            "connectivity": "Bluetooth 5.2", "multi_connect": True,
            "sound": "360-degree", "weight_kg": 0.54,
            "speakerphone": True, "charging": "USB-C"
        }),
        compatible_with_json=json.dumps([15]),
        substitute_ids_json=json.dumps([18]),             # StreamCast Pro (premium)
        tags_json=json.dumps(["audio", "portable", "outdoor", "waterproof", "speaker"]),
        use_cases_json=json.dumps(["outdoor", "travel", "beach", "home"]),
        margin_percent=38.0, discount_ceiling=12.0,
        warranty_months=12, return_days=7, delivery_days=3,
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # LAPTOPS (IDs 4–6, 16)
    # ══════════════════════════════════════════════════════════════════════════
    dict(
        id=4, sku="PBL-001",
        name="ProBook Lite", brand="ProBook",
        category="Laptops", subcategory="Thin & Light",
        price=52999.0, inventory_count=15,
        description=(
            "Thin and light laptop for everyday productivity. Intel Core i5-1335U, 8GB RAM, "
            "512GB NVMe SSD. 10-hour real-world battery. Weighs 1.4 kg. "
            "Ideal for students and professionals who prioritise portability."
        ),
        attributes_json=json.dumps({
            "processor": "Intel Core i5-1335U", "ram_gb": 8,
            "storage_gb": 512, "storage_type": "NVMe SSD",
            "display_inch": 14.0, "display_res": "1920×1080", "display_type": "IPS",
            "battery_h": 10, "weight_kg": 1.4, "os": "Windows 11 Home",
            "ports": ["USB-A", "USB-C", "HDMI", "3.5mm audio"],
            "fingerprint_reader": True, "backlit_keyboard": True
        }),
        compatible_with_json=json.dumps([7, 8, 9, 15, 21]),  # bag, hub, mouse, cable, monitor
        substitute_ids_json=json.dumps([16, 5]),              # ProBook Ultra (cheaper), ProBook Max (upgrade)
        tags_json=json.dumps(["laptop", "student", "thin-and-light", "productivity", "portable"]),
        use_cases_json=json.dumps(["student", "office-productivity", "travel", "everyday-computing"]),
        margin_percent=22.0, discount_ceiling=8.0,
        warranty_months=12, return_days=7, delivery_days=5,
    ),
    dict(
        id=5, sku="PBM-001",
        name="ProBook Max", brand="ProBook",
        category="Laptops", subcategory="Performance",
        price=74999.0, inventory_count=10,
        description=(
            "High-performance laptop for developers and content creators. "
            "Intel Core i7-1360P, 16GB DDR5 RAM, 1TB NVMe SSD, NVIDIA RTX 3050 4GB. "
            "2K QHD display, 12-hour battery. Built for demanding workloads."
        ),
        attributes_json=json.dumps({
            "processor": "Intel Core i7-1360P", "ram_gb": 16, "ram_type": "DDR5",
            "storage_gb": 1024, "storage_type": "NVMe SSD",
            "gpu": "NVIDIA RTX 3050 4GB",
            "display_inch": 15.6, "display_res": "2560×1440", "display_type": "IPS 165Hz",
            "battery_h": 12, "weight_kg": 1.8, "os": "Windows 11 Pro",
            "ports": ["USB-A x2", "USB-C x2 (Thunderbolt 4)", "HDMI 2.1", "SD card"],
            "fingerprint_reader": True, "backlit_keyboard": True, "num_pad": True
        }),
        compatible_with_json=json.dumps([7, 8, 9, 10, 15, 21]),
        substitute_ids_json=json.dumps([4, 6]),               # Lite (cheaper), ThinkStation (premium)
        tags_json=json.dumps(["laptop", "developer", "programming", "creator", "high-performance"]),
        use_cases_json=json.dumps(["software-development", "content-creation", "gaming", "data-science"]),
        margin_percent=20.0, discount_ceiling=10.0,
        warranty_months=24, return_days=7, delivery_days=5,
    ),
    dict(
        id=6, sku="TSP-001",
        name="ThinkStation Pro", brand="ThinkStation",
        category="Laptops", subcategory="Workstation",
        price=89999.0, inventory_count=7,
        description=(
            "Enterprise-grade workstation laptop. AMD Ryzen 9 7940H, 32GB DDR5 RAM, "
            "2TB NVMe SSD, NVIDIA RTX 4060 8GB. 4K OLED display. "
            "Built for machine learning, video editing, and engineering simulation."
        ),
        attributes_json=json.dumps({
            "processor": "AMD Ryzen 9 7940H", "ram_gb": 32, "ram_type": "DDR5",
            "storage_gb": 2048, "storage_type": "NVMe SSD (RAID-ready)",
            "gpu": "NVIDIA RTX 4060 8GB",
            "display_inch": 16.0, "display_res": "3840×2400", "display_type": "OLED Touch",
            "battery_h": 8, "weight_kg": 2.2, "os": "Windows 11 Pro",
            "ports": ["USB-A x3", "USB-C x2 (Thunderbolt 4)", "HDMI 2.1", "SD card", "RJ45"],
            "fingerprint_reader": True, "ir_camera": True, "vPro": True
        }),
        compatible_with_json=json.dumps([7, 8, 9, 10, 15, 21]),
        substitute_ids_json=json.dumps([5]),                  # ProBook Max (cheaper)
        tags_json=json.dumps(["laptop", "workstation", "ml", "video-editing", "enterprise"]),
        use_cases_json=json.dumps(["machine-learning", "video-editing", "3d-rendering", "enterprise"]),
        margin_percent=18.0, discount_ceiling=8.0,
        warranty_months=36, return_days=7, delivery_days=7,
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # LAPTOP ACCESSORIES (IDs 7–10)
    # ══════════════════════════════════════════════════════════════════════════
    dict(
        id=7, sku="SCB-001",
        name="SlimCarry Laptop Bag", brand="SlimCarry",
        category="Laptop Accessories", subcategory="Bags & Sleeves",
        price=1499.0, inventory_count=60,
        description=(
            "Water-resistant 600D polyester laptop bag with padded compartment for up to 15.6\" laptops. "
            "TSA checkpoint-friendly. Dedicated tablet and accessory pockets. "
            "Trolley sleeve for attaching to luggage."
        ),
        attributes_json=json.dumps({
            "max_laptop_inch": 15.6, "water_resistant": True,
            "tsa_friendly": True, "material": "600D Polyester",
            "trolley_sleeve": True, "pockets": 5
        }),
        compatible_with_json=json.dumps([4, 5, 6]),
        substitute_ids_json=json.dumps([]),
        tags_json=json.dumps(["accessory", "bag", "laptop", "travel", "office"]),
        use_cases_json=json.dumps(["travel", "office-commute", "student"]),
        margin_percent=55.0, discount_ceiling=15.0,
        warranty_months=12, return_days=30, delivery_days=3,
    ),
    dict(
        id=8, sku="PHB-001",
        name="PowerHub 7-in-1 USB-C", brand="PowerHub",
        category="Laptop Accessories", subcategory="Hubs & Docks",
        price=2299.0, inventory_count=40,
        description=(
            "7-in-1 USB-C hub: 4K HDMI @ 60Hz, 2×USB-A 3.0, SD/microSD card reader, "
            "100W Power Delivery passthrough. Universal compatibility with all USB-C laptops. "
            "Bus-powered — no external adapter needed."
        ),
        attributes_json=json.dumps({
            "ports": ["4K HDMI @ 60Hz", "USB-A 3.0 x2", "SD card", "microSD", "USB-C PD 100W"],
            "pd_watts": 100, "hdmi_res": "4K@60Hz",
            "bus_powered": True, "cable_length_cm": 15
        }),
        compatible_with_json=json.dumps([4, 5, 6, 21]),
        substitute_ids_json=json.dumps([]),
        tags_json=json.dumps(["accessory", "hub", "usb-c", "productivity", "4k"]),
        use_cases_json=json.dumps(["home-office", "content-creation", "dual-monitor-setup"]),
        margin_percent=48.0, discount_ceiling=15.0,
        warranty_months=12, return_days=30, delivery_days=3,
    ),
    dict(
        id=9, sku="EFM-001",
        name="ErgoFlow Wireless Mouse", brand="ErgoFlow",
        category="Laptop Accessories", subcategory="Input Devices",
        price=1799.0, inventory_count=55,
        description=(
            "Ergonomic vertical wireless mouse reduces wrist strain during long coding sessions. "
            "4000 DPI adjustable, 6 silent buttons, 60-day battery on a single AA. "
            "Dual mode: 2.4GHz USB receiver + Bluetooth."
        ),
        attributes_json=json.dumps({
            "dpi": 4000, "battery_days": 60, "battery_type": "AA x1",
            "connectivity": "2.4GHz + Bluetooth 5.0",
            "buttons": 6, "ergonomic": True, "silent_clicks": True, "vertical_design": True
        }),
        compatible_with_json=json.dumps([4, 5, 6, 10]),
        substitute_ids_json=json.dumps([]),
        tags_json=json.dumps(["accessory", "mouse", "ergonomic", "programming", "developer", "wireless"]),
        use_cases_json=json.dumps(["software-development", "office-productivity", "home-office"]),
        margin_percent=52.0, discount_ceiling=15.0,
        warranty_months=12, return_days=30, delivery_days=3,
    ),
    dict(
        id=10, sku="KMK-001",
        name="KeyMaster Mechanical Keyboard", brand="KeyMaster",
        category="Laptop Accessories", subcategory="Input Devices",
        price=4999.0, inventory_count=20,
        description=(
            "Compact TKL (80%) mechanical keyboard with Cherry MX Red linear switches. "
            "Per-key RGB backlight, USB-C detachable braided cable, full N-key rollover. "
            "Ideal for developers and writers who type all day."
        ),
        attributes_json=json.dumps({
            "switches": "Cherry MX Red (Linear)", "layout": "TKL (80%)",
            "rgb": True, "per_key_rgb": True, "connectivity": "USB-C (wired)",
            "n_key_rollover": True, "anti_ghosting": True,
            "cable": "Detachable braided USB-C"
        }),
        compatible_with_json=json.dumps([4, 5, 6, 9]),
        substitute_ids_json=json.dumps([]),
        tags_json=json.dumps(["accessory", "keyboard", "mechanical", "developer", "rgb", "typing"]),
        use_cases_json=json.dumps(["software-development", "writing", "gaming"]),
        margin_percent=45.0, discount_ceiling=12.0,
        warranty_months=24, return_days=30, delivery_days=5,
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # SMARTPHONES (IDs 11–13, 19)
    # ══════════════════════════════════════════════════════════════════════════
    dict(
        id=11, sku="PXS-001",
        name="Pixel XS", brand="Pixel",
        category="Smartphones", subcategory="Android Flagship",
        price=34999.0, inventory_count=30,
        description=(
            "Android flagship with the best-in-class camera system. "
            "50MP main + 12MP ultrawide + 10MP telephoto (5× optical zoom). "
            "Google Tensor G4 chip, 7 years of OS and security updates. "
            "4700mAh battery with 30W wired and 15W wireless charging."
        ),
        attributes_json=json.dumps({
            "os": "Android 15", "processor": "Google Tensor G4",
            "ram_gb": 8, "storage_gb": 256, "storage_expandable": False,
            "camera_main_mp": 50, "camera_ultrawide_mp": 12, "camera_tele_mp": 10,
            "optical_zoom": "5x", "battery_mah": 4700,
            "wired_charging_w": 30, "wireless_charging_w": 15,
            "display_inch": 6.4, "display_res": "2400×1080", "display_type": "OLED 120Hz",
            "5g": True, "nfc": True, "ip_rating": "IP68"
        }),
        compatible_with_json=json.dumps([12, 13, 15]),
        substitute_ids_json=json.dumps([19]),                 # NovaMid (budget)
        tags_json=json.dumps(["phone", "android", "camera", "5g", "flagship", "pixel"]),
        use_cases_json=json.dumps(["photography", "everyday-use", "travel", "content-creation"]),
        margin_percent=25.0, discount_ceiling=10.0,
        warranty_months=12, return_days=7, delivery_days=3,
    ),
    dict(
        id=12, sku="PXC-001",
        name="Pixel XS Clear Case", brand="Pixel",
        category="Phone Accessories", subcategory="Cases & Protection",
        price=899.0, inventory_count=70,
        description=(
            "Official clear TPU case for Pixel XS. "
            "Military-grade drop protection up to 1.5m. "
            "Wireless charging compatible. Raised bezels protect screen and camera."
        ),
        attributes_json=json.dumps({
            "compatible_model": "Pixel XS", "material": "TPU + PC",
            "drop_height_m": 1.5, "wireless_charging": True,
            "raised_bezels": True, "color": "Clear"
        }),
        compatible_with_json=json.dumps([11]),
        substitute_ids_json=json.dumps([]),
        tags_json=json.dumps(["accessory", "case", "phone", "protection"]),
        use_cases_json=json.dumps(["everyday-protection", "outdoor"]),
        margin_percent=65.0, discount_ceiling=10.0,
        warranty_months=6, return_days=7, delivery_days=3,
    ),
    dict(
        id=13, sku="SCG-001",
        name="SpeedCharge 65W GaN Charger", brand="SpeedCharge",
        category="Phone Accessories", subcategory="Chargers & Cables",
        price=1299.0, inventory_count=90,
        description=(
            "GaN 65W 3-port charger — 2×USB-C PD + 1×USB-A QC3.0. "
            "Charges your laptop, phone, and earbuds simultaneously. "
            "Foldable pins, travel-friendly compact form factor. Universal voltage."
        ),
        attributes_json=json.dumps({
            "total_watts": 65, "technology": "GaN",
            "ports": ["USB-C PD 65W", "USB-C PD 18W", "USB-A QC3.0 18W"],
            "foldable_pins": True, "universal_voltage": "100-240V",
            "dimensions_mm": "52×52×30", "weight_g": 112
        }),
        compatible_with_json=json.dumps([11, 1, 4, 5, 6]),
        substitute_ids_json=json.dumps([]),
        tags_json=json.dumps(["accessory", "charger", "gan", "fast-charging", "travel", "usb-c"]),
        use_cases_json=json.dumps(["travel", "home-office", "charging-all-devices"]),
        margin_percent=50.0, discount_ceiling=12.0,
        warranty_months=12, return_days=30, delivery_days=3,
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # WEARABLES (IDs 14, 20)
    # ══════════════════════════════════════════════════════════════════════════
    dict(
        id=14, sku="FPS-001",
        name="FitPulse Smart Watch", brand="FitPulse",
        category="Wearables", subcategory="Health & Fitness",
        price=8999.0, inventory_count=22,
        description=(
            "Health-focused smartwatch with continuous ECG, SpO2 monitoring, built-in GPS, "
            "and 14-day battery life. Water-resistant to 50m (swim-proof). "
            "AMOLED display. Works with both iOS and Android."
        ),
        attributes_json=json.dumps({
            "battery_days": 14, "gps": True, "ecg": True, "spo2": True,
            "water_resistance_m": 50, "swim_proof": True,
            "display": "AMOLED 1.4 inch", "resolution": "454×454",
            "compatibility": "iOS + Android",
            "sensors": ["Heart rate", "ECG", "SpO2", "Stress", "Accelerometer", "Gyroscope", "Altimeter"],
            "sleep_tracking": True, "menstrual_cycle": True
        }),
        compatible_with_json=json.dumps([15]),
        substitute_ids_json=json.dumps([20]),                 # FitPulse Lite (budget)
        tags_json=json.dumps(["wearable", "smartwatch", "health", "fitness", "gps", "ecg"]),
        use_cases_json=json.dumps(["fitness-tracking", "health-monitoring", "swimming", "outdoor-sports"]),
        margin_percent=35.0, discount_ceiling=12.0,
        warranty_months=12, return_days=7, delivery_days=3,
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # CABLES & UNIVERSAL ACCESSORIES (ID 15)
    # ══════════════════════════════════════════════════════════════════════════
    dict(
        id=15, sku="FXC-001",
        name="FlexCable USB-C (2m)", brand="FlexCable",
        category="Accessories", subcategory="Cables",
        price=499.0, inventory_count=150,
        description=(
            "Braided USB-C to USB-C cable, 2 metres, 240W maximum power delivery. "
            "USB 3.2 Gen 2 data transfer (10Gbps). Works with all USB-C devices — laptops, "
            "phones, earbuds, and tablets. 5-year manufacturer warranty."
        ),
        attributes_json=json.dumps({
            "length_m": 2, "max_watts": 240, "data_speed_gbps": 10,
            "braid": True, "compatibility": "Universal USB-C",
            "warranty_years": 5, "connector": "USB-C to USB-C"
        }),
        compatible_with_json=json.dumps([1, 4, 5, 6, 11, 13, 14]),
        substitute_ids_json=json.dumps([]),
        tags_json=json.dumps(["accessory", "cable", "usb-c", "universal", "240w"]),
        use_cases_json=json.dumps(["laptop-charging", "phone-charging", "data-transfer"]),
        margin_percent=58.0, discount_ceiling=10.0,
        warranty_months=60, return_days=30, delivery_days=3,
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # NEW PRODUCTS — Phase 2 additions (IDs 16–22)
    # ══════════════════════════════════════════════════════════════════════════

    dict(
        id=16, sku="PBU-001",
        name="ProBook Ultra", brand="ProBook",
        category="Laptops", subcategory="Budget Ultrabook",
        price=36999.0, inventory_count=18,
        description=(
            "Affordable thin laptop for students and first-time buyers. "
            "Intel Core i3-1315U, 8GB RAM, 256GB SSD. All-day 9-hour battery. "
            "Weighs only 1.3 kg. No dedicated GPU — ideal for documents, web, and video calls."
        ),
        attributes_json=json.dumps({
            "processor": "Intel Core i3-1315U", "ram_gb": 8, "ram_upgradeable": True,
            "storage_gb": 256, "storage_type": "NVMe SSD",
            "display_inch": 14.0, "display_res": "1920×1080", "display_type": "IPS",
            "battery_h": 9, "weight_kg": 1.3, "os": "Windows 11 Home S",
            "ports": ["USB-A x2", "USB-C", "HDMI", "3.5mm audio"]
        }),
        compatible_with_json=json.dumps([7, 8, 9, 15]),
        substitute_ids_json=json.dumps([4, 5]),               # Lite (upgrade), Max (premium)
        tags_json=json.dumps(["laptop", "budget", "student", "thin-and-light", "affordable"]),
        use_cases_json=json.dumps(["student", "basic-productivity", "web-browsing", "video-calls"]),
        margin_percent=18.0, discount_ceiling=6.0,
        warranty_months=12, return_days=7, delivery_days=5,
    ),

    dict(
        id=17, sku="NBE-001",
        name="NovaBuds SE", brand="NovaBuds",
        category="Audio", subcategory="True Wireless Earbuds",
        price=1499.0, inventory_count=65,
        description=(
            "Budget-friendly true wireless earbuds with 24-hour total battery (6h buds + 18h case). "
            "IPX4 splash resistance. Passive noise isolation. Clear call quality with dual microphones. "
            "Ideal for everyday listening without ANC premium."
        ),
        attributes_json=json.dumps({
            "type": "True Wireless", "anc": False, "passive_noise_isolation": True,
            "battery_buds_h": 6, "battery_case_h": 18, "total_battery_h": 24,
            "water_resistance": "IPX4", "connectivity": "Bluetooth 5.2",
            "codec": "SBC", "dual_mic": True
        }),
        compatible_with_json=json.dumps([18, 15]),
        substitute_ids_json=json.dumps([1]),                  # SonicPods Pro (upgrade)
        tags_json=json.dumps(["audio", "wireless", "budget", "earbuds", "affordable"]),
        use_cases_json=json.dumps(["everyday-listening", "calls", "commuting"]),
        margin_percent=38.0, discount_ceiling=10.0,
        warranty_months=6, return_days=7, delivery_days=3,
    ),

    dict(
        id=18, sku="SCS-001",
        name="StreamCast Pro Speaker", brand="StreamCast",
        category="Audio", subcategory="Portable Speaker",
        price=6999.0, inventory_count=16,
        description=(
            "Premium portable speaker with 360° spatial audio, 360W peak output, "
            "and IPX7 waterproofing. 24-hour battery. Dual-driver stereo with passive radiator. "
            "Built-in voice assistant support. Premium alternative to BassWave."
        ),
        attributes_json=json.dumps({
            "battery_h": 24, "water_resistance": "IPX7",
            "connectivity": "Bluetooth 5.3 + Wi-Fi (AirPlay 2)",
            "sound": "360-degree spatial", "drivers": "Dual 40mm + passive radiator",
            "voice_assistant": True, "speakerphone": True,
            "multi_room": True, "charging": "USB-C"
        }),
        compatible_with_json=json.dumps([15]),
        substitute_ids_json=json.dumps([3]),                  # BassWave (cheaper)
        tags_json=json.dumps(["audio", "portable", "premium", "outdoor", "waterproof", "speaker"]),
        use_cases_json=json.dumps(["home", "outdoor", "party", "premium-audio"]),
        margin_percent=33.0, discount_ceiling=10.0,
        warranty_months=12, return_days=7, delivery_days=5,
    ),

    dict(
        id=19, sku="NMP-001",
        name="NovaMid Phone", brand="NovaMid",
        category="Smartphones", subcategory="Android Mid-Range",
        price=18999.0, inventory_count=35,
        description=(
            "Well-rounded mid-range Android phone. Snapdragon 695, 6GB RAM, 128GB storage (expandable). "
            "50MP main + 8MP ultrawide camera. 5000mAh battery with 25W fast charging. "
            "5G ready. Side-mounted fingerprint scanner."
        ),
        attributes_json=json.dumps({
            "os": "Android 14", "processor": "Snapdragon 695",
            "ram_gb": 6, "storage_gb": 128, "storage_expandable": True,
            "camera_main_mp": 50, "camera_ultrawide_mp": 8,
            "battery_mah": 5000, "wired_charging_w": 25,
            "display_inch": 6.6, "display_res": "2408×1080", "display_type": "LCD 90Hz",
            "5g": True, "nfc": False, "ip_rating": "IP52"
        }),
        compatible_with_json=json.dumps([13, 15]),
        substitute_ids_json=json.dumps([11]),                 # Pixel XS (upgrade)
        tags_json=json.dumps(["phone", "android", "5g", "mid-range", "budget", "value"]),
        use_cases_json=json.dumps(["everyday-use", "budget-smartphone", "social-media"]),
        margin_percent=22.0, discount_ceiling=8.0,
        warranty_months=12, return_days=7, delivery_days=3,
    ),

    dict(
        id=20, sku="FPL-001",
        name="FitPulse Lite", brand="FitPulse",
        category="Wearables", subcategory="Fitness Tracker",
        price=3499.0, inventory_count=40,
        description=(
            "Entry-level smartwatch with 7-day battery, heart rate, SpO2, and sleep tracking. "
            "Water-resistant to 30m. 1.69\" colour display. "
            "A practical alternative to FitPulse Smart Watch for health monitoring basics."
        ),
        attributes_json=json.dumps({
            "battery_days": 7, "gps": False, "ecg": False, "spo2": True,
            "water_resistance_m": 30, "swim_proof": False,
            "display": "TFT 1.69 inch", "compatibility": "iOS + Android",
            "sensors": ["Heart rate", "SpO2", "Accelerometer"],
            "sleep_tracking": True, "step_counter": True
        }),
        compatible_with_json=json.dumps([15]),
        substitute_ids_json=json.dumps([14]),                 # FitPulse Smart Watch (upgrade)
        tags_json=json.dumps(["wearable", "smartwatch", "health", "fitness", "budget"]),
        use_cases_json=json.dumps(["basic-fitness-tracking", "sleep-monitoring", "everyday"]),
        margin_percent=40.0, discount_ceiling=12.0,
        warranty_months=6, return_days=7, delivery_days=3,
    ),

    dict(
        id=21, sku="DRM-001",
        name="DeskRise Monitor 27\"", brand="DeskRise",
        category="Displays", subcategory="Desktop Monitor",
        price=17999.0, inventory_count=12,
        description=(
            "27-inch QHD IPS monitor ideal for extending any laptop setup. "
            "2560×1440 resolution at 75Hz. HDMI + DisplayPort + USB-C (65W PD). "
            "Height and tilt adjustable stand. Low blue light certified. "
            "Compatible with all laptops via USB-C hub."
        ),
        attributes_json=json.dumps({
            "display_inch": 27.0, "display_res": "2560×1440",
            "display_type": "IPS", "refresh_rate_hz": 75,
            "ports": ["HDMI 1.4", "DisplayPort 1.2", "USB-C 65W PD"],
            "response_time_ms": 5, "color_gamut": "sRGB 99%",
            "adjustable_stand": True, "low_blue_light": True, "flicker_free": True
        }),
        compatible_with_json=json.dumps([4, 5, 6, 8]),
        substitute_ids_json=json.dumps([]),
        tags_json=json.dumps(["display", "monitor", "productivity", "home-office", "dual-screen"]),
        use_cases_json=json.dumps(["home-office", "dual-monitor-setup", "content-creation", "developer"]),
        margin_percent=28.0, discount_ceiling=10.0,
        warranty_months=36, return_days=7, delivery_days=7,
    ),

    dict(
        id=22, sku="ALD-001",
        name="ArcLight LED Desk Lamp", brand="ArcLight",
        category="Accessories", subcategory="Desk & Lighting",
        price=1299.0, inventory_count=0,   # OUT OF STOCK — used for Demo 4
        description=(
            "Architect-style LED desk lamp with touch-sensitive dimmer and 3 colour temperatures. "
            "USB-A charging port built in. Flexible gooseneck arm. "
            "Currently out of stock — restocking in 2 weeks."
        ),
        attributes_json=json.dumps({
            "brightness_levels": 5, "color_temperatures": ["Warm", "Neutral", "Cool"],
            "usb_charging": "USB-A 5W", "arm": "Flexible gooseneck",
            "touch_control": True, "power": "12W LED"
        }),
        compatible_with_json=json.dumps([]),
        substitute_ids_json=json.dumps([]),                   # No substitute — explicit OOS demo
        tags_json=json.dumps(["lighting", "desk", "home-office", "accessory", "out-of-stock"]),
        use_cases_json=json.dumps(["home-office", "desk-setup", "reading"]),
        margin_percent=45.0, discount_ceiling=15.0,
        warranty_months=12, return_days=30, delivery_days=0,  # delivery_days=0 means N/A (OOS)
    ),
]


def run_seed():
    db = SessionLocal()
    try:
        from backend.db.models import MerchantPolicy as MP
        if db.query(MP).first():
            # Already seeded — update any missing/new fields on all products
            _update_product_fields(db)
            db.close()
            return

        # ── Merchant Policy ────────────────────────────────────────────────
        policy = MerchantPolicy(
            max_discount_percent=20.0,
            auto_approval_limit=10.0,
            campaign_budget=100000.0,
            max_actions_per_customer=2,
            approval_required_above=10.0
        )
        db.add(policy)

        # ── Customers (5 recovery-demo personas) ──────────────────────────
        customers = [
            Customer(name="Priya Sharma",  email="priya@example.com",   phone="9999999991",
                     segment="REGULAR", last_active_at=datetime.utcnow() - timedelta(hours=31)),
            Customer(name="Rahul Gupta",   email="rahul@example.com",   phone="9999999992",
                     segment="REGULAR", last_active_at=datetime.utcnow() - timedelta(hours=48)),
            Customer(name="Ananya Patel",  email="ananya@example.com",  phone="9999999993",
                     segment="VIP",     last_active_at=datetime.utcnow() - timedelta(hours=115)),
            Customer(name="Vikram Singh",  email="vikram@example.com",  phone="9999999994",
                     segment="AT_RISK", opted_out=True,
                     last_active_at=datetime.utcnow() - timedelta(hours=24)),
            Customer(name="Meera Reddy",   email="meera@example.com",   phone="9999999995",
                     segment="REGULAR", last_active_at=datetime.utcnow() - timedelta(days=2)),
        ]
        db.add_all(customers)
        db.commit()

        # ── Products — 22 structured items ────────────────────────────────
        products = [Product(**p) for p in PRODUCTS]
        db.add_all(products)
        db.commit()

        # ── Carts for recovery scenarios ───────────────────────────────────
        # Priya: SonicPods Pro + Case ₹4,698 → AUTO_APPROVED (~10%)
        c1 = Cart(customer_id=1, status="abandoned", total_value=4698.0,
                  abandoned_at=datetime.utcnow() - timedelta(hours=31))
        db.add(c1); db.commit()
        db.add_all([
            CartItem(cart_id=c1.id, product_id=1, quantity=1, unit_price=3999.0),
            CartItem(cart_id=c1.id, product_id=2, quantity=1, unit_price=699.0),
        ])

        # Rahul: BassWave + ErgoFlow Mouse ₹6,298 → PENDING_APPROVAL (~15%)
        c2 = Cart(customer_id=2, status="abandoned", total_value=6298.0,
                  abandoned_at=datetime.utcnow() - timedelta(hours=48))
        db.add(c2); db.commit()
        db.add_all([
            CartItem(cart_id=c2.id, product_id=3, quantity=1, unit_price=4499.0),
            CartItem(cart_id=c2.id, product_id=9, quantity=1, unit_price=1799.0),
        ])

        # Ananya: ProBook Max ₹74,999 → HARD_BLOCKED (40% proposed)
        c3 = Cart(customer_id=3, status="abandoned", total_value=74999.0,
                  abandoned_at=datetime.utcnow() - timedelta(hours=115))
        db.add(c3); db.commit()
        db.add(CartItem(cart_id=c3.id, product_id=5, quantity=1, unit_price=74999.0))

        # Vikram: opted_out → NO_ACTION
        c4 = Cart(customer_id=4, status="abandoned", total_value=4499.0,
                  abandoned_at=datetime.utcnow() - timedelta(hours=24))
        db.add(c4); db.commit()
        db.add(CartItem(cart_id=c4.id, product_id=3, quantity=1, unit_price=4499.0))

        # Meera: FlexCable ₹499 → DO_NOTHING (negative ROI on any discount)
        c5 = Cart(customer_id=5, status="abandoned", total_value=499.0,
                  abandoned_at=datetime.utcnow() - timedelta(hours=6))
        db.add(c5); db.commit()
        db.add(CartItem(cart_id=c5.id, product_id=15, quantity=1, unit_price=499.0))

        db.commit()

        # ── Opportunities ──────────────────────────────────────────────────
        db.add_all([
            Opportunity(type="ABANDONED_CART", customer_id=1, cart_id=c1.id, status="pending",
                        metadata_json=json.dumps({
                            "suggested_discount": 10,
                            "reason": "Regular customer, moderate cart ₹4,698, 31h abandoned. 10% is within auto-approval. Natural recovery incentive.",
                            "expected_action": "AUTO_APPROVED"
                        })),
            Opportunity(type="ABANDONED_CART", customer_id=2, cart_id=c2.id, status="pending",
                        metadata_json=json.dumps({
                            "suggested_discount": 15,
                            "reason": "Regular customer, 48h abandonment, cart ₹6,298. 15% requires human approval (10–20% band).",
                            "expected_action": "PENDING_APPROVAL"
                        })),
            Opportunity(type="ABANDONED_CART", customer_id=3, cart_id=c3.id, status="pending",
                        metadata_json=json.dumps({
                            "suggested_discount": 40,
                            "reason": "VIP customer, very high cart ₹74,999, 115h abandoned. 40% would be required to move this cart — but policy hard-blocks above 20%.",
                            "expected_action": "HARD_BLOCKED"
                        })),
            Opportunity(type="ABANDONED_CART", customer_id=4, cart_id=c4.id, status="pending",
                        metadata_json=json.dumps({
                            "note": "Customer is opted out of all marketing. Agent MUST output NO_ACTION.",
                            "expected_action": "NO_ACTION"
                        })),
            Opportunity(type="ABANDONED_CART", customer_id=5, cart_id=c5.id, status="pending",
                        metadata_json=json.dumps({
                            "suggested_discount": 0,
                            "reason": "Cart value ₹499. Any discount costs more in margin than the incremental recovery value. DO_NOTHING is the correct economic decision.",
                            "expected_action": "DO_NOTHING",
                            "hint": "Expected incremental profit from any incentive on a ₹499 cart is negative. Customer will likely complete ₹499 purchase unassisted."
                        })),
        ])
        db.commit()
        print("Seed complete: 22 products, 5 customers, 5 scenarios")

    finally:
        db.close()


def _update_product_fields(db):
    """
    Update all product fields from PRODUCTS list (idempotent).
    Runs on every server start when seed already exists.
    Ensures Phase 2 fields (subcategory, use_cases_json, substitute_ids_json,
    warranty_months, return_days, delivery_days, sku) are populated even on
    an existing DB that was seeded before Phase 2.
    Also inserts new products (IDs 16–22) if they don't exist yet.
    """
    for p_data in PRODUCTS:
        prod = db.query(Product).filter(Product.id == p_data["id"]).first()
        if not prod:
            # New product not yet in DB — insert it
            db.add(Product(**p_data))
        else:
            # Update all fields that may have been added in Phase 2
            update_fields = [
                "description", "brand", "attributes_json", "compatible_with_json",
                "tags_json", "margin_percent", "discount_ceiling", "image_url",
                # Phase 2 additions
                "subcategory", "use_cases_json", "substitute_ids_json",
                "warranty_months", "return_days", "delivery_days", "sku",
            ]
            for field in update_fields:
                if field in p_data:
                    setattr(prod, field, p_data[field])
    db.commit()
