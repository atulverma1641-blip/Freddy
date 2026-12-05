/* Freddy AI Voice Assistant — Frontend Controller */

const IS_MOBILE = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent);

const state = {
  assistantState: "standby", // standby | listening | thinking | speaking
  provider: "gemini",
  wakeWordEnabled: true,
  wakeWord: "hey freddy",
  executeCommands: true,
  ttsRate: 1.05,
  ttsPitch: 1.0,
  ttsVoice: "",
  hasApiKey: false,
  audioUnlocked: false,
  history: [],
  awaitingCommandAfterWake: false,
  recognition: null,
  isRecognitionActive: false,
  audioCtx: null,
  analyser: null,
  freqData: null,
};

const els = {
  apiStatusDot: document.getElementById("apiStatusDot"),
  wakeToggleBtn: document.getElementById("wakeToggleBtn"),
  wakeToggleLabel: document.getElementById("wakeToggleLabel"),
  settingsBtn: document.getElementById("settingsBtn"),
  orbStage: document.getElementById("orbStage"),
  orbCoreBtn: document.getElementById("orbCoreBtn"),
  stateBadge: document.getElementById("stateBadge"),
  liveTranscript: document.getElementById("liveTranscript"),
  chatLog: document.getElementById("chatLog"),
  chatForm: document.getElementById("chatForm"),
  textInput: document.getElementById("textInput"),
  stopSpeechBtn: document.getElementById("stopSpeechBtn"),
  clearChatBtn: document.getElementById("clearChatBtn"),
  visualizerCanvas: document.getElementById("visualizerCanvas"),
  settingsModal: document.getElementById("settingsModal"),
  closeSettingsBtn: document.getElementById("closeSettingsBtn"),
  settingsForm: document.getElementById("settingsForm"),
  providerSelect: document.getElementById("providerSelect"),
  ollamaFields: document.getElementById("ollamaFields"),
  geminiFields: document.getElementById("geminiFields"),
  ollamaUrlInput: document.getElementById("ollamaUrlInput"),
  ollamaModelInput: document.getElementById("ollamaModelInput"),
  ollamaModelsList: document.getElementById("ollamaModelsList"),
  ollamaStatusHint: document.getElementById("ollamaStatusHint"),
  apiKeyInput: document.getElementById("apiKeyInput"),
  toggleKeyVisibility: document.getElementById("toggleKeyVisibility"),
  apiKeyStatus: document.getElementById("apiKeyStatus"),
  modelSelect: document.getElementById("modelSelect"),
  wakeWordInput: document.getElementById("wakeWordInput"),
  wakeEnabledCheck: document.getElementById("wakeEnabledCheck"),
  execCommandsCheck: document.getElementById("execCommandsCheck"),
  voiceSelect: document.getElementById("voiceSelect"),
  ttsRateRange: document.getElementById("ttsRateRange"),
  ttsRateVal: document.getElementById("ttsRateVal"),
  ttsPitchRange: document.getElementById("ttsPitchRange"),
  ttsPitchVal: document.getElementById("ttsPitchVal"),
  testVoiceBtn: document.getElementById("testVoiceBtn"),
  toast: document.getElementById("toast"),
};

function showToast(message) {
  els.toast.textContent = message;
  els.toast.classList.remove("hidden");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => els.toast.classList.add("hidden"), 3200);
}

function setAssistantState(newState, subtitle) {
  state.assistantState = newState;
  els.orbStage.dataset.state = newState;
  els.stateBadge.textContent = newState.toUpperCase();
  if (subtitle !== undefined) {
    els.liveTranscript.textContent = subtitle;
  }
}

function playWakeChime() {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!state.audioCtx) state.audioCtx = new AudioCtx();
    if (state.audioCtx.state === "suspended") {
      state.audioCtx.resume();
    }
    const now = state.audioCtx.currentTime;
    const osc = state.audioCtx.createOscillator();
    const gain = state.audioCtx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(587.33, now);
    osc.frequency.exponentialRampToValueAtTime(880, now + 0.14);
    gain.gain.setValueAtTime(0.08, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.22);
    osc.connect(gain);
    gain.connect(state.audioCtx.destination);
    osc.start(now);
    osc.stop(now + 0.23);
  } catch {
    // Ignore audio context autoplay restrictions
  }
}

