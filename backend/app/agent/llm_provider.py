import json
import logging
import random
import re
import threading
import time
from typing import Any
import requests
from app.config import get_settings

logger = logging.getLogger(__name__)

GROQ_CHAT_COMPLETIONS_URL = "https://api.groq.com/openai/v1/chat/completions"
MAX_RETRY_WAIT_SECONDS = 10.0

_groq_cooldown_lock = threading.Lock()
_groq_cooldown_until: float = 0.0


def clear_groq_cooldown() -> None:
    global _groq_cooldown_until
    with _groq_cooldown_lock:
        _groq_cooldown_until = 0.0


def _set_groq_cooldown(seconds: float) -> None:
    global _groq_cooldown_until
    with _groq_cooldown_lock:
        _groq_cooldown_until = max(_groq_cooldown_until, time.monotonic() + max(0.0, seconds))


def _groq_cooldown_remaining() -> float:
    with _groq_cooldown_lock:
        return max(0.0, _groq_cooldown_until - time.monotonic())


class LLMProviderError(Exception):
    pass


def _sanitize_error_body(raw_body: str, secrets_to_redact: list[str] | None = None) -> str:
    text = (raw_body or "").strip()
    for secret in secrets_to_redact or []:
        if secret:
            text = text.replace(secret, "[REDACTED]")
    text = re.sub(r"Bearer\s+[A-Za-z0-9._\-]+", "Bearer [REDACTED]", text, flags=re.IGNORECASE)
    if len(text) > 500:
        text = text[:500] + "...(truncated)"
    return text


def _classify_groq_http_error(status_code: int | None, body_text: str) -> str:
    lower = (body_text or "").lower()
    if status_code == 401:
        return "authentication_error"
    if status_code == 403:
        return "permission_error"
    if status_code == 404 or (
        status_code == 400
        and any(tok in lower for tok in ("model_not_found", "does not exist", "decommissioned", "model_decommissioned"))
    ):
        return "invalid_model"
    if status_code == 429:
        # Prioritize TPM/RPM rate limits before quota/billing checks
        if any(
            tok in lower
            for tok in (
                "rate_limit_exceeded",
                "rate limit",
                "tokens per minute",
                "(tpm)",
                "requests per minute",
                "(rpm)",
                "try again in",
            )
        ):
            return "rate_limit"
        if any(tok in lower for tok in ("insufficient_quota", "quota", "billing", "exceeded your current quota")):
            return "quota_exceeded"
        return "rate_limit"
    if status_code in (400, 422):
        return "malformed_request"
    if status_code is not None and status_code >= 500:
        return "server_error"
    return "http_error"


def _parse_groq_retry_after(resp: requests.Response | None, body_text: str) -> float | None:
    if resp is not None and hasattr(resp, "headers") and resp.headers:
        ra = resp.headers.get("Retry-After") or resp.headers.get("retry-after")
        if ra is not None:
            try:
                return max(0.0, float(ra))
            except (TypeError, ValueError):
                pass
    m = re.search(r"try again in\s+(\d+(?:\.\d+)?)\s*(ms|s)\b", body_text or "", flags=re.IGNORECASE)
    if m:
        val = float(m.group(1))
        unit = m.group(2).lower()
        return val / 1000.0 if unit == "ms" else val
    return None


def _request_exceeds_tpm_limit(body_text: str) -> bool:
    m = re.search(
        r"Limit\s+(\d+)\s*,\s*Used\s+(\d+)\s*,\s*Requested\s+(\d+)",
        body_text or "",
        flags=re.IGNORECASE,
    )
    if not m:
        return False
    limit = int(m.group(1))
    requested = int(m.group(3))
    return requested > limit


