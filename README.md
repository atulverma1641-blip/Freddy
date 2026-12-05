# FREDDY — Futuristic AI Voice Assistant

Freddy is a local-first AI voice assistant powered by **FastAPI**, **Google Gemini (`google-genai`)**, and a glowing futuristic **HTML/CSS/JavaScript** web interface.

## Features
- **Real-Time Voice Input & Wake Word**: Continuous Speech-to-Text with `"Hey Freddy"` wake-word detection (plus click-to-talk orb and text input).
- **Gemini AI + PC System Commands**: Uses Gemini function calling to:
  - Open desktop apps (`open_application`) — Notepad, Calculator, Chrome, Edge, VS Code, Terminal, Explorer, Settings, Spotify, etc.
  - Search the web (`search_web`) — Google, YouTube, GitHub, Wikipedia, Bing.
  - Open URLs (`open_url`).
  - Control Windows master volume (`control_volume`) — `up`, `down`, `mute`, `unmute`, or `set` (0–100%).
  - Check system time, date, CPU, memory, and battery (`get_system_info`).
- **Natural Text-to-Speech**: Browser `speechSynthesis` with automatic neural/natural voice selection, adjustable rate/pitch, and a live audio-reactive orb visualizer.
- **Settings Panel**: Configure your Gemini API key, model, wake phrase, TTS voice, and command permissions directly from the UI (persisted in `freddy_config.json` and `.env`).

## Setup & Run (Windows)

1. Ensure **Python 3.10+** is installed and added to `PATH`.
2. Double-click `start_freddy.bat` — or run manually:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   uvicorn app:app --host 127.0.0.1 --port 8000 --reload
   ```
3. Open **http://127.0.0.1:8000** in **Google Chrome** or **Microsoft Edge** (recommended for Web Speech API microphone support).
4. Click **Settings** (top right) and paste your **Gemini API Key**, then click **Save Settings**.

## Project Files
- `app.py` — FastAPI server, Gemini chat + tool-calling loop, and settings API.
- `system_tools.py` — Windows/OS command handlers (apps, web search, URLs, volume, system info).
- `config_store.py` — Local configuration and `.env` persistence.
- `static/index.html`, `static/styles.css`, `static/app.js` — Futuristic glowing GUI, orb visualizer, wake-word STT, and TTS.
- `requirements.txt` — Python dependencies.
- `start_freddy.bat` — One-click Windows launcher.