/**
 * Unlock Web Audio & speechSynthesis synchronously inside a user gesture
 * so mobile Safari / Chrome do not block TTS after async fetch calls.
 */
function unlockMobileAudio() {
  if (state.audioUnlocked) return;
  state.audioUnlocked = true;

  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (AudioCtx) {
      if (!state.audioCtx) state.audioCtx = new AudioCtx();
      if (state.audioCtx.state === "suspended") {
        state.audioCtx.resume();
      }
    }
  } catch {
    // Ignore
  }

  try {
    if ("speechSynthesis" in window) {
      const prime = new SpeechSynthesisUtterance(" ");
      prime.volume = 0;
      prime.rate = 2;
      window.speechSynthesis.speak(prime);
    }
  } catch {
    // Ignore
  }
}

/* ---------------- Chat Rendering ---------------- */

function appendMessage(role, text, actions = [], modelLabel = "") {
  const wrapper = document.createElement("div");
  wrapper.className = `msg msg-${role === "user" ? "user" : "assistant"}`;

  const meta = document.createElement("div");
  meta.className = "msg-meta";
  meta.textContent =
    role === "user"
      ? "YOU"
      : modelLabel
        ? `FREDDY · ${modelLabel}`
        : "FREDDY";

  const bubble = document.createElement("div");
  bubble.className = "msg-bubble";
  bubble.textContent = text;

  wrapper.appendChild(meta);
  wrapper.appendChild(bubble);

  if (actions.length > 0) {
    const badges = document.createElement("div");
    badges.className = "action-badges";
    for (const act of actions) {
      const badge = document.createElement("span");
      const ok = act.result?.ok !== false;
      badge.className = `action-badge${ok ? "" : " error"}`;
      badge.textContent = act.result?.message || act.tool;
      badges.appendChild(badge);
    }
    wrapper.appendChild(badges);
  }

  els.chatLog.appendChild(wrapper);
  els.chatLog.scrollTop = els.chatLog.scrollHeight;
}

/* ---------------- Text-to-Speech ---------------- */

function populateVoices() {
  if (!("speechSynthesis" in window)) return;
  const voices = window.speechSynthesis.getVoices();
  const current = state.ttsVoice;
  els.voiceSelect.innerHTML = '<option value="">Auto (Best Natural Voice)</option>';

  voices.forEach((v) => {
    const opt = document.createElement("option");
    opt.value = v.name;
    opt.textContent = `${v.name} (${v.lang})`;
    if (v.name === current) opt.selected = true;
    els.voiceSelect.appendChild(opt);
  });
}

function pickBestVoice() {
  const voices = window.speechSynthesis.getVoices();
  if (!voices.length) return null;
  if (state.ttsVoice) {
    const exact = voices.find((v) => v.name === state.ttsVoice);
    if (exact) return exact;
  }
  return (
    voices.find((v) => /natural|neural|aria|guy|jenny|google us english/i.test(v.name)) ||
    voices.find((v) => v.lang.startsWith("en")) ||
    voices[0]
  );
}

