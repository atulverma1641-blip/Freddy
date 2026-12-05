"""PC system command execution tools for Freddy."""

from __future__ import annotations

import datetime
import os
import platform
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
import webbrowser
from typing import Any

IS_SERVERLESS = bool(os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME"))

# Common Windows application mappings (lowercase alias -> executable or URI)
WINDOWS_APPS: dict[str, str] = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
    "cmd": "cmd.exe",
    "command prompt": "cmd.exe",
    "powershell": "powershell.exe",
    "terminal": "wt.exe",
    "windows terminal": "wt.exe",
    "explorer": "explorer.exe",
    "file explorer": "explorer.exe",
    "files": "explorer.exe",
    "task manager": "taskmgr.exe",
    "settings": "ms-settings:",
    "control panel": "control.exe",
    "chrome": "chrome.exe",
    "google chrome": "chrome.exe",
    "edge": "msedge.exe",
    "microsoft edge": "msedge.exe",
    "firefox": "firefox.exe",
    "vscode": "code",
    "vs code": "code",
    "visual studio code": "code",
    "spotify": "spotify:",
    "discord": "discord:",
    "word": "winword.exe",
    "excel": "excel.exe",
    "powerpoint": "powerpnt.exe",
    "snipping tool": "snippingtool.exe",
}


