import json
import logging

import httpx

from services.ai_status import OLLAMA_URL, VISION_MODEL
from services.plan_validation import DrawingError
from prompts.drawings import QWEN_VISION_REQUEST

logger = logging.getLogger(__name__)

# CPU vision runners may send no bytes while encoding the images and prompt.
# Bound connection failures separately from the wait for generated tokens.
VISION_TIMEOUT = httpx.Timeout(60, connect=5, read=1200)
SUMMARY_TIMEOUT = httpx.Timeout(60, connect=5, read=120)


def chat(client: httpx.Client, model: str, messages: list, *, format: dict) -> str:
    vision = model == VISION_MODEL
    payload = {
        "model": model, "messages": messages, "format": format, "stream": True,
        "options": {"temperature": 0, "num_ctx": 8192 if vision else 4096,
                    "num_predict": 4096 if vision else 512},
    }
    direct_vision = vision and model.startswith("qwen3-vl:")
    endpoint = "chat"
    if direct_vision:
        # This Qwen Thinking runner can ignore think=False on /chat. Prefill
        # its answer boundary and keep the image and output schema attached.
        system, sheet = payload.pop("messages")
        def literal(text: str) -> str:
            return text.replace("<|", "< |").replace("[img-", "[img -")
        markers = "\n".join(f"[img-{i}]" for i in range(len(sheet["images"])))
        template = QWEN_VISION_REQUEST.replace("[img-0]", markers)
        payload.update(raw=True, images=sheet["images"], prompt=template.format(
            system=literal(system["content"]), sheet=literal(sheet["content"])) + "\n\n")
        endpoint = "generate"
    try:
        timeout = VISION_TIMEOUT if vision else SUMMARY_TIMEOUT
        with client.stream("POST", f"{OLLAMA_URL}/{endpoint}", json=payload, timeout=timeout) as response:
            response.raise_for_status()
            parts = []
            for line in response.iter_lines():
                if not line.strip():
                    continue
                event = json.loads(line)
                if not isinstance(event, dict) or "error" in event:
                    raise ValueError("invalid stream event or runner failure")
                message = event.get("message", {})
                if not isinstance(message, dict):
                    raise ValueError("invalid stream message")
                content = event.get("response", "") if direct_vision else message.get("content", "")
                if not isinstance(content, str):
                    raise ValueError("invalid message content")
                if content:
                    parts.append(content)
                if event.get("done") is True:
                    if event.get("done_reason") == "length":
                        logger.warning("BOM response reached its output limit (%s)", model)
                        raise DrawingError("The drawing contains more detail than could fit in one result. Try a drawing with fewer items per sheet.", 503)
                    answer = "".join(parts).strip()
                    if answer:
                        return answer
                    break
            raise ValueError("missing complete response")
    except DrawingError:
        raise
    except httpx.TimeoutException as exc:
        logger.warning("BOM inference stopped responding (%s, %s)", model, type(exc).__name__)
        raise DrawingError("Generation stopped responding. Your drawing is saved. Please try again.", 503) from exc
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        logger.warning("BOM inference interrupted (%s, %s)", model, type(exc).__name__)
        raise DrawingError("Generation was interrupted. Your drawing is saved. Please try again.", 503) from exc