function speakText(text, onDone = null) {
  if (!("speechSynthesis" in window) || !text) {
    setAssistantState("standby", 'Say "Hey Freddy" to speak');
    if (state.wakeWordEnabled) startListening();
    if (onDone) onDone();
    return;
  }

  // Pause speech recognition while speaking (Chrome conflicts with TTS + STT together)
  if (state.recognition && state.isRecognitionActive) {
    try { state.recognition.stop(); } catch {}
    state.isRecognitionActive = false;
  }

  // Chrome bug: cancel() then immediate speak() silently fails. Add a small delay.
  window.speechSynthesis.cancel();

  setTimeout(() => {
    const utterance = new SpeechSynthesisUtterance(text);
    const voice = pickBestVoice();
    if (voice) utterance.voice = voice;
    utterance.rate = Number(state.ttsRate) || 1.05;
    utterance.pitch = Number(state.ttsPitch) || 1.0;
    utterance.volume = 1.0;

    let started = false;
    let finished = false;

    utterance.onstart = () => {
      started = true;
      setAssistantState("speaking", "Speaking...");
      els.stopSpeechBtn.classList.remove("hidden");
    };

    const finishSpeech = () => {
      if (finished) return;
      finished = true;
      els.stopSpeechBtn.classList.add("hidden");
      setAssistantState("standby", 'Say "Hey Freddy" to speak');
      // Re-activate wake word listening after speaking finishes
      if (state.wakeWordEnabled) {
        setTimeout(() => startListening(), 200);
      }
      if (onDone) onDone();
    };

    utterance.onend = finishSpeech;
    utterance.onerror = (e) => {
      console.warn("TTS error:", e.error);
      finishSpeech();
    };

    // Chrome long-text bug: speechSynthesis pauses after ~15s.
    // Keep it alive with a resume timer.
    const keepAlive = setInterval(() => {
      if (!window.speechSynthesis.speaking) {
        clearInterval(keepAlive);
        return;
      }
      window.speechSynthesis.pause();
      window.speechSynthesis.resume();
    }, 10000);

    utterance.addEventListener("end", () => clearInterval(keepAlive));
    utterance.addEventListener("error", () => clearInterval(keepAlive));

    window.speechSynthesis.speak(utterance);

    // Fallback: if onstart never fires within 500ms, speech silently failed — retry once
    setTimeout(() => {
      if (!started && !finished && !window.speechSynthesis.speaking) {
        console.warn("TTS silent fail detected, retrying...");
        window.speechSynthesis.cancel();
        setTimeout(() => window.speechSynthesis.speak(utterance), 100);
      }
    }, 500);
  }, 150);
}

/* ---------------- Backend API ---------------- */

async function sendToFreddy(promptText) {
  const cleaned = promptText.trim();
  if (!cleaned) return;

  if (state.provider === "gemini" && !state.hasApiKey) {
    showToast("Please add your Gemini API key in Settings or switch to Local Ollama.");
    openSettingsModal();
    return;
  }

  appendMessage("user", cleaned);
  setAssistantState("thinking", "Processing...");

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: cleaned,
        history: state.history.slice(-10),
        execute_commands: state.executeCommands,
      }),
    });

    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || "Request failed");
    }

    state.history.push({ role: "user", text: cleaned });
    state.history.push({ role: "assistant", text: data.reply });

    // In cloud/serverless mode, open returned URLs in the user's browser
    for (const act of data.actions || []) {
      const targetUrl = act.result?.open_in_browser;
      if (targetUrl) {
        window.open(targetUrl, "_blank", "noopener,noreferrer");
      }
    }

    appendMessage("assistant", data.reply, data.actions || [], data.model || "");
    speakText(data.reply);
  } catch (err) {
    appendMessage("assistant", `Error: ${err.message}`);
    setAssistantState("standby", "Ready");
    showToast(err.message);
  }
}

function syncProviderVisibility() {
  const isGemini = els.providerSelect.value === "gemini";
  els.geminiFields.classList.toggle("hidden", !isGemini);
  els.ollamaFields.classList.toggle("hidden", isGemini);
}

async function checkOllamaStatus() {
  try {
    const res = await fetch("/api/ollama/status");
    const data = await res.json();
    els.ollamaModelsList.innerHTML = "";
    if (data.online) {
      data.models.forEach((m) => {
        const opt = document.createElement("option");
        opt.value = m;
        els.ollamaModelsList.appendChild(opt);
      });
      els.ollamaStatusHint.textContent = data.models.length
        ? `Ollama online — installed models: ${data.models.join(", ")}`
        : "Ollama online — no models pulled yet. Run: ollama pull llama3.2";
    } else {
      els.ollamaStatusHint.textContent =
        "Ollama not detected yet. Install from ollama.com and run: ollama run llama3.2 (PC commands still work!).";
    }
  } catch {
    els.ollamaStatusHint.textContent = "Could not check Ollama status.";
  }
}

