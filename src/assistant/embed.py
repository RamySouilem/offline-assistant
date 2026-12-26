"""Turn text into vectors, so that texts with a similar meaning end up close together."""

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import onnxruntime
from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer

# multilingual-e5-small, 8-bit. In a small test on real iFixit pages it found the
# right page for French and Arabic questions as often as for English ones, and it
# was the fastest of five candidates on two CPU cores.
REPO = "Xenova/multilingual-e5-small"
REVISION = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"  # pinned: vectors must stay comparable
DIMENSIONS = 384
MAX_TOKENS = 512
BATCH = 16


class Embedder:
    """Downloads the model (135 MB) on first use, then works offline."""

    def __init__(self, model_dir: Path, threads: int = 2):
        model = _fetch("onnx/model_quantized.onnx", model_dir)
        self._tokenizer = Tokenizer.from_file(_fetch("tokenizer.json", model_dir))
        self._tokenizer.enable_truncation(MAX_TOKENS)
        self._tokenizer.enable_padding(
            pad_id=self._tokenizer.token_to_id("<pad>"), pad_token="<pad>"
        )
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = threads
        # Otherwise it keeps the memory of the largest batch it has seen.
        options.enable_cpu_mem_arena = False
        self._session = onnxruntime.InferenceSession(
            model, options, providers=["CPUExecutionProvider"]
        )
        self._inputs = {node.name for node in self._session.get_inputs()}

    def passages(self, texts: Sequence[str], batch: int = BATCH) -> np.ndarray:
        # The model was trained with these prefixes and is worse without them.
        return self._embed([f"passage: {text}" for text in texts], batch)

    def query(self, text: str) -> np.ndarray:
        return self._embed([f"query: {text}"])[0]

    def _embed(self, texts: list[str], batch_size: int = BATCH) -> np.ndarray:
        vectors = np.empty((len(texts), DIMENSIONS), np.float32)
        # Similar lengths together: every text is padded to the longest in its batch.
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        for start in range(0, len(order), batch_size):
            batch = order[start : start + batch_size]
            encoded = self._tokenizer.encode_batch([texts[i] for i in batch])
            mask = np.array([e.attention_mask for e in encoded], np.int64)
            inputs = {
                "input_ids": np.array([e.ids for e in encoded], np.int64),
                "attention_mask": mask,
                "token_type_ids": np.zeros_like(mask),
            }
            inputs = {name: value for name, value in inputs.items() if name in self._inputs}
            tokens = self._session.run(None, inputs)[0]
            means = (tokens * mask[..., None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
            vectors[batch] = means / np.linalg.norm(means, axis=1, keepdims=True)
        return vectors


def _fetch(filename: str, model_dir: Path) -> str:
    where = {"repo_id": REPO, "filename": filename, "revision": REVISION, "cache_dir": model_dir}
    try:
        return hf_hub_download(**where, local_files_only=True)
    except FileNotFoundError:
        return hf_hub_download(**where)
