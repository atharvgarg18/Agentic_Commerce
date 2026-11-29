"""
scripts/train_tier2.py
Phase 2C.2 — Train the Tier 2 TF-IDF + LinearSVC classifier.

Trains on data/intent_dataset.jsonl (train split only),
evaluates on validation split, saves to models/tier2_cim.pkl.

Run:
    python scripts/train_tier2.py

Output:
    models/tier2_cim.pkl        — trained pipeline
    models/tier2_classes.json   — class list (for runtime verification)
"""
from __future__ import annotations

import json
import sys
import io
import time
from pathlib import Path
from collections import Counter

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

DATA_PATH = Path("data/intent_dataset.jsonl")
MODELS_DIR = Path("models")
MODELS_DIR.mkdir(exist_ok=True)


def load_split(split: str) -> tuple[list[str], list[str]]:
    """Load texts and labels for a given dataset split."""
    X, y = [], []
    with open(DATA_PATH, encoding="utf-8") as f:
        for line in f:
            ex = json.loads(line.strip())
            if ex.get("split") == split:
                prefix = ex.get("context_prefix", "")
                text = (prefix + " " + ex["text"]).strip().lower()
                X.append(text)
                y.append(ex["intent"])
    return X, y


def train():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.pipeline import Pipeline, FeatureUnion
    from sklearn.svm import LinearSVC
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.metrics import classification_report, accuracy_score
    import joblib

    print("=" * 60)
    print("  Phase 2C — Tier 2 Training: TF-IDF + LinearSVC")
    print("=" * 60)

    # Load data
    X_train, y_train = load_split("train")
    X_val, y_val     = load_split("val")

    print(f"\nTraining examples: {len(X_train)}")
    print(f"Validation examples: {len(X_val)}")

    label_counts = Counter(y_train)
    print(f"\nPer-class training counts:")
    for intent, cnt in sorted(label_counts.items()):
        bar = "█" * (cnt // 2)
        print(f"  {intent:<25} {cnt:>3}  {bar}")

    # Build pipeline
    word_vec = TfidfVectorizer(
        ngram_range=(1, 3),
        max_features=15000,
        sublinear_tf=True,
        min_df=1,
        analyzer="word",
        strip_accents="unicode",
    )
    char_vec = TfidfVectorizer(
        ngram_range=(3, 5),
        max_features=10000,
        sublinear_tf=True,
        min_df=1,
        analyzer="char_wb",
    )

    pipeline = Pipeline([
        ("features", FeatureUnion([
            ("word", word_vec),
            ("char", char_vec),
        ])),
        ("clf", CalibratedClassifierCV(
            LinearSVC(C=1.0, max_iter=2000, class_weight="balanced"),
            cv=min(3, min(label_counts.values())),  # cv ≤ min class size
        )),
    ])

    # Train
    print(f"\nTraining...")
    t0 = time.perf_counter()
    pipeline.fit(X_train, y_train)
    train_time = time.perf_counter() - t0
    print(f"Training completed in {train_time:.2f}s")

    # Validate
    print(f"\nValidation results:")
    y_pred_val = pipeline.predict(X_val)
    acc = accuracy_score(y_val, y_pred_val)
    print(f"  Accuracy: {acc*100:.1f}%")
    print()
    print(classification_report(y_val, y_pred_val, zero_division=0))

    # Latency benchmark
    latencies = []
    for x in X_val[:50]:
        t0 = time.perf_counter()
        pipeline.predict([x])
        latencies.append((time.perf_counter() - t0) * 1000)
    mean_lat = sum(latencies) / len(latencies)
    p95_lat  = sorted(latencies)[int(0.95 * len(latencies))]
    print(f"  Inference latency: mean={mean_lat:.3f}ms  p95={p95_lat:.3f}ms")

    # Model size
    model_path = MODELS_DIR / "tier2_cim.pkl"
    joblib.dump(pipeline, model_path, compress=3)
    size_kb = model_path.stat().st_size / 1024
    print(f"\n  Model saved: {model_path}  ({size_kb:.1f} KB)")

    # Save class list for runtime verification
    classes_path = MODELS_DIR / "tier2_classes.json"
    with open(classes_path, "w") as f:
        json.dump(list(pipeline.classes_), f, indent=2)
    print(f"  Classes saved: {classes_path}")

    print(f"\n{'='*60}")
    print(f"  Tier 2 training complete.")
    print(f"  Accuracy: {acc*100:.1f}%  |  Mean latency: {mean_lat:.3f}ms")
    print(f"{'='*60}")

    return acc, mean_lat


if __name__ == "__main__":
    train()
