import hashlib
import json
import logging
import os
import sqlite3
import threading
import time
from typing import Any, Dict, Optional

import yaml
import requests
from services.usage import post as measured_post
from dotenv import load_dotenv
from huggingface_hub import InferenceClient

load_dotenv()

logger = logging.getLogger("ContentPilot.LLMClient")
DB_PATH = "memory/state.sqlite"
_REQUEST_LOCK = threading.Lock()


class LLMClient:
    """Groq or Hugging Face-backed chat LLM client with JSON parsing, cache, and retries."""

    def __init__(self, role: str, config: Optional[Dict[str, Any]] = None):
        self.role = role
        self.config = config or self._load_config()
        settings = self.config.get("settings", {})
        if role == "business":
            self.api_key = os.environ.get("HF_LLM_KEY_1", "").strip()
            self.model = settings.get("business_llm_model", "Qwen/Qwen3-32B")
            self.provider = settings.get("business_llm_provider", "groq")
        elif role == "creative":
            self.api_key = os.environ.get("HF_LLM_KEY_2", "").strip()
            self.model = settings.get("creative_llm_model", "Qwen/Qwen3-14B")
            self.provider = settings.get("creative_llm_provider", "featherless-ai")
        else:
            raise ValueError(f"Unknown LLM role: {role}")

        self.direct_groq = bool(os.getenv("GROQ_API_KEY", "").strip())
        if self.direct_groq:
            self.api_key = os.environ["GROQ_API_KEY"].strip()
            self.provider = "groq-direct"
            default = "openai/gpt-oss-120b" if role == "business" else "openai/gpt-oss-20b"
            self.model = settings.get(f"groq_{role}_model", default)
        self.timeout = settings.get("hf_llm_timeout_sec", 60)
        self.delay_sec = settings.get("hf_llm_delay_sec", 1.0)
        self.use_cache = settings.get("use_cache", True)

    def generate_json(
        self,
        *,
        agent_name: str,
        system_prompt: str,
        user_prompt: str,
        max_retries: int = 3,
    ) -> Dict[str, Any]:
        text = self.generate_text(
            agent_name=agent_name,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_retries=max_retries,
        )
        try:
            return self._parse_json(text)
        except Exception as exc:
            logger.warning(f"{agent_name} returned malformed JSON, requesting correction once: {exc}")
            corrective_prompt = (
                f"{user_prompt}\n\nPrevious response was not valid JSON. "
                "Return only corrected strict JSON with no markdown fences."
            )
            text = self.generate_text(
                agent_name=f"{agent_name}:json_correction",
                system_prompt=system_prompt,
                user_prompt=corrective_prompt,
                max_retries=1,
            )
            return self._parse_json(text)

    def generate_text(
        self,
        *,
        agent_name: str,
        system_prompt: str,
        user_prompt: str,
        max_retries: int = 3,
    ) -> str:
        if not self.api_key:
            env_name = "HF_LLM_KEY_1" if self.role == "business" else "HF_LLM_KEY_2"
            raise ValueError(f"{env_name} is not set.")

        cache_key = self._cache_key(agent_name, system_prompt, user_prompt)
        if self.use_cache:
            cached = self._get_cached(cache_key)
            if cached:
                logger.info(f"{agent_name}: LLM cache hit ({self.role}).")
                return cached

        retry_delay = 1.0
        last_error = None
        for attempt in range(max_retries):
            try:
                if self.delay_sec > 0:
                    time.sleep(self.delay_sec)
                with _REQUEST_LOCK:
                    logger.info(
                        f"{agent_name}: LLM call via {self.provider}/{self.model} "
                        f"[{attempt + 1}/{max_retries}]"
                    )
                    if self.direct_groq:
                        content = self._groq(system_prompt, user_prompt, attempt > 0)
                    else:
                        client_kwargs = {
                            "api_key": self.api_key,
                            "timeout": self.timeout,
                        }
                        if self.provider and self.provider.strip().lower() != "none":
                            client_kwargs["provider"] = self.provider
                        client = InferenceClient(**client_kwargs)
                        from services.usage import measured
                        response = measured("Hugging Face text",client.chat_completion,retry=attempt>0,
                            messages=[
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": user_prompt},
                            ],
                            model=self.model,
                            max_tokens=1800,
                            temperature=0.4,
                        )
                        content = response.choices[0].message.content.strip()
                if not content:
                    raise ValueError("Empty model response")
                if self.use_cache:
                    self._save_cached(cache_key, content)
                return content
            except Exception as exc:
                if isinstance(exc, PermissionError):
                    raise
                last_error = exc
                err = str(exc).lower()
                if "model not supported by provider" in err or "bad request" in err:
                    break
                if attempt + 1 >= max_retries:
                    break
                retry_delay = max(retry_delay, getattr(exc, "delay", 0))
                logger.warning(f"{agent_name}: LLM call failed: {exc}. Retrying in {retry_delay:.1f}s")
                time.sleep(retry_delay)
                retry_delay *= 2.0
        raise RuntimeError(f"{agent_name}: LLM call failed after retries: {last_error}")

    def _groq(self, system_prompt, user_prompt, retry=False):
        try:
            response = measured_post(
                "Groq text", "https://api.groq.com/openai/v1/chat/completions", retry=retry,
                headers={"Authorization": "Bearer " + self.api_key},
                json={"model": self.model,
                      "messages": [{"role": "system", "content": system_prompt},
                                   {"role": "user", "content": user_prompt}],
                      "response_format": {"type": "json_object"},
                      "reasoning_effort": "low", "temperature": 0.4,
                      "max_completion_tokens": 4096},
                timeout=self.timeout, allow_redirects=False)
        except requests.RequestException:
            raise RuntimeError("Groq network error") from None
        code = response.status_code
        if code == 429:
            error = RuntimeError("Groq rate limit (429)")
            error.delay = min(65, int(float(response.headers.get("retry-after", "30"))) + 1)
            raise error
        if code in (401, 403):
            raise PermissionError(f"Groq authentication failed ({code})")
        if code != 200:
            raise RuntimeError(f"Groq HTTP {code}")
        return response.json()["choices"][0]["message"]["content"].strip()

    def _cache_key(self, agent_name: str, system_prompt: str, user_prompt: str) -> str:
        raw = f"{self.role}|{self.provider}|{self.model}|{agent_name}|{system_prompt}|{user_prompt}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    @staticmethod
    def _parse_json(text: str) -> Dict[str, Any]:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            if cleaned.lower().startswith("json"):
                cleaned = cleaned[4:].strip()
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
            
        result = json.loads(cleaned)
        if not isinstance(result, dict):
            raise ValueError("Expected a JSON object")
        return result

    @staticmethod
    def _load_config() -> Dict[str, Any]:
        try:
            with open("config/config.yaml", "r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        except Exception:
            return {}

    @staticmethod
    def _init_cache() -> None:
        os.makedirs("memory", exist_ok=True)
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS llm_cache (
                cache_key TEXT PRIMARY KEY,
                response_text TEXT
            )
            """
        )
        conn.commit()
        conn.close()

    def _get_cached(self, key: str) -> Optional[str]:
        self._init_cache()
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT response_text FROM llm_cache WHERE cache_key = ?", (key,))
        row = cur.fetchone()
        conn.close()
        return row[0] if row else None

    def _save_cached(self, key: str, value: str) -> None:
        self._init_cache()
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute(
            "INSERT OR REPLACE INTO llm_cache (cache_key, response_text) VALUES (?, ?)",
            (key, value),
        )
        conn.commit()
        conn.close()