async function loadSettings() {
  try {
    const res = await fetch("/api/settings");
    const cfg = await res.json();

    state.provider = cfg.provider || "ollama";
    state.hasApiKey = Boolean(cfg.has_api_key);
    state.wakeWord = (cfg.wake_word || "hey freddy").toLowerCase();
    state.wakeWordEnabled = Boolean(cfg.wake_word_enabled);
    state.ttsRate = cfg.tts_rate ?? 1.05;
    state.ttsPitch = cfg.tts_pitch ?? 1.0;
    state.ttsVoice = cfg.tts_voice || "";
    state.executeCommands = cfg.execute_commands ?? true;

    const isReady = state.provider === "ollama" || state.hasApiKey;
    els.apiStatusDot.classList.toggle("online", isReady);
    els.apiKeyStatus.textContent = state.hasApiKey
      ? `Saved key: ${cfg.gemini_api_key_masked}`
      : "No API key saved yet. Add one to activate Gemini.";

    els.providerSelect.value = state.provider;
    els.ollamaUrlInput.value = cfg.ollama_url || "http://127.0.0.1:11434";
    els.ollamaModelInput.value = cfg.ollama_model || "llama3.2";
    els.modelSelect.value = cfg.model || "gemini-3.8-flash";
    els.wakeWordInput.value = state.wakeWord;
    els.wakeEnabledCheck.checked = state.wakeWordEnabled;
    els.execCommandsCheck.checked = state.executeCommands;
    els.ttsRateRange.value = state.ttsRate;
    els.ttsRateVal.textContent = Number(state.ttsRate).toFixed(2);
    els.ttsPitchRange.value = state.ttsPitch;
    els.ttsPitchVal.textContent = Number(state.ttsPitch).toFixed(2);

    syncProviderVisibility();
    updateWakeToggleUI();
    populateVoices();
    if (state.provider === "ollama") {
      checkOllamaStatus();
    }
  } catch {
    showToast("Could not load backend settings.");
  }
}

function updateWakeToggleUI() {
  els.wakeToggleBtn.classList.toggle("active", state.wakeWordEnabled);
  els.wakeToggleLabel.textContent = state.wakeWordEnabled
    ? "Wake Word: ON"
    : "Wake Word: OFF";
}

/* ---------------- Speech-to-Text & Wake Word ---------------- */

function normalizeWakeVariants(phrase) {
  const base = phrase.trim().toLowerCase();
  if (base === "hey freddy") {
    return ["hey freddy", "hey freddie", "hey fredy", "hey fredi", "ok freddy", "ok fredy"];
  }
  return [base];
}