def _select_provider() -> tuple[str, str | None]:
    settings = get_settings()
    pref = (settings.LLM_PROVIDER or "auto").lower()
    if pref == "fallback":
        return "fallback", "LLM_PROVIDER=fallback"
    if pref == "gemini":
        if settings.GEMINI_API_KEY:
            return "gemini", None
        return "fallback", "GEMINI_API_KEY not configured"
    if pref == "groq":
        if settings.GROQ_API_KEY:
            return "groq", None
        return "fallback", "GROQ_API_KEY not configured"
    if pref == "auto":
        if settings.GEMINI_API_KEY:
            return "gemini", None
        if settings.GROQ_API_KEY:
            return "groq", None
        return "fallback", "No GEMINI_API_KEY or GROQ_API_KEY configured"
    return "fallback", f"Unsupported LLM_PROVIDER={pref}"


def call_llm_with_tools(
    messages: list[dict[str, Any]],
    tools_openai_schema: list[dict[str, Any]],
    system_prompt: str,
) -> dict[str, Any]:
    """
    Call configured LLM provider (Gemini or Groq) with native tool-calling.
    Returns:
      {
        "provider": "gemini" | "groq" | "fallback",
        "content": str,
        "tool_calls": [{"id": str, "name": str, "arguments": dict}],
        "estimated_cost_usd": float,
      }
    """
    provider, fallback_reason = _select_provider()
    settings = get_settings()

    if provider == "groq":
        cooldown_rem = _groq_cooldown_remaining()
        if cooldown_rem > 0:
            fallback_reason = "groq_http_error:rate_limit_cooldown:429"
            logger.warning(
                "Groq cooldown active (%.2fs remaining) endpoint=%s model=%s; falling back immediately.",
                cooldown_rem,
                GROQ_CHAT_COMPLETIONS_URL,
                settings.GROQ_MODEL,
            )
            return {
                "provider": "fallback",
                "fallback_reason": fallback_reason,
                "content": "",
                "tool_calls": [],
                "estimated_cost_usd": 0.0,
            }

        max_wait = max(0.0, float(settings.GROQ_MAX_RETRY_WAIT_SECONDS))
        payload: dict[str, Any] = {
            "model": settings.GROQ_MODEL,
            "messages": [{"role": "system", "content": system_prompt}, *messages],
            "max_completion_tokens": settings.GROQ_MAX_COMPLETION_TOKENS,
            "temperature": 0.2,
        }
        if tools_openai_schema:
            payload["tools"] = tools_openai_schema
            payload["tool_choice"] = "auto"

        max_retries = max(0, int(settings.GROQ_MAX_RETRIES))
        for attempt in range(max_retries + 1):
            try:
                resp = requests.post(
                    GROQ_CHAT_COMPLETIONS_URL,
                    headers={
                        "Authorization": f"Bearer {settings.GROQ_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                    timeout=25,
                )
                resp.raise_for_status()
                data = resp.json()
                choice = data["choices"][0]["message"]
                raw_calls = choice.get("tool_calls") or []
                parsed_calls = []
                for tc in raw_calls:
                    fn = tc.get("function") or {}
                    args = fn.get("arguments") or "{}"
                    if isinstance(args, str):
                        args = json.loads(args)
                    parsed_calls.append(
                        {
                            "id": tc.get("id") or fn.get("name"),
                            "name": fn.get("name"),
                            "arguments": args,
                        }
                    )
                usage = data.get("usage") or {}
                total_tokens = int(usage.get("total_tokens", 0))
                cost = round(total_tokens * 0.0000007, 6)
                return {
                    "provider": "groq",
                    "content": choice.get("content") or "",
                    "tool_calls": parsed_calls,
                    "estimated_cost_usd": cost,
                }
            except requests.HTTPError as exc:
                status_code = exc.response.status_code if exc.response is not None else None
                raw_body = exc.response.text if exc.response is not None else ""
                safe_body = _sanitize_error_body(raw_body, [settings.GROQ_API_KEY])
                category = _classify_groq_http_error(status_code, safe_body)
                fallback_reason = f"groq_http_error:{category}:{status_code}"

                if category == "rate_limit":
                    retry_after = _parse_groq_retry_after(exc.response, safe_body)
                    if _request_exceeds_tpm_limit(safe_body):
                        _set_groq_cooldown(min(max_wait, retry_after or 5.0))
                        logger.warning(
                            "Groq request exceeds account TPM limit [%s] status=%s endpoint=%s model=%s body=%s; skipping retries and falling back.",
                            category,
                            status_code,
                            GROQ_CHAT_COMPLETIONS_URL,
                            settings.GROQ_MODEL,
                            safe_body,
                        )
                        break
                    if attempt < max_retries:
                        if retry_after is not None and retry_after > max_wait:
                            _set_groq_cooldown(min(retry_after, 30.0))
                            logger.warning(
                                "Groq retry-after (%.2fs) exceeds max wait (%.2fs) [%s] status=%s endpoint=%s model=%s; falling back safely.",
                                retry_after,
                                max_wait,
                                category,
                                status_code,
                                GROQ_CHAT_COMPLETIONS_URL,
                                settings.GROQ_MODEL,
                            )
                            break
                        backoff = min(max_wait, 0.5 * (2 ** attempt))
                        wait_seconds = min(
                            max_wait,
                            max(retry_after or 0.0, backoff) + random.uniform(0.05, 0.2),
                        )
                        logger.warning(
                            "Groq rate limit hit (attempt %d/%d) status=%s endpoint=%s model=%s; retrying in %.2fs.",
                            attempt + 1,
                            max_retries + 1,
                            status_code,
                            GROQ_CHAT_COMPLETIONS_URL,
                            settings.GROQ_MODEL,
                            wait_seconds,
                        )
                        time.sleep(wait_seconds)
                        continue
                    _set_groq_cooldown(min(max_wait, retry_after or 3.0))

                logger.warning(
                    "Groq API error [%s] status=%s endpoint=%s model=%s body=%s; falling back safely.",
                    category,
                    status_code,
                    GROQ_CHAT_COMPLETIONS_URL,
                    settings.GROQ_MODEL,
                    safe_body,
                )
                break
            except Exception as exc:
                fallback_reason = f"groq_error:{type(exc).__name__}"
                logger.warning(
                    "Groq provider error (%s) endpoint=%s model=%s; falling back safely.",
                    type(exc).__name__,
                    GROQ_CHAT_COMPLETIONS_URL,
                    settings.GROQ_MODEL,
                )
                break

    elif provider == "gemini":
        try:
            gemini_decls = [
                {
                    "name": t["function"]["name"],
                    "description": t["function"]["description"],
                    "parameters": t["function"]["parameters"],
                }
                for t in tools_openai_schema
            ]
            contents = []
            for m in messages:
                role = "user" if m["role"] == "user" else "model"
                contents.append({"role": role, "parts": [{"text": str(m.get("content", ""))}]})

            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
            )
            resp = requests.post(
                url,
                json={
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": contents,
                    "tools": [{"functionDeclarations": gemini_decls}],
                },
                timeout=25,
            )
            resp.raise_for_status()
            data = resp.json()
            parts = data["candidates"][0]["content"]["parts"]
            text_parts = []
            parsed_calls = []
            for idx, part in enumerate(parts):
                if "text" in part:
                    text_parts.append(part["text"])
                if "functionCall" in part:
                    fc = part["functionCall"]
                    parsed_calls.append(
                        {
                            "id": f"gemini-call-{idx}",
                            "name": fc["name"],
                            "arguments": fc.get("args") or {},
                        }
                    )
            usage = data.get("usageMetadata") or {}
            total_tokens = int(usage.get("totalTokenCount", 0))
            cost = round(total_tokens * 0.00000035, 6)
            return {
                "provider": "gemini",
                "content": "\n".join(text_parts).strip(),
                "tool_calls": parsed_calls,
                "estimated_cost_usd": cost,
            }
        except Exception as exc:
            fallback_reason = f"gemini_error:{type(exc).__name__}"
            logger.warning("Gemini provider error (%s), falling back safely.", type(exc).__name__)
    else:
        logger.debug("Using deterministic fallback engine (%s).", fallback_reason)

    return {
        "provider": "fallback",
        "fallback_reason": fallback_reason,
        "content": "",
        "tool_calls": [],
        "estimated_cost_usd": 0.0,
    }
