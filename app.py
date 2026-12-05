"""FastAPI backend for Freddy — Futuristic AI Voice Assistant (Ollama + Gemini)."""

from __future__ import annotations

import asyncio
import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from config_store import load_config, mask_api_key, save_config
from system_tools import (
    control_volume,
    get_system_info,
    open_application,
    open_url,
    play_youtube_song,
    search_web,
)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

SYSTEM_PROMPT = """You are Freddy, an advanced, friendly, and accurate AI voice assistant running on the user's PC.
The user is your Boss, whose name is Atul.
Be strictly factual and accurate. Never invent, guess, or fabricate definitions, acronyms, or facts — if you are unsure or a word has no official acronym, say so clearly (and mention widely used educational backronyms only if accurate).
Keep responses concise, natural, and conversational — suitable for being spoken aloud via Text-to-Speech.
Avoid markdown formatting like bullet lists, asterisks, or code blocks unless the user explicitly asks for code or a detailed breakdown.
When the user asks to open an app, search the web, open a website, play a song on YouTube, control volume, or check system time/status, use the provided tools and then confirm the result naturally in one or two short sentences."""

TOOL_FUNCTIONS = {
    "open_application": open_application,
    "search_web": search_web,
    "open_url": open_url,
    "play_youtube_song": play_youtube_song,
    "control_volume": control_volume,
    "get_system_info": get_system_info,
}

app = FastAPI(title="Freddy AI Voice Assistant", version="1.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class ChatMessage(BaseModel):
    role: str = Field(..., pattern="^(user|assistant|model)$")
    text: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    history: list[ChatMessage] = Field(default_factory=list)
    execute_commands: bool | None = None


class SettingsUpdate(BaseModel):
    provider: str | None = Field(default=None, pattern="^(ollama|gemini)$")
    gemini_api_key: str | None = None
    model: str | None = None
    ollama_url: str | None = None
    ollama_model: str | None = None
    wake_word: str | None = None
    wake_word_enabled: bool | None = None
    tts_rate: float | None = Field(default=None, ge=0.5, le=2.0)
    tts_pitch: float | None = Field(default=None, ge=0.5, le=2.0)
    tts_voice: str | None = None
    execute_commands: bool | None = None


def _ollama_tools_schema() -> list[dict[str, Any]]:
    """OpenAI/Ollama-compatible tool declarations for PC system commands."""
    return [
        {
            "type": "function",
            "function": {
                "name": "open_application",
                "description": "Open a desktop application on the user's PC (notepad, calculator, chrome, edge, vscode, spotify, explorer, terminal, settings, paint).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "app_name": {"type": "string", "description": "Common name of the application."},
                    },
                    "required": ["app_name"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "search_web",
                "description": "Search the web in the user's default browser.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Search query."},
                        "engine": {
                            "type": "string",
                            "description": "Search engine: google, youtube, github, wikipedia, or bing.",
                        },
                    },
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "open_url",
                "description": "Open a specific website URL in the default browser.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "url": {"type": "string", "description": "The URL to open."},
                    },
                    "required": ["url"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "control_volume",
                "description": "Control the PC master audio volume.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "description": "Action: up, down, mute, unmute, or set.",
                        },
                        "level": {
                            "type": "integer",
                            "description": "Target volume 0-100 when action is set.",
                        },
                    },
                    "required": ["action"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_system_info",
                "description": "Get current local time, date, OS, CPU usage, memory usage, and battery percentage.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
    ]


def _build_gemini_tools():
    """Build Gemini function declarations for PC system commands."""
    from google.genai import types

    return [
        types.Tool(
            function_declarations=[
                types.FunctionDeclaration(
                    name="open_application",
                    description="Open a desktop application on the user's PC (e.g., notepad, calculator, chrome, edge, vscode, spotify, explorer, terminal, settings, paint).",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "app_name": types.Schema(
                                type=types.Type.STRING,
                                description="The common name of the application to launch.",
                            ),
                        },
                        required=["app_name"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="search_web",
                    description="Search the web in the user's default browser.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "query": types.Schema(
                                type=types.Type.STRING,
                                description="The search query.",
                            ),
                            "engine": types.Schema(
                                type=types.Type.STRING,
                                description="Search engine: google, youtube, github, wikipedia, or bing.",
                            ),
                        },
                        required=["query"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="open_url",
                    description="Open a specific website URL in the default browser.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "url": types.Schema(
                                type=types.Type.STRING,
                                description="The URL to open, e.g., https://example.com.",
                            ),
                        },
                        required=["url"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="play_youtube_song",
                    description="Search for and play a song or video on YouTube in the default browser.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "song_name": types.Schema(
                                type=types.Type.STRING,
                                description="Song title and artist to play on YouTube.",
                            ),
                        },
                        required=["song_name"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="control_volume",
                    description="Control the PC master audio volume.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "action": types.Schema(
                                type=types.Type.STRING,
                                description="Action to perform: 'up', 'down', 'mute', 'unmute', or 'set'.",
                            ),
                            "level": types.Schema(
                                type=types.Type.INTEGER,
                                description="Target volume percentage (0-100), required when action is 'set'.",
                            ),
                        },
                        required=["action"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="get_system_info",
                    description="Get current local time, date, OS, CPU usage, memory usage, and battery percentage.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={},
                    ),
                ),
            ]
        )
    ]