function initSpeechRecognition() {
  if (!window.isSecureContext) {
    const msg = "Microphone requires HTTPS. Open Freddy using your https:// URL.";
    els.liveTranscript.textContent = msg;
    showToast(msg);
    return;
  }

  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRec) {
    const msg = "Voice input is not supported in this browser. Use Chrome/Safari or type below.";
    els.liveTranscript.textContent = msg;
    return;
  }

  const rec = new SpeechRec();
  rec.continuous = !IS_MOBILE;
  rec.interimResults = true;
  rec.lang = "en-US";

  rec.onresult = (event) => {
    if (state.assistantState === "speaking") return;

    let interim = "";
    let finalText = "";
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const t = event.results[i][0].transcript;
      if (event.results[i].isFinal) {
        finalText += t;
      } else {
        interim += t;
      }
    }

    const combined = (finalText || interim).trim();
    if (!combined) return;

    if (state.awaitingCommandAfterWake) {
      els.liveTranscript.textContent = combined;

      // Reset the auto-send timeout on each interim update
      clearTimeout(state._wakeTimeout);

      if (finalText.trim()) {
        // Got final transcript — send immediately
        state.awaitingCommandAfterWake = false;
        sendToFreddy(finalText.trim());
      } else if (interim.trim().length > 2) {
        // Chrome sometimes never finalizes in continuous mode.
        // Auto-send interim text after 2 seconds of silence.
        state._wakeTimeout = setTimeout(() => {
          if (state.awaitingCommandAfterWake && interim.trim()) {
            state.awaitingCommandAfterWake = false;
            sendToFreddy(interim.trim());
          }
        }, 2000);
      }
      return;
    }

    if (state.wakeWordEnabled) {
      const lower = combined.toLowerCase();
      const variants = normalizeWakeVariants(state.wakeWord);
      const matched = variants.find((v) => lower.includes(v));

      if (matched) {
        const idx = lower.indexOf(matched) + matched.length;
        const remainder = combined.slice(idx).replace(/^[,.\s]+/, "").trim();

        if (finalText.trim()) {
          playWakeChime();
          if (remainder.length > 1) {
            sendToFreddy(remainder);
          } else {
            const wakeReply = "Hii Boss!";
            appendMessage("user", combined);
            appendMessage("assistant", wakeReply, [], "freddy-custom");
            speakText(wakeReply, () => {
              state.awaitingCommandAfterWake = true;
              clearTimeout(state._wakeTimeout);
              setAssistantState("listening", "Listening for your command...");

              // Master timeout for wake word activated listening
              state._wakeTimeout = setTimeout(() => {
                if (state.awaitingCommandAfterWake) {
                  state.awaitingCommandAfterWake = false;
                  setAssistantState("standby", 'No command heard. Say "Hey Freddy" again.');
                }
              }, 10000);
            });
          }
        } else {
          setAssistantState("listening", remainder || "Listening...");
        }
      }
    }
  };

  rec.onerror = (e) => {
    state.isRecognitionActive = false;
    if (e.error === "not-allowed" || e.error === "service-not-allowed") {
      const msg = "Microphone permission denied. Please allow mic access in browser settings.";
      showToast(msg);
      setAssistantState("standby", msg);
      state.wakeWordEnabled = false;
      state.awaitingCommandAfterWake = false;
      updateWakeToggleUI();
    } else if (e.error === "audio-capture") {
      const msg = "No microphone found. Check your device audio input.";
      showToast(msg);
      setAssistantState("standby", msg);
      state.awaitingCommandAfterWake = false;
    } else if (e.error === "network") {
      showToast("Voice recognition network error. Check your internet connection.");
    } else if (e.error === "no-speech" && IS_MOBILE && state.awaitingCommandAfterWake) {
      state.awaitingCommandAfterWake = false;
      setAssistantState("standby", "No speech heard. Tap the orb to try again.");
    }
  };

  rec.onend = () => {
    state.isRecognitionActive = false;
    // On desktop, keep continuous wake-word listening alive.
    // On mobile, avoid background auto-restart loops that trigger browser blocks.
    if (!IS_MOBILE && (state.wakeWordEnabled || state.awaitingCommandAfterWake)) {
      setTimeout(() => {
        try {
          rec.start();
          state.isRecognitionActive = true;
        } catch {
          // Ignore rapid restart errors
        }
      }, 100);
    } else if (IS_MOBILE && state.awaitingCommandAfterWake) {
      state.awaitingCommandAfterWake = false;
      setAssistantState("standby", "Tap the orb to speak");
    }
  };

  state.recognition = rec;
  if (state.wakeWordEnabled && !IS_MOBILE) {
    startListening();
  }
}

async function initAudioVisualizer() {
  if (state.analyser) return;
  if (!navigator.mediaDevices?.getUserMedia) return;
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!state.audioCtx) state.audioCtx = new AudioCtx();
    if (state.audioCtx.state === "suspended") {
      await state.audioCtx.resume();
    }
    const source = state.audioCtx.createMediaStreamSource(stream);
    state.analyser = state.audioCtx.createAnalyser();
    state.analyser.fftSize = 128;
    source.connect(state.analyser);
    state.freqData = new Uint8Array(state.analyser.frequencyBinCount);
  } catch (err) {
    if (err && (err.name === "NotAllowedError" || err.name === "PermissionDeniedError")) {
      showToast("Microphone permission denied. Allow mic access to use voice.");
      els.liveTranscript.textContent = "Microphone blocked — allow mic permission in browser settings.";
    }
  }
}

function startListening() {
  if (!state.recognition) {
    showToast("Voice recognition is not available in this browser.");
    return;
  }
  initAudioVisualizer();
  if (!state.isRecognitionActive) {
    try {
      state.recognition.start();
      state.isRecognitionActive = true;
    } catch {
      // Already started or awaiting permission
    }
  }
}

