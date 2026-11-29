"""
scripts/download_model.py
Phase 2C.3 — Download MiniLM-L6-v2 ONNX INT8 quantized model.

Downloads the pre-quantized ONNX model directly from HuggingFace Hub.
No local quantization step needed — saves ~23MB to models/.

Run:
    python scripts/download_model.py

Requires:
    pip install huggingface_hub onnxruntime

Output:
    models/minilm_l6_int8.onnx   — quantized ONNX model (~23MB)
"""
from __future__ import annotations

import sys
import io
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

MODELS_DIR = Path("models")
MODELS_DIR.mkdir(exist_ok=True)
OUTPUT_PATH = MODELS_DIR / "minilm_l6_int8.onnx"

# Pre-quantized INT8 ONNX available on HuggingFace Hub
REPO_ID  = "sentence-transformers/all-MiniLM-L6-v2"
FILENAME = "onnx/model_quantized.onnx"


def download():
    if OUTPUT_PATH.exists():
        size_mb = OUTPUT_PATH.stat().st_size / (1024 * 1024)
        print(f"Model already exists: {OUTPUT_PATH} ({size_mb:.1f}MB)")
        return True

    try:
        from huggingface_hub import hf_hub_download
        import shutil

        print(f"Downloading {REPO_ID}/{FILENAME}...")
        print("(This is ~23MB — pre-quantized INT8, no compilation needed)")

        cached = hf_hub_download(
            repo_id=REPO_ID,
            filename=FILENAME,
        )
        shutil.copy(cached, OUTPUT_PATH)
        size_mb = OUTPUT_PATH.stat().st_size / (1024 * 1024)
        print(f"Saved to: {OUTPUT_PATH} ({size_mb:.1f}MB)")
        return True

    except Exception as exc:
        # Fallback: try downloading via sentence-transformers
        print(f"huggingface_hub download failed: {exc}")
        print("Trying via sentence-transformers export...")
        try:
            return download_via_sentence_transformers()
        except Exception as exc2:
            print(f"Both download methods failed: {exc2}")
            print("\nManual alternative:")
            print(f"  1. Visit: https://huggingface.co/{REPO_ID}/tree/main/onnx")
            print(f"  2. Download: model_quantized.onnx")
            print(f"  3. Save as: {OUTPUT_PATH}")
            return False


def download_via_sentence_transformers():
    """Fallback: load model via sentence-transformers and export to ONNX."""
    from sentence_transformers import SentenceTransformer
    from pathlib import Path
    import shutil

    print("Loading sentence-transformers model (may download ~85MB)...")
    model = SentenceTransformer("all-MiniLM-L6-v2")

    # Save in ONNX format via optimum if available
    try:
        from optimum.onnxruntime import ORTModelForFeatureExtraction
        from transformers import AutoTokenizer

        tmp_dir = MODELS_DIR / "tmp_onnx_export"
        tmp_dir.mkdir(exist_ok=True)

        print("Exporting to ONNX via optimum...")
        ort_model = ORTModelForFeatureExtraction.from_pretrained(
            "sentence-transformers/all-MiniLM-L6-v2",
            export=True,
        )
        ort_model.save_pretrained(str(tmp_dir))
        onnx_file = tmp_dir / "model.onnx"
        if onnx_file.exists():
            shutil.copy(onnx_file, OUTPUT_PATH)
            print(f"Exported to: {OUTPUT_PATH}")
            return True

    except ImportError:
        pass

    # Final fallback: save FP32 ONNX via torch.onnx
    try:
        import torch
        from transformers import AutoTokenizer, AutoModel

        print("Exporting FP32 ONNX via torch.onnx.export...")
        tokenizer = AutoTokenizer.from_pretrained("sentence-transformers/all-MiniLM-L6-v2")
        hf_model  = AutoModel.from_pretrained("sentence-transformers/all-MiniLM-L6-v2")
        hf_model.eval()

        dummy = tokenizer("hello world", return_tensors="pt", max_length=64, truncation=True, padding=True)
        with torch.no_grad():
            torch.onnx.export(
                hf_model,
                (dummy["input_ids"], dummy["attention_mask"]),
                str(OUTPUT_PATH),
                input_names=["input_ids", "attention_mask"],
                output_names=["last_hidden_state"],
                dynamic_axes={"input_ids": {0:"batch",1:"seq"}, "attention_mask": {0:"batch",1:"seq"}},
                opset_version=14,
            )
        size_mb = OUTPUT_PATH.stat().st_size / (1024 * 1024)
        print(f"FP32 ONNX exported: {OUTPUT_PATH} ({size_mb:.1f}MB)")
        return True
    except Exception as exc:
        raise RuntimeError(f"torch.onnx.export failed: {exc}") from exc


if __name__ == "__main__":
    success = download()
    sys.exit(0 if success else 1)
