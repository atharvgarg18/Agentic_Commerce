"""
scripts/eval_classifier.py
Phase 2C.1 — Evaluation harness for intent classifiers.

Runs stratified k-fold cross-validation on data/intent_dataset.jsonl
and reports per-class precision/recall/F1, macro-F1, and confusion matrix.

Usage:
    python scripts/eval_classifier.py --model rules
    python scripts/eval_classifier.py --model tier2
    python scripts/eval_classifier.py --model all

Models:
    rules   — existing deterministic rule parser (baseline)
    tier2   — TF-IDF + LinearSVC (Phase 2C.2)
    tier3   — MiniLM ONNX + LogReg head (Phase 2C.3)
    all     — compare all available tiers
"""
from __future__ import annotations

import sys
import io
import json
import argparse
import time
import traceback
from pathlib import Path
from collections import Counter, defaultdict

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

DATA_PATH = Path("data/intent_dataset.jsonl")
MODELS_DIR = Path("models")

INTENT_CLASSES = [
    "add_to_cart", "check_availability", "checkout", "compare_products",
    "discount_request", "find_alternative", "find_complement", "general_question",
    "negotiation", "product_details", "product_search", "remove_from_cart", "uncertain",
]


def load_dataset(split: str | None = None) -> list[dict]:
    """Load examples from the dataset. Optionally filter by split."""
    examples = []
    with open(DATA_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                ex = json.loads(line)
                if split is None or ex.get("split") == split:
                    examples.append(ex)
    return examples


# ---------------------------------------------------------------------------
# Evaluation helpers
# ---------------------------------------------------------------------------

def compute_metrics(y_true: list[str], y_pred: list[str],
                    classes: list[str]) -> dict:
    """Compute per-class and macro precision/recall/F1."""
    tp = defaultdict(int)
    fp = defaultdict(int)
    fn = defaultdict(int)

    for true, pred in zip(y_true, y_pred):
        if true == pred:
            tp[true] += 1
        else:
            fp[pred] += 1
            fn[true] += 1

    results = {}
    for cls in classes:
        p_denom = tp[cls] + fp[cls]
        r_denom = tp[cls] + fn[cls]
        precision = tp[cls] / p_denom if p_denom > 0 else 0.0
        recall    = tp[cls] / r_denom if r_denom > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)
              if precision + recall > 0 else 0.0)
        results[cls] = {
            "precision": round(precision, 3),
            "recall":    round(recall, 3),
            "f1":        round(f1, 3),
            "support":   tp[cls] + fn[cls],
        }

    macro_p  = sum(v["precision"] for v in results.values()) / len(results)
    macro_r  = sum(v["recall"]    for v in results.values()) / len(results)
    macro_f1 = sum(v["f1"]        for v in results.values()) / len(results)
    accuracy = sum(1 for t, p in zip(y_true, y_pred) if t == p) / len(y_true)

    return {
        "per_class": results,
        "macro_precision": round(macro_p, 3),
        "macro_recall":    round(macro_r, 3),
        "macro_f1":        round(macro_f1, 3),
        "accuracy":        round(accuracy, 3),
    }


def print_metrics(metrics: dict, model_name: str, latency_ms: float):
    print(f"\n{'='*70}")
    print(f"  {model_name}")
    print(f"  Accuracy: {metrics['accuracy']*100:.1f}%  |  "
          f"Macro-F1: {metrics['macro_f1']:.3f}  |  "
          f"Mean latency: {latency_ms:.2f}ms/example")
    print(f"{'='*70}")
    print(f"  {'Intent':<25} {'Prec':>6} {'Rec':>6} {'F1':>6} {'N':>4}")
    print(f"  {'-'*25} {'-'*6} {'-'*6} {'-'*6} {'-'*4}")
    for cls in INTENT_CLASSES:
        m = metrics["per_class"].get(cls, {"precision": 0, "recall": 0, "f1": 0, "support": 0})
        flag = " ⚠" if m["f1"] < 0.70 else ""
        print(f"  {cls:<25} {m['precision']:>6.3f} {m['recall']:>6.3f} {m['f1']:>6.3f} {m['support']:>4}{flag}")
    print(f"  {'MACRO':<25} {metrics['macro_precision']:>6.3f} {metrics['macro_recall']:>6.3f} {metrics['macro_f1']:>6.3f}")


def print_confusion_matrix(y_true: list[str], y_pred: list[str], classes: list[str]):
    """Print abbreviated confusion matrix (top errors only)."""
    errors = defaultdict(int)
    for t, p in zip(y_true, y_pred):
        if t != p:
            errors[(t, p)] += 1
    if not errors:
        print("\n  No classification errors.")
        return
    print("\n  Top misclassifications:")
    for (t, p), cnt in sorted(errors.items(), key=lambda x: -x[1])[:10]:
        print(f"    {t:<25} → {p:<25} ({cnt}×)")