function drawVisualizer() {
  const canvas = els.visualizerCanvas;
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  const cx = w / 2;
  const cy = h / 2;
  const baseRadius = 96;

  ctx.clearRect(0, 0, w, h);

  let energy = 0;
  if (state.analyser && state.freqData) {
    state.analyser.getByteFrequencyData(state.freqData);
    const sum = state.freqData.reduce((a, b) => a + b, 0);
    energy = sum / (state.freqData.length * 255);
  }

  const t = performance.now() * 0.003;
  const bars = 48;
  for (let i = 0; i < bars; i++) {
    const angle = (i / bars) * Math.PI * 2;
    let amp = 4 + Math.sin(t * 2 + i * 0.4) * 3;

    if (state.assistantState === "listening") {
      amp += energy * 48;
    } else if (state.assistantState === "speaking") {
      amp += 12 + Math.abs(Math.sin(t * 4 + i * 0.7)) * 18;
    } else if (state.assistantState === "thinking") {
      amp += 8 + Math.sin(t * 6 + i * 0.5) * 8;
    } else {
      amp += energy * 18;
    }

    const r1 = baseRadius;
    const r2 = baseRadius + amp;
    const x1 = cx + Math.cos(angle) * r1;
    const y1 = cy + Math.sin(angle) * r1;
    const x2 = cx + Math.cos(angle) * r2;
    const y2 = cy + Math.sin(angle) * r2;

    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.lineWidth = 2.4;
    ctx.strokeStyle =
      state.assistantState === "listening"
        ? "rgba(16, 185, 129, 0.85)"
        : state.assistantState === "thinking"
          ? "rgba(139, 92, 246, 0.85)"
          : "rgba(0, 240, 255, 0.8)";
    ctx.stroke();
  }

  requestAnimationFrame(drawVisualizer);
}

/* ---------------- Settings Modal ---------------- */

function openSettingsModal() {
  els.settingsModal.classList.remove("hidden");
}

function closeSettingsModal() {
  els.settingsModal.classList.add("hidden");
}

/* ---------------- Event Listeners ---------------- */

els.orbCoreBtn.addEventListener("click", () => {
  unlockMobileAudio();
  window.speechSynthesis?.cancel();

  state.awaitingCommandAfterWake = true;
  clearTimeout(state._wakeTimeout);
  playWakeChime();
  setAssistantState("listening", "Listening for your command...");

  // Start recognition synchronously inside the click handler so mobile browsers preserve the user gesture
  if (state.recognition && !state.isRecognitionActive) {
    startListening();
  } else if (state.recognition && state.isRecognitionActive && !IS_MOBILE) {
    try { state.recognition.stop(); } catch {}
    state.isRecognitionActive = false;
    setTimeout(() => startListening(), 150);
  }

  // Master timeout: if nothing captured in 10 seconds, go back to standby
  state._wakeTimeout = setTimeout(() => {
    if (state.awaitingCommandAfterWake) {
      state.awaitingCommandAfterWake = false;
      setAssistantState("standby", 'No command heard. Say "Hey Freddy" or tap the orb again.');
    }
  }, 10000);
});

els.wakeToggleBtn.addEventListener("click", async () => {
  state.wakeWordEnabled = !state.wakeWordEnabled;
  updateWakeToggleUI();
  if (state.wakeWordEnabled) {
    startListening();
  } else if (state.recognition && state.isRecognitionActive) {
    state.recognition.stop();
  }
  await fetch("/api/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ wake_word_enabled: state.wakeWordEnabled }),
  });
});

els.chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  unlockMobileAudio();
  const val = els.textInput.value.trim();
  if (!val) return;
  els.textInput.value = "";
  sendToFreddy(val);
});

document.querySelectorAll(".chip-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    unlockMobileAudio();
    const prompt = btn.dataset.prompt;
    if (prompt) sendToFreddy(prompt);
  });
});

els.stopSpeechBtn.addEventListener("click", () => {
  window.speechSynthesis?.cancel();
  els.stopSpeechBtn.classList.add("hidden");
  setAssistantState("standby", 'Say "Hey Freddy" to speak');
  if (state.wakeWordEnabled) {
    setTimeout(() => startListening(), 200);
  }
});