def _http_json(url: str, payload: dict[str, Any] | None = None, timeout: int = 90) -> dict[str, Any]:
    """Perform a synchronous JSON HTTP GET/POST request using stdlib."""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _try_custom_persona(message: str) -> tuple[str, list[dict[str, Any]]] | None:
    """Handle custom wake-word and user-recognition responses with exact phrasing."""
    normalized = re.sub(r"[^\w\s]", "", message.strip().lower())
    normalized = re.sub(r"\s+", " ", normalized).strip()

    if normalized in ("hey freddy", "hey fredy", "ok freddy", "ok fredy", "freddy"):
        return "Hii Boss!", []

    if normalized in (
        "do you know me",
        "who am i",
        "do you know who i am",
        "what is my name",
        "whats my name",
        "tell me my name",
    ):
        return "Yes Boss, I know you, your name is Atul.", []

    return None


def _try_direct_pc_command(message: str) -> tuple[str, list[dict[str, Any]]] | None:
    """Fast deterministic fallback for direct PC commands (works even if LLM lacks tool-calling)."""
    lower = message.strip().lower()
    normalized = re.sub(r"[^\w\s]", "", lower)
    normalized = re.sub(r"\s+", " ", normalized).strip()

    # Spotify playlist command
    if any(
        phrase in normalized
        for phrase in ("play my spotify playlist", "open my spotify playlist")
    ):
        playlist_url = "https://open.spotify.com/playlist/0X2tgBdRVgwK6KZarLGXSp?si=c22vQuIKT86vLww06GnmUA&utm_source=copy-link&pi=7be5-rcdSvqYZ"
        res = open_url(playlist_url)
        return (
            "Opening your Spotify playlist, Boss!",
            [{"tool": "open_url", "args": {"url": playlist_url}, "result": res}],
        )

    # Favorite song command
    if any(
        phrase in normalized
        for phrase in ("play my favorite song", "play my fav song", "play my favourite song")
    ):
        res = play_youtube_song("Skyfall by Adele")
        return (
            "Playing your favorite song, Skyfall by Adele, on YouTube.",
            [{"tool": "play_youtube_song", "args": {"song_name": "Skyfall by Adele"}, "result": res}],
        )

    # Play <song> on YouTube
    yt_match = re.match(r"^play\s+(.+?)\s+on\s+youtube$", normalized)
    if yt_match:
        song = yt_match.group(1).strip()
        res = play_youtube_song(song)
        return (
            res.get("message", f"Playing {song} on YouTube."),
            [{"tool": "play_youtube_song", "args": {"song_name": song}, "result": res}],
        )

    # Volume commands
    vol_set = re.search(r"\b(?:set\s+)?volume\s+(?:to\s+)?(\d{1,3})\s*%?", lower)
    if vol_set:
        lvl = int(vol_set.group(1))
        res = control_volume("set", lvl)
        return res.get("message", "Volume updated."), [{"tool": "control_volume", "args": {"action": "set", "level": lvl}, "result": res}]
    if any(p in lower for p in ("mute volume", "mute audio", "mute sound")) or lower == "mute":
        res = control_volume("mute")
        return res.get("message", "Muted."), [{"tool": "control_volume", "args": {"action": "mute"}, "result": res}]
    if any(p in lower for p in ("unmute", "unmute volume", "unmute audio")):
        res = control_volume("unmute")
        return res.get("message", "Unmuted."), [{"tool": "control_volume", "args": {"action": "unmute"}, "result": res}]
    if any(p in lower for p in ("volume up", "increase volume", "turn up volume", "louder")):
        res = control_volume("up")
        return res.get("message", "Volume increased."), [{"tool": "control_volume", "args": {"action": "up"}, "result": res}]
    if any(p in lower for p in ("volume down", "decrease volume", "turn down volume", "quieter")):
        res = control_volume("down")
        return res.get("message", "Volume decreased."), [{"tool": "control_volume", "args": {"action": "down"}, "result": res}]

    # Open application
    open_match = re.match(r"^(?:open|launch|start)\s+(.+)$", lower)
    if open_match:
        target = open_match.group(1).strip().rstrip(".")
        if target.startswith(("http://", "https://")) or "." in target and " " not in target:
            res = open_url(target)
            return res.get("message", f"Opened {target}."), [{"tool": "open_url", "args": {"url": target}, "result": res}]
        res = open_application(target)
        if res.get("ok"):
            return res.get("message", f"Opened {target}."), [{"tool": "open_application", "args": {"app_name": target}, "result": res}]

    # Web search
    search_match = re.match(r"^(?:search(?:\s+(?:google|youtube|github|wikipedia|bing))?\s+(?:for\s+)?|google\s+)(.+)$", lower)
    if search_match:
        engine = "google"
        for eng in ("youtube", "github", "wikipedia", "bing", "google"):
            if f"search {eng}" in lower:
                engine = eng
                break
        query = search_match.group(1).strip()
        res = search_web(query, engine=engine)
        return res.get("message", f"Searched {engine} for {query}."), [{"tool": "search_web", "args": {"query": query, "engine": engine}, "result": res}]

    # System time / status
    if any(p in lower for p in ("what time is it", "current time", "system status", "system info", "battery")):
        res = get_system_info()
        parts = [f"It's {res['time']} on {res['date']}."]
        if "cpu_percent" in res:
            parts.append(f"CPU is at {res['cpu_percent']}% and memory is at {res['memory_percent']}%.")
        if "battery_percent" in res:
            parts.append(f"Battery is at {res['battery_percent']}%.")
        return " ".join(parts), [{"tool": "get_system_info", "args": {}, "result": res}]

    return None