def open_application(app_name: str) -> dict[str, Any]:
    """Open a desktop application or system utility by name."""
    if IS_SERVERLESS:
        return {
            "ok": False,
            "action": "open_application",
            "app": app_name,
            "message": f"Opening desktop app '{app_name}' is only available when running Freddy locally on your PC.",
        }
    cleaned = app_name.strip().lower()
    if not cleaned:
        return {"ok": False, "message": "No application name provided."}

    target = WINDOWS_APPS.get(cleaned)

    try:
        if sys.platform == "win32":
            if target:
                if target.endswith(":"):
                    os.startfile(target)  # noqa: S606
                else:
                    resolved = shutil.which(target) or target
                    subprocess.Popen(
                        [resolved],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                return {
                    "ok": True,
                    "action": "open_application",
                    "app": app_name,
                    "message": f"Opened {app_name}.",
                }

            # Fallback: check if executable exists in PATH
            resolved = shutil.which(cleaned) or shutil.which(f"{cleaned}.exe")
            if resolved:
                subprocess.Popen(
                    [resolved],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return {
                    "ok": True,
                    "action": "open_application",
                    "app": app_name,
                    "message": f"Opened {app_name}.",
                }

            return {
                "ok": False,
                "action": "open_application",
                "app": app_name,
                "message": f"Could not find application '{app_name}'.",
            }

        # Non-Windows fallback (macOS / Linux)
        resolved = shutil.which(cleaned)
        if resolved:
            subprocess.Popen(
                [resolved],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return {
                "ok": True,
                "action": "open_application",
                "app": app_name,
                "message": f"Opened {app_name}.",
            }
        return {
            "ok": False,
            "action": "open_application",
            "app": app_name,
            "message": f"Application '{app_name}' not found on this OS.",
        }
    except Exception as exc:
        return {
            "ok": False,
            "action": "open_application",
            "app": app_name,
            "message": f"Failed to open {app_name}: {exc}",
        }


def search_web(query: str, engine: str = "google") -> dict[str, Any]:
    """Search the web in the user's default browser."""
    cleaned_query = query.strip()
    if not cleaned_query:
        return {"ok": False, "message": "Search query cannot be empty."}

    encoded = urllib.parse.quote_plus(cleaned_query)
    engine_key = engine.strip().lower()
    urls = {
        "google": f"https://www.google.com/search?q={encoded}",
        "youtube": f"https://www.youtube.com/results?search_query={encoded}",
        "github": f"https://github.com/search?q={encoded}",
        "wikipedia": f"https://en.wikipedia.org/wiki/Special:Search?search={encoded}",
        "bing": f"https://www.bing.com/search?q={encoded}",
    }
    url = urls.get(engine_key, urls["google"])

    try:
        if not IS_SERVERLESS:
            webbrowser.open(url)
        return {
            "ok": True,
            "action": "search_web",
            "query": cleaned_query,
            "engine": engine_key,
            "url": url,
            "open_in_browser": url if IS_SERVERLESS else None,
            "message": f"Searched {engine_key} for '{cleaned_query}'.",
        }
    except Exception as exc:
        return {
            "ok": False,
            "action": "search_web",
            "message": f"Failed to open browser search: {exc}",
        }


def open_url(url: str) -> dict[str, Any]:
    """Open an HTTP/HTTPS URL in the default browser."""
    cleaned = url.strip()
    if not cleaned.startswith(("http://", "https://")):
        cleaned = f"https://{cleaned}"
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return {"ok": False, "action": "open_url", "message": "Invalid URL."}

    try:
        if not IS_SERVERLESS:
            webbrowser.open(cleaned)
        return {
            "ok": True,
            "action": "open_url",
            "url": cleaned,
            "open_in_browser": cleaned if IS_SERVERLESS else None,
            "message": f"Opened {cleaned}.",
        }
    except Exception as exc:
        return {"ok": False, "action": "open_url", "message": f"Failed to open URL: {exc}"}


def _windows_volume_pycaw(action: str, level: int | None) -> dict[str, Any] | None:
    """Attempt Windows volume control via pycaw COM interface."""
    try:
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL, CoInitialize, CoUninitialize
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    except ImportError:
        return None

    CoInitialize()
    try:
        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        volume = cast(interface, POINTER(IAudioEndpointVolume))

        if action == "mute":
            volume.SetMute(1, None)
            return {"ok": True, "action": "control_volume", "message": "System audio muted."}
        if action == "unmute":
            volume.SetMute(0, None)
            return {"ok": True, "action": "control_volume", "message": "System audio unmuted."}
        if action == "set" and level is not None:
            clamped = max(0, min(100, int(level)))
            volume.SetMasterVolumeLevelScalar(clamped / 100.0, None)
            return {
                "ok": True,
                "action": "control_volume",
                "level": clamped,
                "message": f"System volume set to {clamped}%.",
            }
        if action in ("up", "down"):
            current = volume.GetMasterVolumeLevelScalar()
            delta = 0.1 if action == "up" else -0.1
            new_val = max(0.0, min(1.0, current + delta))
            volume.SetMasterVolumeLevelScalar(new_val, None)
            pct = round(new_val * 100)
            return {
                "ok": True,
                "action": "control_volume",
                "level": pct,
                "message": f"System volume adjusted to {pct}%.",
            }
        return {"ok": False, "action": "control_volume", "message": f"Unknown volume action '{action}'."}
    finally:
        CoUninitialize()


def _windows_volume_keybd(action: str) -> dict[str, Any]:
    """Fallback Windows volume control using virtual media key events."""
    import ctypes

    vk_map = {
        "mute": 0xAD,    # VK_VOLUME_MUTE
        "unmute": 0xAD,
        "down": 0xAE,    # VK_VOLUME_DOWN
        "up": 0xAF,      # VK_VOLUME_UP
    }
    vk = vk_map.get(action)
    if vk is None:
        return {
            "ok": False,
            "action": "control_volume",
            "message": "Exact volume percentage requires 'pycaw'. Try 'up', 'down', 'mute', or 'unmute'.",
        }

    repeats = 5 if action in ("up", "down") else 1
    for _ in range(repeats):
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
    return {
        "ok": True,
        "action": "control_volume",
        "message": f"Executed volume {action}.",
    }


def control_volume(action: str, level: int | None = None) -> dict[str, Any]:
    """Control PC master volume: 'up', 'down', 'mute', 'unmute', or 'set' (0-100)."""
    act = action.strip().lower()
    if sys.platform != "win32":
        return {
            "ok": False,
            "action": "control_volume",
            "message": "System volume control is currently implemented for Windows.",
        }

    pycaw_result = _windows_volume_pycaw(act, level)
    if pycaw_result is not None:
        return pycaw_result
    return _windows_volume_keybd(act)


def get_system_info() -> dict[str, Any]:
    """Return current date, time, OS, and optional CPU/memory/battery stats."""
    now = datetime.datetime.now()
    info: dict[str, Any] = {
        "ok": True,
        "action": "get_system_info",
        "time": now.strftime("%I:%M %p"),
        "date": now.strftime("%A, %B %d, %Y"),
        "os": f"{platform.system()} {platform.release()}",
    }
    try:
        import psutil

        info["cpu_percent"] = psutil.cpu_percent(interval=0.1)
        info["memory_percent"] = psutil.virtual_memory().percent
        battery = psutil.sensors_battery()
        if battery is not None:
            info["battery_percent"] = round(battery.percent)
            info["power_plugged"] = battery.power_plugged
    except ImportError:
        pass
    return info


def play_youtube_song(song_name: str) -> dict[str, Any]:
    """Search for and play a song on YouTube in the default web browser."""
    cleaned = song_name.strip()
    if not cleaned:
        return {"ok": False, "action": "play_youtube_song", "message": "Song name cannot be empty."}

    # Try pywhatkit first if installed
    try:
        import pywhatkit

        pywhatkit.playonyt(cleaned)
        return {
            "ok": True,
            "action": "play_youtube_song",
            "song": cleaned,
            "message": f"Playing '{cleaned}' on YouTube.",
        }
    except Exception:
        pass

    # Fallback: resolve top YouTube watch URL via stdlib, or open search results
    encoded = urllib.parse.quote_plus(cleaned)
    search_url = f"https://www.youtube.com/results?search_query={encoded}"
    watch_url = search_url

    try:
        req = urllib.request.Request(
            search_url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        match = re.search(r'"videoId":"([a-zA-Z0-9_-]{11})"', html)
        if match:
            watch_url = f"https://www.youtube.com/watch?v={match.group(1)}"
    except Exception:
        pass

    try:
        if not IS_SERVERLESS:
            webbrowser.open(watch_url)
        return {
            "ok": True,
            "action": "play_youtube_song",
            "song": cleaned,
            "url": watch_url,
            "open_in_browser": watch_url if IS_SERVERLESS else None,
            "message": f"Playing '{cleaned}' on YouTube.",
        }
    except Exception as exc:
        return {
            "ok": False,
            "action": "play_youtube_song",
            "message": f"Failed to open YouTube: {exc}",
        }
