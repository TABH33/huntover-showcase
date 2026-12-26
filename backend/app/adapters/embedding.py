from typing import Protocol

import httpx

from app.core.errors import AiUnavailableError

REQUEST_TIMEOUT_SECONDS = 20


class TextEmbedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]:
        """One vector per text, in the same order."""
        ...


class OllamaEmbedder:
    def __init__(self, client: httpx.Client, model: str) -> None:
        self._client = client
        self._model = model

    def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            response = self._client.post("/api/embed", json={"model": self._model, "input": texts})
            response.raise_for_status()
            vectors = response.json()["embeddings"]
        except (httpx.HTTPError, KeyError, ValueError) as error:
            raise AiUnavailableError(
                f"the embedding model {self._model} is not available. "
                f"Run: ollama pull {self._model}"
            ) from error
        if len(vectors) != len(texts):
            raise AiUnavailableError("the embedding model returned the wrong number of vectors")
        return vectors


def build_ollama_embedder(base_url: str, model: str) -> OllamaEmbedder:
    return OllamaEmbedder(httpx.Client(base_url=base_url, timeout=REQUEST_TIMEOUT_SECONDS), model)
