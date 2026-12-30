from functools import cached_property
from typing import TYPE_CHECKING, Protocol

import numpy as np

if TYPE_CHECKING:
    from fastembed import TextEmbedding

DEFAULT_MODEL = "intfloat/multilingual-e5-small"


class Embedder(Protocol):
    def embed_passages(self, texts: list[str]) -> np.ndarray: ...

    def embed_query(self, text: str) -> np.ndarray: ...


class LocalEmbedder:
    def __init__(
        self, model_name: str = DEFAULT_MODEL, *, local_files_only: bool = True
    ) -> None:
        self.model_name = model_name
        self.local_files_only = local_files_only

    @cached_property
    def _model(self) -> "TextEmbedding":
        from fastembed import TextEmbedding
        from fastembed.common.model_description import ModelSource, PoolingType

        if self.model_name == DEFAULT_MODEL and not any(
            item["model"].lower() == DEFAULT_MODEL
            for item in TextEmbedding.list_supported_models()
        ):
            TextEmbedding.add_custom_model(
                model=DEFAULT_MODEL,
                sources=ModelSource(hf=DEFAULT_MODEL),
                model_file="onnx/model.onnx",
                dim=384,
                pooling=PoolingType.MEAN,
                normalization=True,
            )
        return TextEmbedding(
            model_name=self.model_name, local_files_only=self.local_files_only
        )

    def _embed(self, texts: list[str], prefix: str) -> np.ndarray:
        if "e5" in self.model_name.lower():
            texts = [prefix + text for text in texts]
        vectors = np.asarray(list(self._model.embed(texts)), dtype=np.float32)
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        if not np.isfinite(norms).all() or (norms == 0).any():
            raise ValueError("Model returned an invalid embedding")
        return vectors / norms

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, 0), dtype=np.float32)
        return self._embed(texts, "passage: ")

    def embed_query(self, text: str) -> np.ndarray:
        return self._embed([text], "query: ")[0]
