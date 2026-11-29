"""
scripts/export_onnx.py
Export MiniLM-L6-v2 to ONNX using sentence-transformers' built-in exporter.
Saves to models/minilm_l6_int8.onnx

Run after: pip install sentence-transformers onnxruntime
"""
from __future__ import annotations

import sys
import io
import shutil
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

MODELS_DIR  = Path("models")
OUTPUT_PATH = MODELS_DIR / "minilm_l6_int8.onnx"
MODEL_NAME  = "sentence-transformers/all-MiniLM-L6-v2"


def try_huggingface_hub():
    """Try different known ONNX paths on HuggingFace Hub."""
    from huggingface_hub import hf_hub_download
    # Known paths to try
    filenames = [
        "onnx/model_quantized.onnx",
        "onnx/model.onnx",
        "onnx/model_O3.onnx",
        "onnx/model_O2.onnx",
    ]
    for fn in filenames:
        try:
            print(f"Trying {MODEL_NAME}/{fn}...")
            cached = hf_hub_download(repo_id=MODEL_NAME, filename=fn)
            shutil.copy(cached, OUTPUT_PATH)
            size_mb = OUTPUT_PATH.stat().st_size / (1024*1024)
            print(f"Success: {OUTPUT_PATH} ({size_mb:.1f}MB)")
            return True
        except Exception as e:
            print(f"  Not found: {e}")
    return False


def try_sentence_transformers_export():
    """Export using sentence-transformers built-in .save() with ONNX backend."""
    print("\nTrying sentence-transformers ONNX export...")
    from sentence_transformers import SentenceTransformer
    import numpy as np

    model = SentenceTransformer(MODEL_NAME)

    # Approach 1: export via transformers + torch.onnx (onnxscript backend)
    try:
        import torch
        from transformers import AutoTokenizer, AutoModel
        print("Exporting via torch dynamo ONNX exporter...")
        tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
        hf_model = AutoModel.from_pretrained(MODEL_NAME).eval()

        dummy_text = "hello world test"
        enc = tokenizer(dummy_text, return_tensors="pt", truncation=True,
                        padding=True, max_length=64)

        class WrappedModel(torch.nn.Module):
            def __init__(self, m):
                super().__init__()
                self.m = m
            def forward(self, input_ids, attention_mask, token_type_ids):
                out = self.m(input_ids=input_ids, attention_mask=attention_mask,
                              token_type_ids=token_type_ids)
                # mean pool
                mask = attention_mask.unsqueeze(-1).float()
                pooled = (out.last_hidden_state * mask).sum(dim=1) / mask.sum(dim=1)
                norm = pooled.norm(dim=1, keepdim=True)
                return pooled / (norm + 1e-8)

        wrapped = WrappedModel(hf_model)
        dummy_tti = enc.get("token_type_ids", torch.zeros_like(enc["input_ids"]))
        export_path = str(OUTPUT_PATH)

        torch.onnx.export(
            wrapped,
            (enc["input_ids"], enc["attention_mask"], dummy_tti),
            export_path,
            input_names=["input_ids", "attention_mask", "token_type_ids"],
            output_names=["embedding"],
            dynamic_axes={
                "input_ids":      {0: "batch", 1: "seq"},
                "attention_mask": {0: "batch", 1: "seq"},
                "token_type_ids": {0: "batch", 1: "seq"},
            },
            opset_version=17,
        )
        size_mb = OUTPUT_PATH.stat().st_size / (1024*1024)
        print(f"Exported to: {OUTPUT_PATH} ({size_mb:.1f}MB)")
        return True
    except Exception as exc:
        print(f"torch.onnx.export failed: {exc}")

    return False


def try_encode_and_save_embeddings():
    """
    Ultimate fallback: use sentence-transformers directly (no ONNX) via
    a PyTorch wrapper that we save as the 'ONNX' file placeholder,
    and modify semantic_classifier.py to use sentence-transformers directly.
    """
    print("\nFallback: using sentence-transformers directly (no ONNX)")
    from sentence_transformers import SentenceTransformer
    import torch

    model = SentenceTransformer(MODEL_NAME)
    # Save model state dict as a simple torch file
    save_path = MODELS_DIR / "minilm_st_model"
    model.save(str(save_path))
    print(f"Model saved to: {save_path}")
    return save_path


if __name__ == "__main__":
    MODELS_DIR.mkdir(exist_ok=True)

    if OUTPUT_PATH.exists():
        size_mb = OUTPUT_PATH.stat().st_size / (1024*1024)
        print(f"Model already exists: {OUTPUT_PATH} ({size_mb:.1f}MB)")
        sys.exit(0)

    # Try HuggingFace Hub first
    if try_huggingface_hub():
        sys.exit(0)

    # Try sentence-transformers ONNX export
    if try_sentence_transformers_export():
        sys.exit(0)

    # Fallback to direct sentence-transformers usage
    st_path = try_encode_and_save_embeddings()
    if st_path:
        print(f"\nSentence-transformers model saved at: {st_path}")
        print("The Tier 3 classifier will use sentence-transformers directly.")
        # Create a sentinel file so train_tier3 knows to use ST path
        (MODELS_DIR / "use_sentence_transformers").touch()
        sys.exit(0)

    print("\nAll ONNX export methods failed.")
    sys.exit(1)
