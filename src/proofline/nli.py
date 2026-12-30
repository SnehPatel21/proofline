"""Conflict or gap? A small inference model reads the grounding model's explanation and names the kind of failure.

The grounding model knows when a claim is not supported, but it cannot say whether the record rules the claim out or
only stays silent. Asked directly it calls everything a conflict, and a 4B chat model calls everything a gap. Its own
explanation does hold the answer, so a 0.2 GB entailment model reads that, on the CPU, in well under 0.1 s.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
import urllib.request
from functools import cached_property
from pathlib import Path
from typing import Any

REPOSITORY = "Xenova/nli-deberta-v3-base"        # ONNX export of cross-encoder/nli-deberta-v3-base, Apache 2.0
REVISION = "80a99030ce45a69a39ea2a6f50756d03859ff521"
FILES = {
    "tokenizer.json": "a86f883318afa11c8c10466f1bf4efaeb6ded28a52cbe57217a8fa0d0a2a87df",
    "onnx/model_quantized.onnx": "9d83d9d0ba179cab8b78b942dcc42756da7712b2bbe101a2a4c25fdfa7968e2f",
}
# Two wordings each, because a single one is noisy.
CONFLICT = ("The line and the record cannot both be right.", "The record shows that the line is wrong.")
GAP = ("The record is silent about part of the line.", "Some information is missing from the record.")
ENTAILMENT = 1


def cache_folder() -> Path:
    return Path(os.environ.get("PROOFLINE_CACHE") or Path.home() / ".cache" / "proofline") / REVISION[:12]


def fetch(name: str) -> Path:
    """Download once from a pinned revision and refuse anything whose hash differs."""
    target = cache_folder() / name
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(f".{os.getpid()}.partial")
        with urllib.request.urlopen(f"https://huggingface.co/{REPOSITORY}/resolve/{REVISION}/{name}", timeout=60) as reply, partial.open("wb") as out:
            shutil.copyfileobj(reply, out)
        partial.replace(target)
    if hashlib.sha256(target.read_bytes()).hexdigest() != FILES[name]:
        raise RuntimeError(f"{target} does not match its pinned checksum. Delete it and try again.")
    return target


class ConflictReader:
    name = f"{REPOSITORY}@{REVISION[:7]}"

    @cached_property
    def _loaded(self) -> tuple[Any, Any]:
        import onnxruntime
        from tokenizers import Tokenizer
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 4
        tokenizer = Tokenizer.from_file(str(fetch("tokenizer.json"))).compile()
        return tokenizer, onnxruntime.InferenceSession(str(fetch("onnx/model_quantized.onnx")), options, providers=["CPUExecutionProvider"])

    def entails(self, text: str, statement: str) -> float:
        import numpy as np
        tokenizer, session = self._loaded
        encoded = tokenizer.encode((text, statement))
        logits = session.run(None, {"input_ids": np.array([encoded.ids], np.int64), "attention_mask": np.array([encoded.attention_mask], np.int64)})[0][0]
        exponent = np.exp(logits - logits.max())
        return float(exponent[ENTAILMENT] / exponent.sum())

    def __call__(self, explanation: str) -> bool:
        plain = re.sub(r"\bdocuments?\b", "record", explanation)
        plain = plain.replace("The claim states", "The line says").replace("the claim", "the line").replace("The claim", "The line")
        return sum(self.entails(plain, s) for s in CONFLICT) > sum(self.entails(plain, s) for s in GAP)


def load() -> ConflictReader | None:
    """Loaded before the first case, so a missing package or a failed download shows at the start and holds for the whole run."""
    reader = ConflictReader()
    try:
        reader("The record says nothing about this.")
    except Exception as problem:  # onnxruntime and tokenizers raise their own types
        print(f"The conflict model did not load: {type(problem).__name__}: {problem}", file=sys.stderr)
        return None
    return reader


if __name__ == "__main__":
    print(json.dumps({name: str(fetch(name)) for name in FILES}, indent=1))
