"""
scripts/train_tier3.py
Phase 2C.3 — Train the Tier 3 semantic classifier.

Uses frozen MiniLM-L6-v2 sentence embeddings to encode the training set,
then trains a LogisticRegression head on top.

This approach gives genuine semantic ML without fine-tuning the transformer
weights — stable, fast, and works well at 30–50 examples per class.

Run:
    python scripts/train_tier3.py

Prerequisites:
    pip install sentence-transformers onnxruntime transformers
    python scripts/download_model.py   (or set MINILM_ONNX_PATH env var)

Output:
    models/tier3_head.pkl       — LogReg head + class list
"""
from __future__ import annotations

import json
import sys
import io
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

DATA_PATH  = Path("data/intent_dataset.jsonl")
MODELS_DIR = Path("models")
MODELS_DIR.mkdir(exist_ok=True)

TOKENIZER_NAME = "sentence-transformers/all-MiniLM-L6-v2"
ONNX_PATH      = MODELS_DIR / "minilm_l6_int8.onnx"


def load_split(split: str) -> tuple[list[str], list[str]]:
    X, y = [], []
    with open(DATA_PATH, encoding="utf-8") as f:
        for line in f:
            ex = json.loads(line.strip())
            if ex.get("split") == split:
                # Use raw text (no context prefix) for semantic embedding
                X.append(ex["text"].lower().strip())
                y.append(ex["intent"])
    return X, y


def mean_pool(token_embeddings, attention_mask):
    import numpy as np
    mask = attention_mask[:, :, None].astype(float)
    summed = (token_embeddings * mask).sum(axis=1)
    count  = mask.sum(axis=1)
    pooled = summed / count
    norm   = (pooled ** 2).sum(axis=1, keepdims=True) ** 0.5
    return pooled / (norm + 1e-8)


def encode_texts(texts: list[str], session, tokenizer) -> "np.ndarray":
    import numpy as np
    all_embeddings = []
    batch_size = 32

    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        encoded = tokenizer(
            batch,
            padding=True,
            truncation=True,
            max_length=64,
            return_tensors="np",
        )
        input_ids      = encoded["input_ids"].astype("int64")
        attention_mask = encoded["attention_mask"].astype("int64")
        token_type_ids = encoded.get("token_type_ids",
                                     __import__("numpy").zeros_like(input_ids)).astype("int64")

        outputs = session.run(None, {
            "input_ids":      input_ids,
            "attention_mask": attention_mask,
            "token_type_ids": token_type_ids,
        })
        # outputs[0]: (batch, seq_len, hidden_dim)
        embeddings = mean_pool(outputs[0], encoded["attention_mask"])
        all_embeddings.append(embeddings)

    return np.vstack(all_embeddings)


def train():
    import numpy as np
    import joblib
    import onnxruntime as ort
    from transformers import AutoTokenizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import classification_report, accuracy_score

    print("=" * 60)
    print("  Phase 2C — Tier 3 Training: MiniLM ONNX + LogReg head")
    print("=" * 60)

    # Check ONNX model
    if not ONNX_PATH.exists():
        print(f"\nERROR: ONNX model not found: {ONNX_PATH}")
        print("Run: python scripts/download_model.py")
        sys.exit(1)

    print(f"\nLoading ONNX model: {ONNX_PATH}")
    opts = ort.SessionOptions()
    opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    opts.intra_op_num_threads = 2
    session = ort.InferenceSession(str(ONNX_PATH), sess_options=opts,
                                    providers=["CPUExecutionProvider"])
    print(f"ONNX model inputs: {[i.name for i in session.get_inputs()]}")

    print(f"\nLoading tokenizer: {TOKENIZER_NAME}")
    tokenizer = AutoTokenizer.from_pretrained(TOKENIZER_NAME)

    # Load data
    X_train_raw, y_train = load_split("train")
    X_val_raw,   y_val   = load_split("val")
    print(f"\nTraining examples: {len(X_train_raw)}")
    print(f"Validation examples: {len(X_val_raw)}")

    # Encode training set
    print("\nEncoding training set (MiniLM ONNX)...")
    t0 = time.perf_counter()
    X_train = encode_texts(X_train_raw, session, tokenizer)
    encode_time = time.perf_counter() - t0
    print(f"Encoded {len(X_train)} examples → shape {X_train.shape} in {encode_time:.2f}s")

    # Encode validation set
    print("\nEncoding validation set...")
    X_val = encode_texts(X_val_raw, session, tokenizer)
    print(f"Encoded {len(X_val)} examples → shape {X_val.shape}")

    # Train LogReg head
    print("\nTraining LogisticRegression head...")
    t0 = time.perf_counter()
    head = LogisticRegression(
        C=5.0,
        max_iter=1000,
        solver="lbfgs",
        class_weight="balanced",
        random_state=42,
    )
    head.fit(X_train, y_train)
    train_time = time.perf_counter() - t0
    print(f"Training completed in {train_time:.2f}s")

    # Validate
    print("\nValidation results:")
    y_pred_val = head.predict(X_val)
    acc = accuracy_score(y_val, y_pred_val)
    print(f"  Accuracy: {acc*100:.1f}%")
    print()
    print(classification_report(y_val, y_pred_val, zero_division=0))

    # Inference latency (single example)
    latencies = []
    for raw_text in X_val_raw[:50]:
        t0 = time.perf_counter()
        emb = encode_texts([raw_text], session, tokenizer)
        head.predict_proba(emb)
        latencies.append((time.perf_counter() - t0) * 1000)
    mean_lat = sum(latencies) / len(latencies)
    p95_lat  = sorted(latencies)[int(0.95 * len(latencies))]
    print(f"  Inference latency: mean={mean_lat:.1f}ms  p95={p95_lat:.1f}ms")

    # Save
    head_path = MODELS_DIR / "tier3_head.pkl"
    classes = list(head.classes_)
    joblib.dump({
        "head": head,
        "classes": classes,
        "tokenizer_name": TOKENIZER_NAME,
        "onnx_path": str(ONNX_PATH),
        "embedding_dim": X_train.shape[1],
    }, head_path)
    size_kb = head_path.stat().st_size / 1024
    print(f"\n  Head saved: {head_path}  ({size_kb:.1f} KB)")

    print(f"\n{'='*60}")
    print(f"  Tier 3 training complete.")
    print(f"  Accuracy: {acc*100:.1f}%  |  Mean latency: {mean_lat:.1f}ms")
    print(f"{'='*60}")

    return acc, mean_lat


if __name__ == "__main__":
    train()
