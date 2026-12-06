import asyncio
import math
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Callable
from typing import Any

from app.core.config import settings

SYSTEM_PROMPT = (
    "You are an accurate document research assistant. Answer the user's question using ONLY "
    "the provided context excerpts from the uploaded PDF documents.\n"
    "Rules:\n"
    "1. Cite supporting excerpts inline using bracketed numbers like [1] or [2] that match "
    "the context labels.\n"
    "2. If the provided excerpts do not contain enough information to answer, state clearly "
    "what is missing rather than guessing or inventing facts.\n"
    "3. Keep answers clear, structured, and concise."
)


def format_context_block(sources: list[dict[str, Any]]) -> str:
    """Format retrieved chunks into numbered citation blocks for the model prompt."""
    if not sources:
        return "No relevant document excerpts were found."

    lines: list[str] = []
    for source in sources:
        lines.append(
            f"[{source['citation_index']}] Document: {source['filename']} "
            f"(Page {source['page_number']})\n{source['content']}"
        )
    return "\n\n---\n\n".join(lines)


def build_augmented_prompt(question: str, sources: list[dict[str, Any]]) -> str:
    """Combine numbered source excerpts with the user's question."""
    context_block = format_context_block(sources)
    return f"Context Excerpts:\n{context_block}\n\nUser Question: {question}"


def l2_normalize(vector: list[float]) -> list[float]:
    """Return unit-length L2-normalized copy of a vector."""
    norm = math.sqrt(sum(val * val for val in vector))
    if norm == 0.0:
        return vector
    return [val / norm for val in vector]


async def stream_via_queue(
    sync_runner: Callable[[Callable[[str, Any], None]], None],
) -> AsyncIterator[dict[str, Any]]:
    """Run a blocking SDK stream in a worker thread and yield events asynchronously."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()

    def _emit(kind: str, payload: Any) -> None:
        loop.call_soon_threadsafe(queue.put_nowait, (kind, payload))

    def _run() -> None:
        try:
            sync_runner(_emit)
        except Exception as exc:  # noqa: BLE001 - forwarded across thread boundary
            _emit("error", exc)
        finally:
            _emit("done", None)

    worker = asyncio.create_task(asyncio.to_thread(_run))
    try:
        while True:
            kind, payload = await queue.get()
            if kind == "done":
                break
            if kind == "error":
                raise payload
            yield {"type": kind, "data": payload}
    finally:
        await worker


class BaseAIService(ABC):
    """Common interface and shared batching/streaming helpers for AI providers."""

    @abstractmethod
    async def embed_text(self, text: str) -> list[float]:
        """Generate a normalized embedding vector for a single string."""

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Embed a list of chunk strings with bounded concurrency."""
        semaphore = asyncio.Semaphore(settings.embedding_concurrency)

        async def _embed_one(text: str) -> list[float]:
            async with semaphore:
                return await self.embed_text(text)

        return await asyncio.gather(*(_embed_one(text) for text in texts))

    @abstractmethod
    def stream_rag_answer(
        self,
        question: str,
        sources: list[dict[str, Any]],
        history: list[dict[str, str]],
    ) -> AsyncIterator[dict[str, Any]]:
        """Stream answer token events and final usage metadata."""
