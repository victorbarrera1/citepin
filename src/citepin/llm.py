"""A tiny client for any OpenAI-compatible chat endpoint: Ollama, LM Studio, llama.cpp, vLLM or a hosted API.

Nothing is sent anywhere unless you run ``citepin ask``. The default endpoint is a
local Ollama server, so no API key or paid service is needed.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable

DEFAULT_BASE_URL = "http://localhost:11434/v1"
DEFAULT_MODEL = "llama3.1:8b"

Complete = Callable[[list[dict]], str]


class LLMError(RuntimeError):
    pass


def settings(model: str | None = None, base_url: str | None = None) -> tuple[str, str, str | None]:
    """Model, base URL and API key from arguments, then environment, then defaults."""
    return (
        model or os.environ.get("CITEPIN_MODEL") or DEFAULT_MODEL,
        (base_url or os.environ.get("CITEPIN_BASE_URL") or DEFAULT_BASE_URL).rstrip("/"),
        os.environ.get("CITEPIN_API_KEY") or os.environ.get("OPENAI_API_KEY"),
    )


def client(model: str | None = None, base_url: str | None = None, timeout: float = 300) -> Complete:
    """Return a function that sends chat messages and returns the reply text."""
    name, url, key = settings(model, base_url)

    def complete(messages: list[dict]) -> str:
        body = json.dumps({"model": name, "messages": messages, "temperature": 0}).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        request = urllib.request.Request(f"{url}/chat/completions", data=body, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            raise LLMError(f"{url} answered {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise LLMError(
                f"could not reach {url} ({exc}). Start Ollama (ollama serve) or set "
                "CITEPIN_BASE_URL to another OpenAI-compatible endpoint."
            ) from exc
        try:
            return data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"unexpected reply from {url}: {str(data)[:300]}") from exc

    return complete