els.clearChatBtn.addEventListener("click", () => {
  state.history = [];
  els.chatLog.innerHTML = "";
  appendMessage("assistant", "Conversation cleared. Ready for your next command.");
});

els.settingsBtn.addEventListener("click", openSettingsModal);
els.closeSettingsBtn.addEventListener("click", closeSettingsModal);
els.settingsModal.addEventListener("click", (e) => {
  if (e.target === els.settingsModal) closeSettingsModal();
});

els.toggleKeyVisibility.addEventListener("click", () => {
  const isPass = els.apiKeyInput.type === "password";
  els.apiKeyInput.type = isPass ? "text" : "password";
  els.toggleKeyVisibility.textContent = isPass ? "Hide" : "Show";
});

els.ttsRateRange.addEventListener("input", () => {
  els.ttsRateVal.textContent = Number(els.ttsRateRange.value).toFixed(2);
});

els.ttsPitchRange.addEventListener("input", () => {
  els.ttsPitchVal.textContent = Number(els.ttsPitchRange.value).toFixed(2);
});

els.testVoiceBtn.addEventListener("click", () => {
  state.ttsVoice = els.voiceSelect.value;
  state.ttsRate = Number(els.ttsRateRange.value);
  state.ttsPitch = Number(els.ttsPitchRange.value);
  speakText("Hello! I am Freddy, your AI voice assistant. All systems are operational.");
});

els.providerSelect.addEventListener("change", () => {
  syncProviderVisibility();
  if (els.providerSelect.value === "ollama") {
    checkOllamaStatus();
  }
});

els.settingsForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    provider: els.providerSelect.value,
    ollama_url: els.ollamaUrlInput.value.trim() || "http://127.0.0.1:11434",
    ollama_model: els.ollamaModelInput.value.trim() || "llama3.2",
    model: els.modelSelect.value,
    wake_word: els.wakeWordInput.value.trim().toLowerCase() || "hey freddy",
    wake_word_enabled: els.wakeEnabledCheck.checked,
    execute_commands: els.execCommandsCheck.checked,
    tts_voice: els.voiceSelect.value,
    tts_rate: Number(els.ttsRateRange.value),
    tts_pitch: Number(els.ttsPitchRange.value),
  };

  const newKey = els.apiKeyInput.value.trim();
  if (newKey) {
    payload.gemini_api_key = newKey;
  }

  try {
    const res = await fetch("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error("Failed to save settings");
    els.apiKeyInput.value = "";
    await loadSettings();
    closeSettingsModal();
    showToast("Settings saved!");
  } catch (err) {
    showToast(err.message);
  }
});

if ("speechSynthesis" in window) {
  window.speechSynthesis.onvoiceschanged = populateVoices;
}

/* ---------------- Boot ---------------- */
(async function boot() {
  await loadSettings();
  initSpeechRecognition();
  drawVisualizer();

  // Browsers require a user gesture before microphone/audio access.
  if (IS_MOBILE) {
    els.liveTranscript.textContent = "Tap the orb to speak with Freddy";
    const unlockOnce = () => {
      unlockMobileAudio();
      document.removeEventListener("touchstart", unlockOnce);
      document.removeEventListener("click", unlockOnce);
    };
    document.addEventListener("touchstart", unlockOnce, { once: true });
    document.addEventListener("click", unlockOnce, { once: true });
  } else if (state.wakeWordEnabled && !state.isRecognitionActive) {
    const activateMic = () => {
      unlockMobileAudio();
      startListening();
      if (state.isRecognitionActive) {
        showToast('🎙️ Wake word active — say "Hey Freddy" anytime!');
      }
      document.removeEventListener("click", activateMic);
      document.removeEventListener("touchstart", activateMic);
      document.removeEventListener("keydown", activateMic);
    };
    document.addEventListener("click", activateMic, { once: true });
    document.addEventListener("touchstart", activateMic, { once: true });
    document.addEventListener("keydown", activateMic, { once: true });
    els.liveTranscript.textContent =
      'Click anywhere or press a key to activate "Hey Freddy" wake word';
  }
})();