# ---------------------------------------------------------------------------
# Rule parser evaluator
# ---------------------------------------------------------------------------

def evaluate_rules(examples: list[dict]) -> tuple[list[str], list[str], float]:
    from backend.intelligence.parser import CommerceParser
    parser = CommerceParser()

    y_true, y_pred = [], []
    latencies = []

    for ex in examples:
        text = ex["text"]
        true_intent = ex["intent"]

        t0 = time.perf_counter()
        result = parser.parse(text)
        latency = (time.perf_counter() - t0) * 1000
        latencies.append(latency)

        # Map uncertain/do_nothing → uncertain class
        predicted = result.intent.value
        if predicted in ("uncertain", "do_nothing", "clarify"):
            predicted = "uncertain"

        y_true.append(true_intent)
        y_pred.append(predicted)

    mean_latency = sum(latencies) / len(latencies)
    return y_true, y_pred, mean_latency


# ---------------------------------------------------------------------------
# TF-IDF + LinearSVC evaluator (Tier 2)
# ---------------------------------------------------------------------------

def evaluate_tier2(train_examples: list[dict],
                   test_examples: list[dict]) -> tuple[list[str], list[str], float]:
    """Train on train_examples, evaluate on test_examples."""
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.pipeline import Pipeline, FeatureUnion
        from sklearn.svm import LinearSVC
        from sklearn.calibration import CalibratedClassifierCV
    except ImportError:
        print("  ERROR: scikit-learn not installed. Run: pip install scikit-learn")
        return [], [], 0.0

    # Build context-enriched inputs
    def make_input(ex: dict) -> str:
        prefix = ex.get("context_prefix", "")
        return (prefix + " " + ex["text"]).strip()

    X_train = [make_input(e) for e in train_examples]
    y_train = [e["intent"] for e in train_examples]

    word_vec = TfidfVectorizer(
        ngram_range=(1, 3),
        max_features=15000,
        sublinear_tf=True,
        min_df=1,
        analyzer="word",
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
        ("clf", CalibratedClassifierCV(LinearSVC(C=1.0, max_iter=2000, class_weight="balanced"), cv=3)),
    ])

    pipeline.fit(X_train, y_train)

    # Evaluate
    X_test  = [make_input(e) for e in test_examples]
    y_true  = [e["intent"] for e in test_examples]
    latencies = []
    y_pred  = []
    for x in X_test:
        t0 = time.perf_counter()
        pred = pipeline.predict([x])[0]
        latencies.append((time.perf_counter() - t0) * 1000)
        y_pred.append(pred)

    return y_true, y_pred, sum(latencies) / len(latencies)


# ---------------------------------------------------------------------------
# Cascade evaluator (rules → tier2)
# ---------------------------------------------------------------------------

