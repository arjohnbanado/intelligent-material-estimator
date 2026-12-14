from typing import Literal

import httpx


OLLAMA_URL = "http://localhost:11434/api"
VISION_MODEL = "qwen2.5vl:3b"
SUMMARY_MODEL = "qwen2.5:3b"
AIStatus = Literal["ready", "busy", "offline", "slow", "unavailable", "vision_missing", "summary_missing"]


def local_ai_status(busy: bool) -> AIStatus:
    if busy:
        return "busy"
    try:
        response = httpx.get(f"{OLLAMA_URL}/tags", timeout=3, trust_env=False)
        if response.status_code in (429, 503):
            return "busy" if response.status_code == 429 else "unavailable"
        response.raise_for_status()
        models = response.json()["models"]
        if not isinstance(models, list):
            return "unavailable"
        names = {model["name"] for model in models}
    except httpx.TimeoutException:
        return "slow"
    except httpx.ConnectError:
        return "offline"
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return "unavailable"
    if VISION_MODEL not in names:
        return "vision_missing"
    return "ready" if SUMMARY_MODEL in names else "summary_missing"
