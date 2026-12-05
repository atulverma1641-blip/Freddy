"""Persistent local and serverless-safe configuration storage for Freddy."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
IS_SERVERLESS = bool(os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME"))
CONFIG_FILE = Path("/tmp/freddy_config.json") if IS_SERVERLESS else BASE_DIR / "freddy_config.json"
ENV_FILE = BASE_DIR / ".env"

DEFAULT_CONFIG: dict[str, Any] = {
    "provider": "gemini",
    "gemini_api_key": "",
    "model": "gemini-3.8-flash",
    "ollama_url": "http://127.0.0.1:11434",
    "ollama_model": "llama3.2",
    "wake_word": "hey freddy",
    "wake_word_enabled": True,
    "tts_rate": 1.05,
    "tts_pitch": 1.0,
    "tts_voice": "",
    "execute_commands": True,
}


def load_config() -> dict[str, Any]:
    """Load configuration from environment variables and freddy_config.json."""
    if ENV_FILE.exists():
        load_dotenv(ENV_FILE, override=False)
    config = dict(DEFAULT_CONFIG)

    if CONFIG_FILE.exists():
        try:
            saved = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                config.update({k: v for k, v in saved.items() if k in DEFAULT_CONFIG})
        except (OSError, json.JSONDecodeError):
            pass

    env_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not config["gemini_api_key"] and env_key:
        config["gemini_api_key"] = env_key

    env_model = os.getenv("GEMINI_MODEL", "").strip()
    if env_model:
        config["model"] = env_model

    return config


def save_config(updates: dict[str, Any]) -> dict[str, Any]:
    """Persist configuration updates safely (uses /tmp on read-only serverless filesystems)."""
    current = load_config()
    for key, value in updates.items():
        if key not in DEFAULT_CONFIG:
            continue
        if key == "gemini_api_key" and isinstance(value, str):
            cleaned = value.strip().strip('"').strip("'")
            if cleaned.upper().startswith("GEMINI_API_KEY="):
                cleaned = cleaned.split("=", 1)[1].strip().strip('"').strip("'")
            current[key] = cleaned
        else:
            current[key] = value

    try:
        CONFIG_FILE.write_text(json.dumps(current, indent=2), encoding="utf-8")
    except OSError:
        # Fallback to /tmp if project directory is read-only
        Path("/tmp/freddy_config.json").write_text(json.dumps(current, indent=2), encoding="utf-8")

    # Mirror GEMINI_API_KEY in .env only when running locally with a writable workspace
    api_key = current.get("gemini_api_key", "")
    if not IS_SERVERLESS:
        try:
            ENV_FILE.write_text(f"GEMINI_API_KEY={api_key}\n", encoding="utf-8")
        except OSError:
            pass
    os.environ["GEMINI_API_KEY"] = api_key
    return current


def mask_api_key(key: str) -> str:
    """Return a masked preview of an API key for safe display in the UI."""
    cleaned = key.strip()
    if not cleaned:
        return ""
    if len(cleaned) <= 8:
        return "*" * len(cleaned)
    return f"{cleaned[:4]}{'*' * (len(cleaned) - 8)}{cleaned[-4:]}"