@app.get("/")
async def index() -> FileResponse:
    """Serve the futuristic Freddy web GUI."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
async def health() -> dict[str, Any]:
    """Return service health and active provider readiness."""
    cfg = load_config()
    provider = cfg.get("provider", "ollama")
    return {
        "status": "ok",
        "provider": provider,
        "has_api_key": bool(cfg.get("gemini_api_key")),
        "ready": provider == "ollama" or bool(cfg.get("gemini_api_key")),
        "model": cfg.get("ollama_model") if provider == "ollama" else cfg.get("model", "gemini-3.8-flash"),
    }


@app.get("/api/ollama/status")
async def ollama_status() -> dict[str, Any]:
    """Check if local Ollama server is reachable and list installed models."""
    cfg = load_config()
    base_url = cfg.get("ollama_url", "http://127.0.0.1:11434").rstrip("/")
    try:
        data = await asyncio.to_thread(_http_json, f"{base_url}/api/tags", None, 4)
        models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
        return {"online": True, "url": base_url, "models": models}
    except Exception as exc:
        return {"online": False, "url": base_url, "models": [], "error": str(exc)}


@app.get("/api/settings")
async def get_settings() -> dict[str, Any]:
    """Return current settings with masked Gemini API key."""
    cfg = load_config()
    raw_key = cfg.get("gemini_api_key", "")
    return {
        "provider": cfg.get("provider", "ollama"),
        "has_api_key": bool(raw_key),
        "gemini_api_key_masked": mask_api_key(raw_key),
        "model": cfg.get("model", "gemini-3.8-flash"),
        "ollama_url": cfg.get("ollama_url", "http://127.0.0.1:11434"),
        "ollama_model": cfg.get("ollama_model", "llama3.2"),
        "wake_word": cfg.get("wake_word", "hey freddy"),
        "wake_word_enabled": cfg.get("wake_word_enabled", True),
        "tts_rate": cfg.get("tts_rate", 1.05),
        "tts_pitch": cfg.get("tts_pitch", 1.0),
        "tts_voice": cfg.get("tts_voice", ""),
        "execute_commands": cfg.get("execute_commands", True),
    }


@app.post("/api/settings")
async def update_settings(payload: SettingsUpdate) -> dict[str, Any]:
    """Save provider, API keys, and assistant preferences."""
    updates = payload.model_dump(exclude_none=True)
    saved = save_config(updates)
    raw_key = saved.get("gemini_api_key", "")
    return {
        "ok": True,
        "provider": saved.get("provider", "ollama"),
        "has_api_key": bool(raw_key),
        "gemini_api_key_masked": mask_api_key(raw_key),
        "model": saved.get("model"),
        "ollama_url": saved.get("ollama_url"),
        "ollama_model": saved.get("ollama_model"),
        "wake_word": saved.get("wake_word"),
        "wake_word_enabled": saved.get("wake_word_enabled"),
        "tts_rate": saved.get("tts_rate"),
        "tts_pitch": saved.get("tts_pitch"),
        "tts_voice": saved.get("tts_voice"),
        "execute_commands": saved.get("execute_commands"),
    }


async def _chat_with_ollama(
    cfg: dict[str, Any],
    message: str,
    history: list[ChatMessage],
    allow_commands: bool,
) -> dict[str, Any]:
    """Handle chat using local Ollama /api/chat (fast-path PC commands first)."""
    # Fast-path: execute PC commands immediately without waiting for LLM round-trips
    if allow_commands:
        direct = _try_direct_pc_command(message)
        if direct:
            return {"reply": direct[0], "actions": direct[1], "model": "fast-local-command"}

    base_url = cfg.get("ollama_url", "http://127.0.0.1:11434").rstrip("/")
    model_name = cfg.get("ollama_model", "llama3.2")

    messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    for item in history[-4:]:
        role = "assistant" if item.role in ("assistant", "model") else "user"
        messages.append({"role": role, "content": item.text})
    messages.append({"role": "user", "content": message})

    body: dict[str, Any] = {
        "model": model_name,
        "messages": messages,
        "stream": False,
        "keep_alive": "30m",
        "options": {
            "num_ctx": 1024,
            "num_predict": 140,
            "temperature": 0.2,
        },
    }

    try:
        resp = await asyncio.to_thread(_http_json, f"{base_url}/api/chat", body, 90)
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="ignore")
        raise HTTPException(
            status_code=502,
            detail=f"Ollama error ({exc.code}): {err_body or exc.reason}",
        ) from exc
    except urllib.error.URLError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Cannot reach Ollama at {base_url}. Make sure Ollama is installed and running (e.g. 'ollama run {model_name}'). ({exc.reason})",
        ) from exc

    msg = resp.get("message", {})
    reply_text = (msg.get("content") or "").strip()
    return {
        "reply": reply_text or "I didn't catch a response. Could you try again?",
        "actions": [],
        "model": f"ollama/{model_name}",
    }


GEMINI_FALLBACK_MODELS = [
    "gemini-3.8-flash",
    "gemini-3.8-flash-lite",
    "gemini-3.8-pro",
    "gemini-3.0-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.5-pro",
]


def _is_model_switch_error(exc: Exception) -> bool:
    """Return True if the error indicates model overload, rate limit, or unavailability."""
    msg = str(exc).upper()
    return any(
        token in msg
        for token in (
            "503",
            "UNAVAILABLE",
            "HIGH DEMAND",
            "OVERLOADED",
            "429",
            "RESOURCE_EXHAUSTED",
            "404",
            "NOT_FOUND",
        )
    )


def _discover_gemini_models(client: Any) -> list[str]:
    """Query Gemini API for available text-chat models as a last-resort fallback."""
    excluded = ("embedding", "imagen", "veo", "tts", "audio", "image", "robotics", "computer-use")
    discovered: list[str] = []
    try:
        for m in client.models.list():
            name = getattr(m, "name", "") or ""
            short = name.removeprefix("models/")
            low = short.lower()
            methods = getattr(m, "supported_actions", None) or getattr(m, "supported_generation_methods", None) or []
            if (
                "gemini" in low
                and not any(tag in low for tag in excluded)
                and (not methods or "generateContent" in methods)
            ):
                discovered.append(short)
    except Exception:
        pass
    return discovered


def _run_gemini_with_model(
    client: Any,
    types: Any,
    model_name: str,
    base_contents: list[Any],
    gen_config: Any,
) -> dict[str, Any]:
    """Execute a Gemini chat + function-calling loop on a specific model."""
    contents = list(base_contents)
    executed_actions: list[dict[str, Any]] = []

    response = client.models.generate_content(
        model=model_name,
        contents=contents,
        config=gen_config,
    )

    for _ in range(3):
        fn_calls = getattr(response, "function_calls", None)
        if not fn_calls:
            break

        if response.candidates and response.candidates[0].content:
            contents.append(response.candidates[0].content)

        tool_parts: list[Any] = []
        for call in fn_calls:
            fn_name = call.name
            fn_args = dict(call.args or {})
            handler = TOOL_FUNCTIONS.get(fn_name)
            result = handler(**fn_args) if handler else {"ok": False, "message": f"Unknown tool '{fn_name}'."}
            executed_actions.append({"tool": fn_name, "args": fn_args, "result": result})
            tool_parts.append(types.Part.from_function_response(name=fn_name, response=result))

        contents.append(types.Content(role="user", parts=tool_parts))
        response = client.models.generate_content(
            model=model_name,
            contents=contents,
            config=gen_config,
        )

    reply_text = (response.text or "").strip()
    if not reply_text and executed_actions:
        reply_text = executed_actions[-1]["result"].get("message", "Done.")
    elif not reply_text:
        reply_text = "I didn't catch a response. Could you try again?"

    return {
        "reply": reply_text,
        "actions": executed_actions,
        "model": model_name,
    }


async def _chat_with_gemini(
    cfg: dict[str, Any],
    message: str,
    history: list[ChatMessage],
    allow_commands: bool,
) -> dict[str, Any]:
    """Handle chat and tool calls using a fallback pipeline across Gemini models (then Ollama)."""
    api_key = cfg.get("gemini_api_key", "").strip()
    if not api_key:
        raise HTTPException(
            status_code=400,
            detail="Gemini API key is not configured. Switch to Local Ollama or add a valid Gemini key in Settings.",
        )

    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise HTTPException(
            status_code=500,
            detail=f"google-genai package is not installed: {exc}",
        ) from exc

    primary_model = cfg.get("model", "gemini-3.8-flash")
    client = genai.Client(api_key=api_key)

    base_contents: list[types.Content] = []
    for item in history[-12:]:
        role = "model" if item.role in ("assistant", "model") else "user"
        base_contents.append(
            types.Content(role=role, parts=[types.Part.from_text(text=item.text)])
        )
    base_contents.append(
        types.Content(role="user", parts=[types.Part.from_text(text=message)])
    )

    gen_config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        temperature=0.2,
        tools=_build_gemini_tools() if allow_commands else None,
    )

    # Pipeline: primary model -> curated Gemini fallbacks -> discovered Gemini models -> local Ollama
    candidates: list[str] = [primary_model]
    for m in GEMINI_FALLBACK_MODELS:
        if m not in candidates:
            candidates.append(m)

    last_exc: Exception | None = None
    tried: set[str] = set()

    for candidate in candidates:
        tried.add(candidate)
        try:
            return await asyncio.to_thread(
                _run_gemini_with_model, client, types, candidate, base_contents, gen_config
            )
        except Exception as exc:
            last_exc = exc
            if not _is_model_switch_error(exc):
                raise HTTPException(status_code=500, detail=f"Gemini request failed: {exc}") from exc

    # Dynamic discovery fallback in case account has other Gemini models enabled
    discovered = await asyncio.to_thread(_discover_gemini_models, client)
    for candidate in discovered:
        if candidate in tried:
            continue
        tried.add(candidate)
        try:
            return await asyncio.to_thread(
                _run_gemini_with_model, client, types, candidate, base_contents, gen_config
            )
        except Exception as exc:
            last_exc = exc
            if not _is_model_switch_error(exc):
                raise HTTPException(status_code=500, detail=f"Gemini request failed: {exc}") from exc

    # Final fallback: execute direct PC commands if matched (no Ollama call)
    if allow_commands:
        direct = _try_direct_pc_command(message)
        if direct:
            return {"reply": direct[0], "actions": direct[1], "model": "fast-local-command"}

    raise HTTPException(
        status_code=503,
        detail=f"All Gemini models are currently unavailable ({last_exc}). Please try again shortly.",
    )


@app.post("/api/chat")
async def chat(payload: ChatRequest) -> dict[str, Any]:
    """Process a voice or text prompt using the configured AI provider."""
    cfg = load_config()
    provider = cfg.get("provider", "ollama")
    allow_commands = (
        payload.execute_commands
        if payload.execute_commands is not None
        else bool(cfg.get("execute_commands", True))
    )

    persona = _try_custom_persona(payload.message)
    if persona:
        return {"reply": persona[0], "actions": persona[1], "model": "freddy-custom"}

    if allow_commands:
        direct = _try_direct_pc_command(payload.message)
        if direct:
            return {"reply": direct[0], "actions": direct[1], "model": "fast-local-command"}

    if provider == "gemini":
        return await _chat_with_gemini(cfg, payload.message, payload.history, allow_commands)
    return await _chat_with_ollama(cfg, payload.message, payload.history, allow_commands)
