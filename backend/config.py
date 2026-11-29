import os
from dotenv import load_dotenv

# Load .env first so os.getenv picks them up
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), '..', '.env'), override=True)


class Settings:
    GEMINI_API_KEY:    str  = os.getenv("GEMINI_API_KEY", "")
    GROQ_API_KEY:      str  = os.getenv("GROQ_API_KEY", "")
    RAZORPAY_KEY_ID:   str  = os.getenv("RAZORPAY_KEY_ID", "")
    RAZORPAY_KEY_SECRET: str = os.getenv("RAZORPAY_KEY_SECRET", "")
    DATABASE_URL:      str  = os.getenv("DATABASE_URL", "sqlite:///./merchant.db")
    CORS_ORIGINS:      list = [x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")]

    # Phase 2A — Intelligence Layer feature flag.
    # Set INTELLIGENCE_LAYER=true in .env to enable the deterministic commerce
    # parser in the conversation path. When false (default), Phase 1 LLM-only
    # behavior is fully preserved.
    INTELLIGENCE_LAYER: bool = os.getenv("INTELLIGENCE_LAYER", "false").lower() == "true"

    # Phase 2C — Commerce Intelligence Model (CIM) feature flag.
    # Enables the three-tier ML cascade: Rules → TF-IDF+SVC → MiniLM ONNX → LLM.
    # Requires INTELLIGENCE_LAYER=true to take effect.
    # Default: false (Phase 2A/2B behavior preserved until explicitly enabled).
    ML_INTELLIGENCE: bool = os.getenv("ML_INTELLIGENCE", "false").lower() == "true"

    # Tier confidence thresholds (configurable without code changes)
    ML_TIER1_THRESHOLD: float = float(os.getenv("ML_TIER1_THRESHOLD", "0.88"))
    ML_TIER2_THRESHOLD: float = float(os.getenv("ML_TIER2_THRESHOLD", "0.82"))
    ML_TIER3_THRESHOLD: float = float(os.getenv("ML_TIER3_THRESHOLD", "0.75"))
    ML_MUTATION_THRESHOLD: float = float(os.getenv("ML_MUTATION_THRESHOLD", "0.87"))

    # Model artifact paths (relative to project root)
    ML_TIER2_MODEL:  str = os.getenv("ML_TIER2_MODEL",  "models/tier2_cim.pkl")
    ML_TIER3_ONNX:   str = os.getenv("ML_TIER3_ONNX",   "models/minilm_l6_int8.onnx")
    ML_TIER3_HEAD:   str = os.getenv("ML_TIER3_HEAD",   "models/tier3_head.pkl")


settings = Settings()
