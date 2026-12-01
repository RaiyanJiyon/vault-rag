import json
import logging
from collections.abc import AsyncIterator

import httpx

from app.core.config import settings
from app.services.rag.prompt import SYSTEM_PROMPT

logger = logging.getLogger(__name__)


class OllamaService:
    """Communicates with the self-hosted Ollama runtime using role-separated /api/chat."""

    def __init__(
        self,
        base_url: str = settings.ollama_host,
        model: str = settings.ollama_model,
        timeout: float = settings.ollama_timeout_seconds,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client

    async def close(self) -> None:
        """Close the underlying pooled HTTP client."""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    @staticmethod
    def _build_messages(prompt: str) -> list[dict[str, str]]:
        """Separate system instructions from untrusted user/context payload for Ollama /api/chat."""
        if prompt.startswith(SYSTEM_PROMPT):
            user_content = prompt[len(SYSTEM_PROMPT) :].strip()
            return [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ]
        return [{"role": "user", "content": prompt}]

    def _build_payload(self, prompt: str, stream: bool) -> dict[str, object]:
        return {
            "model": self.model,
            "messages": self._build_messages(prompt),
            "stream": stream,
            "options": {
                "temperature": 0.1,
                "num_predict": 1024,
            },
        }

    async def generate(self, prompt: str) -> str:
        """Call Ollama /api/chat for a non-streaming grounded response."""
        url = f"{self.base_url}/api/chat"
        payload = self._build_payload(prompt, stream=False)
        client = self._get_client()

        response = await client.post(url, json=payload)
        response.raise_for_status()
        data = response.json()

        if err := data.get("error"):
            raise RuntimeError(f"Ollama returned error: {err}")

        message = data.get("message")
        if isinstance(message, dict) and "content" in message:
            return str(message["content"]).strip()
        return str(data.get("response", "")).strip()

    async def generate_stream(self, prompt: str) -> AsyncIterator[str]:
        """Stream generated tokens from Ollama /api/chat."""
        url = f"{self.base_url}/api/chat"
        payload = self._build_payload(prompt, stream=True)
        client = self._get_client()

        async with client.stream("POST", url, json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line:
                    continue
                try:
                    chunk = json.loads(line)
                except json.JSONDecodeError:
                    logger.warning("Skipping malformed JSON line from Ollama stream")
                    continue

                if err := chunk.get("error"):
                    raise RuntimeError(f"Ollama stream error: {err}")

                message = chunk.get("message")
                token = message.get("content", "") if isinstance(message, dict) else chunk.get("response", "")
                if token:
                    yield str(token)
                if chunk.get("done", False):
                    break


ollama_service = OllamaService()