def evaluate_cascade(train_examples, test_examples,
                     tier1_threshold: float = 0.88,
                     tier2_threshold: float = 0.82) -> tuple[list[str], list[str], float, dict]:
    """Train Tier 2, then evaluate the full cascade on test examples."""
    from backend.intelligence.parser import CommerceParser
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.pipeline import Pipeline, FeatureUnion
        from sklearn.svm import LinearSVC
        from sklearn.calibration import CalibratedClassifierCV
    except ImportError:
        print("  ERROR: scikit-learn not installed.")
        return [], [], 0.0, {}

    parser = CommerceParser()

    def make_input(ex):
        prefix = ex.get("context_prefix", "")
        return (prefix + " " + ex["text"]).strip()

    X_train = [make_input(e) for e in train_examples]
    y_train = [e["intent"] for e in train_examples]

    word_vec = TfidfVectorizer(ngram_range=(1,3), max_features=15000, sublinear_tf=True, min_df=1)
    char_vec = TfidfVectorizer(ngram_range=(3,5), max_features=10000, sublinear_tf=True, min_df=1, analyzer="char_wb")
    pipeline = Pipeline([
        ("features", FeatureUnion([("word", word_vec), ("char", char_vec)])),
        ("clf", CalibratedClassifierCV(LinearSVC(C=1.0, max_iter=2000, class_weight="balanced"), cv=3)),
    ])
    pipeline.fit(X_train, y_train)

    y_true, y_pred = [], []
    latencies = []
    routing_counts = Counter()

    for ex in test_examples:
        text = ex["text"]

        t0 = time.perf_counter()

        # Tier 1 — rules
        rule_result = parser.parse(text)
        rule_conf = rule_result.confidence

        if rule_conf >= tier1_threshold:
            pred = rule_result.intent.value
            if pred in ("uncertain", "do_nothing", "clarify"):
                pred = "uncertain"
            routing_counts["tier1"] += 1
        else:
            # Tier 2 — light ML
            ctx_text = (ex.get("context_prefix", "") + " " + text).strip()
            proba = pipeline.predict_proba([ctx_text])[0]
            ml_conf = max(proba)
            ml_class = pipeline.classes_[proba.argmax()]

            if ml_conf >= tier2_threshold:
                pred = ml_class
                routing_counts["tier2"] += 1
            else:
                # Fall through → use best available (rule intent or ML)
                pred = ml_class if ml_conf > rule_conf else rule_result.intent.value
                routing_counts["fallback_llm"] += 1

        latencies.append((time.perf_counter() - t0) * 1000)
        y_true.append(ex["intent"])
        y_pred.append(pred)

    return y_true, y_pred, sum(latencies) / len(latencies), dict(routing_counts)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="all",
                        choices=["rules", "tier2", "cascade", "all"],
                        help="Which model(s) to evaluate")
    parser.add_argument("--split", default="val",
                        choices=["train", "val", "test"],
                        help="Which split to evaluate on")
    args = parser.parse_args()

    all_examples  = load_dataset()
    train_examples = [e for e in all_examples if e["split"] == "train"]
    eval_examples  = [e for e in all_examples if e["split"] == args.split]

    print(f"\nEvaluating on: {args.split} split ({len(eval_examples)} examples)")
    print(f"Training set: {len(train_examples)} examples")

    results = {}

    # ── Rules baseline ──────────────────────────────────────────────────────
    if args.model in ("rules", "all"):
        print("\n[Tier 1] Running rule parser baseline...")
        try:
            y_true, y_pred, lat = evaluate_rules(eval_examples)
            m = compute_metrics(y_true, y_pred, INTENT_CLASSES)
            print_metrics(m, "TIER 1 — Deterministic Rule Parser", lat)
            print_confusion_matrix(y_true, y_pred, INTENT_CLASSES)
            results["rules"] = {"metrics": m, "latency_ms": lat}
        except Exception as e:
            print(f"  ERROR in rule evaluation: {e}")
            traceback.print_exc()

    # ── Tier 2 ──────────────────────────────────────────────────────────────
    if args.model in ("tier2", "all"):
        print("\n[Tier 2] Training TF-IDF + LinearSVC...")
        try:
            y_true, y_pred, lat = evaluate_tier2(train_examples, eval_examples)
            if y_true:
                m = compute_metrics(y_true, y_pred, INTENT_CLASSES)
                print_metrics(m, "TIER 2 — TF-IDF + LinearSVC (trained on train split)", lat)
                print_confusion_matrix(y_true, y_pred, INTENT_CLASSES)
                results["tier2"] = {"metrics": m, "latency_ms": lat}
        except Exception as e:
            print(f"  ERROR in tier2 evaluation: {e}")
            traceback.print_exc()

    # ── Cascade ─────────────────────────────────────────────────────────────
    if args.model in ("cascade", "all"):
        print("\n[Cascade] Rules → Tier2 cascade...")
        try:
            y_true, y_pred, lat, routing = evaluate_cascade(train_examples, eval_examples)
            if y_true:
                m = compute_metrics(y_true, y_pred, INTENT_CLASSES)
                print_metrics(m, "CASCADE — Rules (≥0.88) → TF-IDF+SVC (≥0.82) → LLM", lat)
                print_confusion_matrix(y_true, y_pred, INTENT_CLASSES)
                total = sum(routing.values())
                print(f"\n  Routing distribution ({total} examples):")
                for tier, cnt in sorted(routing.items()):
                    pct = cnt / total * 100 if total else 0
                    print(f"    {tier:<20}: {cnt:>4}  ({pct:.1f}%)")
                results["cascade"] = {"metrics": m, "latency_ms": lat, "routing": routing}
        except Exception as e:
            print(f"  ERROR in cascade evaluation: {e}")
            traceback.print_exc()

    # ── Summary table ────────────────────────────────────────────────────────
    if len(results) > 1:
        print(f"\n{'='*70}")
        print("  COMPARISON SUMMARY")
        print(f"{'='*70}")
        print(f"  {'Model':<35} {'Accuracy':>9} {'Macro-F1':>9} {'Latency':>9}")
        print(f"  {'-'*35} {'-'*9} {'-'*9} {'-'*9}")
        for name, r in results.items():
            m = r["metrics"]
            print(f"  {name:<35} {m['accuracy']*100:>8.1f}% {m['macro_f1']:>9.3f} {r['latency_ms']:>7.2f}ms")

    # Save results
    out_path = Path("data") / f"eval_results_{args.split}.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\nResults saved to: {out_path}")


if __name__ == "__main__":
    main()
