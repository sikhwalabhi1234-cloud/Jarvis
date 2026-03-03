"""
JARVIS - Just A Rather Very Intelligent System
Voice-activated AI assistant for Windows

Architecture:
  1. WakeWordListener  — always-on, listens for "hey jarvis" (Vosk, offline, lightweight)
  2. CommandListener   — records speech after wake word
  3. AIBrain           — sends transcript to Claude API, gets intelligent response
  4. Speaker           — text-to-speech output (pyttsx3, offline) or ElevenLabs (online)
  5. ActionExecutor    — executes system commands parsed from AI response
  6. JarvisCore        — orchestrates everything, runs as background service

Install:
    pip install vosk sounddevice pyttsx3 google-genai pyautogui requests numpy
    # Download Vosk model (small, ~50MB):
    # https://alphacephei.com/vosk/models  ->  vosk-model-small-en-us-0.15
    # Extract to same folder as this file as "vosk-model"

Optional (better voice):
    pip install elevenlabs
"""

import os, sys, json, time, math, threading, queue, subprocess, re
import tempfile, webbrowser, shutil, urllib.request, zipfile
import numpy as np
import sounddevice as sd
import platform

# ── Anthropic ────────────────────────────────────────────────
try:
    from groq import Groq
    GROQ_OK = True
except ImportError:
    GROQ_OK = False
    print("[WARN] groq not installed: pip install groq")

# ── TTS ──────────────────────────────────────────────────────
try:
    import pyttsx3
    PYTTSX3_OK = True
except ImportError:
    PYTTSX3_OK = False
    print("[WARN] pyttsx3 not installed: pip install pyttsx3")

# ── Vosk STT (wake word only) ────────────────────────────────
try:
    from vosk import Model, KaldiRecognizer
    VOSK_OK = True
except ImportError:
    VOSK_OK = False
    print("[WARN] vosk not installed: pip install vosk")

# ── Google STT (command recognition) ─────────────────────────
try:
    import speech_recognition as sr_lib
    SR_OK = True
except ImportError:
    SR_OK = False
    print("[WARN] SpeechRecognition not installed: pip install SpeechRecognition")

# ── Speaker verification (pure numpy, no extra deps) ──────────
RESEMBLYZER_OK = True   # always available — uses built-in numpy MFCC

# ── pyautogui ────────────────────────────────────────────────
try:
    import pyautogui
    pyautogui.FAILSAFE = False
    PYAUTOGUI_OK = True
except ImportError:
    PYAUTOGUI_OK = False

# ── pycaw (Windows volume) ───────────────────────────────────
VOLUME_CTRL = None
try:
    from ctypes import cast, POINTER
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    devices     = AudioUtilities.GetSpeakers()
    interface   = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    VOLUME_CTRL = cast(interface, POINTER(IAudioEndpointVolume))
except Exception:
    pass

# ─────────────────────────────────────────────────────────────
BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "jarvis_config.json")
MODEL_DIR   = os.path.join(BASE_DIR, "vosk-model")
# Small model only used for wake word detection — saves ~1.4GB RAM
# Commands use Google STT so model accuracy doesn't matter here
MODEL_URL   = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"

SAMPLE_RATE   = 16000
CHANNELS      = 1
WAKE_WORDS    = ["hey jarvis", "jarvis", "hey travis", "hey davis", "hey service", "hey garcia", "hey harvest", "hey charles"]
SILENCE_SEC   = 1.8    # seconds of silence before ending command recording
MAX_CMD_SEC   = 12     # max seconds to record a command
VOICE_PROFILE  = os.path.join(BASE_DIR, "voice_profile.npy")
VOICE_THRESHOLD = 0.72  # 0.0-1.0, higher = stricter (0.72 is a good balance)


# ═══════════════════════════════════════════════════════════════
#  CONFIG
# ═══════════════════════════════════════════════════════════════

def load_config():
    # Always resolve config relative to THIS file, not the caller's CWD
    global CONFIG_FILE
    CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_config.json")
    print(f"[CONFIG] Reading from: {CONFIG_FILE}")

    defaults = {
        "groq_api_key": "",
        "elevenlabs_api_key": "",
        "voice_engine": "pyttsx3",        # "pyttsx3" or "elevenlabs"
        "elevenlabs_voice_id": "21m00Tcm4TlvDq8ikWAM",  # Rachel
        "wake_sensitivity": 0.5,
        "tts_rate": 175,
        "tts_volume": 0.9,
        "jarvis_name": "Jarvis",
        "user_name": "Sir",
        "personality": (
            "You are JARVIS from Iron Man. Respond concisely, formally, address user as Sir. "
            "CRITICAL RULES FOR ACTIONS — follow exactly:\n"
            "1. WhatsApp message: ACTION:{\"type\":\"whatsapp_message\",\"contact\":\"CONTACT_NAME\",\"message\":\"MESSAGE_TEXT\"}\n"
            "   Use this when user says 'whatsapp X', 'message X', 'text X', 'send whatsapp to X'. NEVER use open_app for this.\n"
            "2. WhatsApp call: ACTION:{\"type\":\"whatsapp_call\",\"contact\":\"CONTACT_NAME\"}\n"
            "   Use this when user says 'call X on whatsapp', 'whatsapp call X'. NEVER use open_app for this.\n"
            "3. Email: ACTION:{\"type\":\"send_email\",\"to\":\"NAME_OR_EMAIL\",\"subject\":\"SUBJECT\",\"body\":\"BODY\"}\n"
            "   Use this when user says 'send email', 'email X'. NEVER use open_app for this.\n"
            "4. Open app: ACTION:{\"type\":\"open_app\",\"app\":\"APP_NAME\"} — only for opening apps, NOT for messaging.\n"
            "5. Web search: ACTION:{\"type\":\"web_search\",\"query\":\"QUERY\"}\n"
            "6. Volume: ACTION:{\"type\":\"set_volume\",\"level\":50}\n"
            "7. Screenshot: ACTION:{\"type\":\"screenshot\"}\n"
            "8. Lock: ACTION:{\"type\":\"lock\"}\n"
            "9. Minimize: ACTION:{\"type\":\"minimize_all\"}\n"
            "No markdown. No bullet points. Short spoken replies only."
        ),
    }
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, encoding="utf-8") as f:
            saved = json.load(f)
        # Strip comment keys (start with _)
        saved = {k: v for k, v in saved.items() if not k.startswith("_")}
        defaults.update(saved)
        key = defaults.get("groq_api_key", "")
        if key and key != "YOUR_API_KEY_HERE":
            print(f"[CONFIG] API key loaded: {key[:12]}...{key[-4:]}")
        else:
            print("[CONFIG] WARNING: groq_api_key is missing or placeholder in jarvis_config.json")
    else:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(defaults, f, indent=2)
        print(f"[CONFIG] Created new config at: {CONFIG_FILE}")
        print("[CONFIG] Open that file and add your Groq API key")
    return defaults


# ═══════════════════════════════════════════════════════════════
#  MODEL DOWNLOADER
# ═══════════════════════════════════════════════════════════════

def ensure_vosk_model():
    """Download and extract Vosk small English model if not present."""
    if os.path.isdir(MODEL_DIR):
        # If folder is empty or too small (incomplete download), delete and retry
        size_bytes = sum(
            os.path.getsize(os.path.join(dp, f))
            for dp, dn, fns in os.walk(MODEL_DIR) for f in fns
        )
        if size_bytes < 10_000_000:  # less than 10 MB = broken
            print(f"[INFO] vosk-model folder is incomplete ({size_bytes//1024} KB), re-downloading...")
            import shutil; shutil.rmtree(MODEL_DIR)
        else:
            return True
    print("[INFO] Vosk model not found. Downloading (~50 MB)...")
    zip_path = os.path.join(BASE_DIR, "vosk-model.zip")
    try:
        def _progress(count, block, total):
            pct = int(count * block * 100 / total)
            print(f"\r  Downloading... {pct}%", end="", flush=True)
        urllib.request.urlretrieve(MODEL_URL, zip_path, reporthook=_progress)
        print()
        print("[INFO] Extracting model...")
        with zipfile.ZipFile(zip_path, "r") as z:
            z.extractall(BASE_DIR)
        os.remove(zip_path)
        # Rename extracted folder to "vosk-model"
        for item in os.listdir(BASE_DIR):
            full = os.path.join(BASE_DIR, item)
            if os.path.isdir(full) and item.startswith("vosk-model-") and item != "vosk-model":
                os.rename(full, MODEL_DIR)
                break
        print(f"[INFO] Model ready at {MODEL_DIR}")
        return True
    except Exception as e:
        print(f"[ERROR] Model download failed: {e}")
        print(f"  Download manually from: {MODEL_URL}")
        print(f"  Extract to: {MODEL_DIR}")
        return False


# ═══════════════════════════════════════════════════════════════
#  SPEAKER  (TTS)
# ═══════════════════════════════════════════════════════════════

class Speaker:
    """
    Thread-safe speaker. pyttsx3 must run on its own dedicated thread —
    calling it from a background thread (like Jarvis run loop) silently fails on Windows.
    We solve this with a queue: any thread puts text in, the speech thread consumes it.
    speak() blocks until the phrase is fully spoken.
    """
    def __init__(self, config: dict):
        self.config      = config
        self.engine      = config.get("voice_engine", "pyttsx3")
        self._q          = queue.Queue()   # (text, done_event) tuples
        self._voice_id   = None

        if self.engine == "pyttsx3" and PYTTSX3_OK:
            # Find preferred voice id once
            tmp = pyttsx3.init()
            for v in tmp.getProperty("voices"):
                if any(x in v.name.lower() for x in ["david", "mark", "james", "male"]):
                    self._voice_id = v.id
                    break
            tmp.stop()
            del tmp
            # Start dedicated speech thread
            t = threading.Thread(target=self._speech_worker, daemon=True)
            t.start()

    def _speech_worker(self):
        """Runs on its own thread. Owns the pyttsx3 engine exclusively."""
        engine = pyttsx3.init()
        engine.setProperty("rate",   self.config.get("tts_rate", 175))
        engine.setProperty("volume", self.config.get("tts_volume", 0.9))
        if self._voice_id:
            engine.setProperty("voice", self._voice_id)

        while True:
            item = self._q.get()
            if item is None:
                break   # shutdown signal
            text, done_event = item
            try:
                engine.say(text)
                engine.runAndWait()
            except Exception as e:
                print(f"[TTS] Error: {e}")
            finally:
                done_event.set()   # unblock caller

    def speak(self, text: str):
        """Speak text. Blocks until fully spoken."""
        print(f"[JARVIS] {text}")
        if self.engine == "elevenlabs":
            self._speak_elevenlabs(text)
        elif PYTTSX3_OK:
            done = threading.Event()
            self._q.put((text, done))
            done.wait()   # block until speech thread finishes this phrase
        else:
            print("[WARN] No TTS engine available")

    def _speak_elevenlabs(self, text: str):
        try:
            import requests
            api_key  = self.config.get("elevenlabs_api_key", "")
            voice_id = self.config.get("elevenlabs_voice_id", "21m00Tcm4TlvDq8ikWAM")
            if not api_key:
                print("[WARN] ElevenLabs API key not set, falling back to pyttsx3")
                self.engine = "pyttsx3"
                self.speak(text)
                self.engine = "elevenlabs"
                return
            url  = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream"
            hdrs = {"xi-api-key": api_key, "Content-Type": "application/json"}
            body = {"text": text, "model_id": "eleven_monolingual_v1",
                    "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}}
            r = requests.post(url, headers=hdrs, json=body, timeout=10)
            if r.status_code == 200:
                tmp = tempfile.NamedTemporaryFile(suffix=".mp3", delete=False)
                tmp.write(r.content); tmp.close()
                os.startfile(tmp.name)
                time.sleep(len(text) * 0.065)  # rough duration estimate
                os.unlink(tmp.name)
            else:
                print(f"[WARN] ElevenLabs error {r.status_code}, falling back")
                if self._tts:
                    self._tts.say(text); self._tts.runAndWait()
        except Exception as e:
            print(f"[WARN] ElevenLabs failed: {e}")


# ═══════════════════════════════════════════════════════════════
#  ACTION EXECUTOR
# ═══════════════════════════════════════════════════════════════

class ActionExecutor:
    """Parses ACTION:{...} blocks from AI response and executes them."""

    APPS = {
        # Microsoft Office
        "notepad":          "notepad.exe",
        "word":             "winword.exe",
        "excel":            "excel.exe",
        "powerpoint":       "powerpnt.exe",
        "outlook":          "outlook.exe",
        "microsoft outlook":"outlook.exe",
        "teams":            "ms-teams:",
        "microsoft teams":  "ms-teams:",
        "onenote":          "onenote.exe",
        "access":           "msaccess.exe",
        # Browsers
        "chrome":           "chrome.exe",
        "google chrome":    "chrome.exe",
        "firefox":          "firefox.exe",
        "edge":             "msedge.exe",
        "microsoft edge":   "msedge.exe",
        "brave":            "brave.exe",
        "opera":            "opera.exe",
        # System tools
        "calculator":       "calc.exe",
        "paint":            "mspaint.exe",
        "task manager":     "taskmgr.exe",
        "file explorer":    "explorer.exe",
        "explorer":         "explorer.exe",
        "settings":         "ms-settings:",
        "windows settings": "ms-settings:",
        "control panel":    "control.exe",
        "cmd":              "cmd.exe",
        "command prompt":   "cmd.exe",
        "terminal":         "wt.exe",
        "powershell":       "powershell.exe",
        "snipping tool":    "snippingtool.exe",
        "camera":           "microsoft.windows.camera:",
        "clock":            "ms-clock:",
        "calendar":         "outlookcal:",
        "mail":             "outlookmail:",
        "maps":             "bingmaps:",
        "store":            "ms-windows-store:",
        "paint 3d":         "ms-paint:",
        # Dev tools
        "vs code":          "code.exe",
        "visual studio code":"code.exe",
        "visual studio":    "devenv.exe",
        "git bash":         "git-bash.exe",
        "postman":          "postman.exe",
        # Media & comms
        "spotify":          "spotify.exe",
        "discord":          "discord.exe",
        "slack":            "slack.exe",
        "zoom":             "zoom.exe",
        "vlc":              "vlc.exe",
        "whatsapp":         "whatsapp.exe",
        "telegram":         "telegram.exe",
        # Utilities
        "notepad++":        "notepad++.exe",
        "7zip":             "7zfm.exe",
        "winrar":           "winrar.exe",
        "steam":            "steam.exe",
        "obs":              "obs64.exe",
        "obs studio":       "obs64.exe",
        "task scheduler":   "taskschd.msc",
        "registry editor":  "regedit.exe",
        "device manager":   "devmgmt.msc",
    }

    def execute_from_response(self, response_text: str) -> list:
        """Extract and execute all ACTION:{...} blocks from AI response text."""
        actions_taken = []
        pattern = r'ACTION:\s*(\{[^}]*\})'
        matches = re.findall(pattern, response_text, re.DOTALL)
        print(f"[ACTION] Found {len(matches)} action(s) in response")
        for raw in matches:
            print(f"[ACTION] Raw JSON: {raw}")
            try:
                action = json.loads(raw)
                result = self._dispatch(action)
                print(f"[ACTION] Result: {result}")
                actions_taken.append(result)
            except json.JSONDecodeError as e:
                print(f"[WARN] Invalid action JSON '{raw}': {e}")
        return actions_taken

    def _dispatch(self, action: dict):
        t = action.get("type", "")
        print(f"[ACTION] {t}: {action}")

        if t == "open_app":
            return self._open_app(action.get("app", ""))
        elif t == "web_search":
            query = action.get("query", "")
            webbrowser.open(f"https://www.google.com/search?q={urllib.parse.quote(query)}")
            return f"Searched: {query}"
        elif t == "open_url":
            webbrowser.open(action.get("url", ""))
            return f"Opened URL"
        elif t == "set_volume":
            return self._set_volume(int(action.get("level", 50)))
        elif t == "type_text":
            if PYAUTOGUI_OK:
                time.sleep(0.3)
                pyautogui.write(action.get("text", ""), interval=0.04)
            return "Typed text"
        elif t == "hotkey":
            if PYAUTOGUI_OK:
                keys = action.get("keys", "").split("+")
                pyautogui.hotkey(*keys)
            return f"Hotkey: {action.get('keys')}"
        elif t == "screenshot":
            if PYAUTOGUI_OK:
                pyautogui.hotkey("win", "shift", "s")
            return "Screenshot taken"
        elif t == "shutdown":
            os.system("shutdown /s /t 30")
            return "Shutdown scheduled"
        elif t == "restart":
            os.system("shutdown /r /t 30")
            return "Restart scheduled"
        elif t == "sleep":
            os.system("rundll32.exe powrprof.dll,SetSuspendState 0,1,0")
            return "Sleeping"
        elif t == "lock":
            # Lock screen, then greet on return in background thread
            threading.Thread(target=self._lock_and_greet, daemon=True).start()
            return "Locking screen"
        elif t == "close_window":
            if PYAUTOGUI_OK: pyautogui.hotkey("alt", "f4")
            return "Closed window"
        elif t == "minimize_all":
            if PYAUTOGUI_OK: pyautogui.hotkey("win", "d")
            return "Minimized all"
        elif t == "maximize_all":
            return self._maximize_all_windows()
        elif t == "set_brightness":
            return self._set_brightness(int(action.get("level", 50)))
        elif t == "increase_brightness":
            return self._adjust_brightness(+20)
        elif t == "decrease_brightness":
            return self._adjust_brightness(-20)
        elif t == "whatsapp_message":
            return self._whatsapp_message(action.get("contact", ""), action.get("message", ""))
        elif t == "whatsapp_call":
            return self._whatsapp_call(action.get("contact", ""))
        elif t == "send_email":
            return self._send_email(action.get("to", ""), action.get("subject", ""), action.get("body", ""))
        else:
            return f"Unknown action: {t}"

    # Common Vosk mishearing corrections
    MISHEARINGS = {
        "out look":        "outlook",
        "out-look":        "outlook",
        "all look":        "outlook",
        "outlooks":        "outlook",
        "microsoftoutlook":"outlook",
        "micro soft":      "microsoft",
        "you tube":        "youtube",
        "face book":       "facebook",
        "what s app":      "whatsapp",
        "what zap":        "whatsapp",
        "disc cord":       "discord",
        "dis cord":        "discord",
        "spot if i":       "spotify",
        "spot a fi":       "spotify",
        "tele gram":       "telegram",
        "one note":        "onenote",
        "power point":     "powerpoint",
        "power shell":     "powershell",
        "note pad":        "notepad",
        "v s code":        "vs code",
        "vs cord":         "vs code",
        "file explorer":   "explorer",
        "chrome browser":  "chrome",
        "google chrome":   "chrome",
    }

    def _open_app(self, app_name: str):
        app_lower = app_name.lower().strip()

        # Fix common Vosk mishearings first
        for wrong, right in self.MISHEARINGS.items():
            app_lower = app_lower.replace(wrong, right)
        app_lower = app_lower.strip()

        # Exact match
        exe = self.APPS.get(app_lower)

        # Fuzzy match — key contained in spoken name or vice versa
        if not exe:
            for key, val in self.APPS.items():
                if key in app_lower or app_lower in key:
                    exe = val
                    break

        # Token match — all words of the key appear in the spoken name
        if not exe:
            for key, val in self.APPS.items():
                key_words = key.split()
                if all(w in app_lower for w in key_words):
                    exe = val
                    break

        if exe:
            try:
                # UWP / ms-protocol (ms-settings:, outlookcal:, etc.)
                if ":" in exe and not exe.endswith(".exe") and not exe.endswith(".msc"):
                    os.startfile(exe)
                    return f"Opened {app_name}"
                elif exe.endswith(".msc"):
                    subprocess.Popen(["mmc", exe], shell=False)
                    return f"Opened {app_name}"
                else:
                    # Search install dirs + registry (never use shell=True for .exe)
                    launched = self._launch_exe(exe)
                    if launched:
                        return f"Opened {app_name}"
                    # Last resort: os.startfile lets Windows find it
                    try:
                        os.startfile(exe)
                        return f"Opened {app_name}"
                    except Exception:
                        return f"Could not find {exe}. Is it installed?"
            except Exception as e:
                return f"Failed to open {app_name}: {e}"
        else:
            # Last resort — shell open by name
            try:
                subprocess.Popen(app_name, shell=True)
                return f"Attempting to open {app_name}"
            except Exception as e:
                return f"Could not find {app_name}: {e}"

    def _launch_exe(self, exe: str) -> bool:
        """
        Try to launch an exe.
        Order: full path > registry > PATH > glob install dirs.
        Registry is checked first because Office/Outlook always registers there.
        """
        import shutil, glob

        # 1. Already a full absolute path
        if os.path.isabs(exe) and os.path.exists(exe):
            subprocess.Popen([exe])
            return True

        # 2. Windows registry App Paths — most reliable for Office apps
        try:
            import winreg
            key_path = "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\" + exe
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    with winreg.OpenKey(hive, key_path) as k:
                        full_path, _ = winreg.QueryValueEx(k, "")
                        if full_path and os.path.exists(full_path):
                            subprocess.Popen([full_path])
                            print(f"[APP] Registry: {full_path}")
                            return True
                except FileNotFoundError:
                    continue
        except Exception as e:
            print(f"[APP] Registry search failed: {e}")

        # 3. On system PATH
        if shutil.which(exe):
            subprocess.Popen([shutil.which(exe)])
            return True

        # 4. Glob common install dirs
        search_roots = [
            os.environ.get("ProgramFiles",      "C:\\Program Files"),
            os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)"),
            os.environ.get("LOCALAPPDATA",       ""),
            os.environ.get("APPDATA",            ""),
        ]
        for root in search_roots:
            if not root or not os.path.isdir(root):
                continue
            matches = glob.glob(os.path.join(root, "**", exe), recursive=True)
            if matches:
                subprocess.Popen([matches[0]])
                print(f"[APP] Found: {matches[0]}")
                return True

        return False

    def _lock_and_greet(self):
        """Lock the screen, detect when user logs back in, play welcome message."""
        import ctypes
        import datetime

        # Lock the workstation
        ctypes.windll.user32.LockWorkStation()

        # Poll until the screen is unlocked (desktop becomes interactive again)
        # We detect unlock by checking if the screen saver / lock is active
        time.sleep(3)  # give Windows time to actually lock
        while True:
            time.sleep(2)
            try:
                # GetForegroundWindow returns 0 or lock screen hwnd when locked
                # When unlocked a real window gets focus
                hwnd = ctypes.windll.user32.GetForegroundWindow()
                # Check if workstation is locked via OpenInputDesktop
                hdesk = ctypes.windll.user32.OpenInputDesktop(0, False, 0x0100)
                if hdesk:
                    ctypes.windll.user32.CloseDesktop(hdesk)
                    break  # desktop is accessible = unlocked
            except Exception:
                break

        # Small delay so desktop fully loads
        time.sleep(1.5)

        # Greet based on time of day
        hour = datetime.datetime.now().hour
        if hour < 12:   period = "morning"
        elif hour < 17: period = "afternoon"
        else:           period = "evening"

        # Speak welcome back — find speaker via JarvisCore instance
        # We use a fresh pyttsx3 call to avoid threading issues
        try:
            import pyttsx3
            engine = pyttsx3.init()
            engine.setProperty("rate",   175)
            engine.setProperty("volume", 0.95)
            engine.say(f"Welcome back, Sir. Good {period}. All systems nominal.")
            engine.runAndWait()
        except Exception as e:
            print(f"[JARVIS] Welcome back TTS failed: {e}")

    def _get_contact_number(self, name: str):
        """Look up a contact's phone number from jarvis_config.json."""
        cfg      = load_config()
        contacts = cfg.get("contacts", {})
        name_lower = name.lower().strip()
        if name_lower in contacts:
            return contacts[name_lower]
        for key, number in contacts.items():
            if name_lower in key or key in name_lower:
                return number
        return None

    def _whatsapp_message(self, contact: str, message: str) -> str:
        """Open WhatsApp Web with a pre-filled message. User presses Enter to send."""
        number = self._get_contact_number(contact)
        if not number:
            return f"Contact '{contact}' not found. Add them to jarvis_config.json under contacts."
        clean = number.replace("+", "").replace(" ", "").replace("-", "")
        url   = f"https://wa.me/{clean}?text={urllib.parse.quote(message)}"
        webbrowser.open(url)
        return f"WhatsApp message to {contact} is ready Sir, press Enter to send"

    def _whatsapp_call(self, contact: str) -> str:
        """Open WhatsApp Web chat for a contact so user can click call."""
        number = self._get_contact_number(contact)
        if not number:
            return f"Contact '{contact}' not found. Add them to jarvis_config.json under contacts."
        clean = number.replace("+", "").replace(" ", "").replace("-", "")
        url   = f"https://wa.me/{clean}"
        webbrowser.open(url)
        return f"Opening WhatsApp for {contact} Sir, click the call button to connect"

    def _send_email(self, to: str, subject: str, body: str) -> str:
        """Open default email client with pre-filled fields via mailto: protocol."""
        # If 'to' looks like a name, check contacts for an email
        if "@" not in to:
            cfg      = load_config()
            contacts = cfg.get("contacts", {})
            to_lower = to.lower().strip()
            for key, val in contacts.items():
                if to_lower in key or key in to_lower:
                    if "@" in str(val):
                        to = val
                    break
        url = (f"mailto:{to}"
               f"?subject={urllib.parse.quote(subject)}"
               f"&body={urllib.parse.quote(body)}")
        webbrowser.open(url)
        return f"Email to {to} is ready Sir, review and click Send"

    def _set_brightness(self, level: int):
        """Set screen brightness 0-100 using WMI (built-in Windows, no install needed)."""
        level = max(0, min(100, level))
        try:
            import wmi
            c = wmi.WMI(namespace="wmi")
            methods = c.WmiMonitorBrightnessMethods()[0]
            methods.WmiSetBrightness(level, 0)
            return f"Brightness set to {level}%"
        except ImportError:
            # Fallback: PowerShell method (works without wmi package)
            try:
                ps = (
                    f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods)"
                    f".WmiSetBrightness(1,{level})"
                )
                subprocess.run(["powershell", "-Command", ps],
                               capture_output=True, timeout=5)
                return f"Brightness set to {level}%"
            except Exception as e:
                return f"Brightness change failed: {e}"
        except Exception as e:
            return f"Brightness change failed: {e}"

    def _adjust_brightness(self, delta: int):
        """Increase or decrease brightness by delta amount."""
        try:
            import wmi
            c       = wmi.WMI(namespace="wmi")
            current = c.WmiMonitorBrightness()[0].CurrentBrightness
            return self._set_brightness(current + delta)
        except Exception:
            # Fallback: PowerShell get + set
            try:
                get_ps  = "(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightness).CurrentBrightness"
                result  = subprocess.run(["powershell", "-Command", get_ps],
                                          capture_output=True, text=True, timeout=5)
                current = int(result.stdout.strip())
                return self._set_brightness(current + delta)
            except Exception as e:
                return f"Brightness adjust failed: {e}"

    def _maximize_all_windows(self):
        """Maximize every visible window using Windows API."""
        try:
            import ctypes
            import ctypes.wintypes as wintypes

            SW_MAXIMIZE = 3
            SW_RESTORE  = 9

            user32 = ctypes.windll.user32

            def enum_callback(hwnd, _):
                if user32.IsWindowVisible(hwnd) and user32.IsWindow(hwnd):
                    # Skip taskbar, desktop, tray
                    length = user32.GetWindowTextLengthW(hwnd)
                    if length > 0:
                        buf = ctypes.create_unicode_buffer(length + 1)
                        user32.GetWindowTextW(hwnd, buf, length + 1)
                        title = buf.value
                        if title and title not in ("Program Manager", ""):
                            user32.ShowWindow(hwnd, SW_RESTORE)
                            user32.ShowWindow(hwnd, SW_MAXIMIZE)
                return True

            WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
            user32.EnumWindows(WNDENUMPROC(enum_callback), 0)
            return "All windows maximized"
        except Exception as e:
            # Fallback: Win+Shift+M restores minimized at least
            if PYAUTOGUI_OK:
                pyautogui.hotkey("win", "shift", "m")
            return f"Restored windows (full maximize unavailable: {e})"

    def _set_volume(self, level: int):
        level = max(0, min(100, level))
        if VOLUME_CTRL:
            VOLUME_CTRL.SetMasterVolumeLevelScalar(level / 100, None)
            return f"Volume set to {level}%"
        elif PYAUTOGUI_OK:
            # Approximate with key presses
            current = 50
            diff    = level - current
            key     = "volumeup" if diff > 0 else "volumedown"
            for _ in range(abs(diff) // 2):
                pyautogui.press(key)
            return f"Volume adjusted"
        return "Volume control unavailable"


# Import urllib.parse for web_search
import urllib.parse


# ═══════════════════════════════════════════════════════════════
#  AI BRAIN
# ═══════════════════════════════════════════════════════════════

class AIBrain:
    def __init__(self, config: dict):
        self.config      = config
        self.max_history = 10
        api_key = config.get("groq_api_key", "")
        if not api_key:
            print("[WARN] No Groq API key in jarvis_config.json")
        self._client  = None
        self._history = []
        self._system  = ""
        if GROQ_OK and api_key:
            try:
                self._client  = Groq(api_key=api_key)
                self._system  = config.get("personality", "You are Jarvis.")
                self._history = []
                print("[AI] Groq ready")
            except Exception as e:
                print(f"[ERROR] Groq init failed: {e}")

    def think(self, user_input: str) -> str:
        if not self._client:
            print("[ERROR] No Groq client — check groq_api_key in jarvis_config.json")
            return "I'm sorry Sir, my AI core is offline. Please check the Groq API key in jarvis_config.json."

        print(f"[AI] Sending to Groq: '{user_input}'")
        try:
            self._history.append({"role": "user", "content": user_input})
            response = self._client.chat.completions.create(
                model    = "llama-3.3-70b-versatile",
                messages = [{"role": "system", "content": self._system}] + self._history,
                max_tokens = 200,
            )
            reply = response.choices[0].message.content
            self._history.append({"role": "assistant", "content": reply})
            if len(self._history) > 6:
                self._history = self._history[-6:]  # keep last 3 turns only
            print(f"[AI] Groq response:\n{reply}")
            return reply
        except Exception as e:
            print(f"[ERROR] AI brain error: {type(e).__name__}: {e}")
            if "API_KEY_INVALID" in str(e) or "401" in str(e):
                return "Authentication failed Sir, please check the Groq API key."
            elif "quota" in str(e).lower():
                return "I have hit my request quota Sir, please wait a moment."
            return f"I encountered an error Sir. {str(e)[:100]}"

    def reset_context(self):
        self._history = []


# ═══════════════════════════════════════════════════════════════
#  SPEECH RECOGNIZER
# ═══════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════
#  SPEAKER VERIFIER  (pure numpy MFCC — no extra dependencies)
# ═══════════════════════════════════════════════════════════════

class SpeakerVerifier:
    """
    Voice verification using MFCC features + cosine similarity.
    Pure numpy implementation — no C++ compiler or extra packages needed.
    """

    N_MFCC     = 40     # number of MFCC coefficients
    N_FFT      = 512
    HOP        = 160    # 10ms hop at 16kHz
    N_MELS     = 64

    def __init__(self):
        self.profile  = None
        self._enabled = False
        if os.path.exists(VOICE_PROFILE):
            self.profile  = np.load(VOICE_PROFILE)
            self._enabled = True
            print("[VOICE] Voice profile loaded — speaker verification ACTIVE")
        else:
            print("[VOICE] No voice profile — run enroll_voice.py to enable verification")

    @property
    def enabled(self):
        return self._enabled and self.profile is not None

    # ── MFCC helpers ───────────────────────────────────────────

    def _preemphasis(self, sig, coef=0.97):
        return np.append(sig[0], sig[1:] - coef * sig[:-1])

    def _mel_filterbank(self, sr, n_fft, n_mels, fmin=80, fmax=7600):
        """Build mel filterbank matrix."""
        def hz2mel(h): return 2595 * np.log10(1 + h / 700)
        def mel2hz(m): return 700 * (10 ** (m / 2595) - 1)
        mel_pts = np.linspace(hz2mel(fmin), hz2mel(fmax), n_mels + 2)
        hz_pts  = mel2hz(mel_pts)
        bins    = np.floor((n_fft + 1) * hz_pts / sr).astype(int)
        fb      = np.zeros((n_mels, n_fft // 2 + 1))
        for m in range(1, n_mels + 1):
            for k in range(bins[m-1], bins[m]):
                fb[m-1, k] = (k - bins[m-1]) / (bins[m] - bins[m-1] + 1e-9)
            for k in range(bins[m], bins[m+1]):
                fb[m-1, k] = (bins[m+1] - k) / (bins[m+1] - bins[m] + 1e-9)
        return fb

    def _extract_mfcc(self, audio_bytes: bytes, sr: int = 16000) -> np.ndarray:
        """Extract MFCC feature vector from raw int16 audio bytes."""
        sig = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        if len(sig) < self.N_FFT:
            return None
        sig = self._preemphasis(sig)

        # Frame the signal
        frames = []
        window = np.hamming(self.N_FFT)
        for i in range(0, len(sig) - self.N_FFT, self.HOP):
            frames.append(sig[i:i+self.N_FFT] * window)
        if not frames:
            return None
        frames = np.array(frames)

        # Power spectrum
        mag   = np.abs(np.fft.rfft(frames, n=self.N_FFT))
        power = (mag ** 2) / self.N_FFT

        # Mel filterbank
        fb      = self._mel_filterbank(sr, self.N_FFT, self.N_MELS)
        mel_pow = np.dot(power, fb.T)
        mel_pow = np.where(mel_pow == 0, np.finfo(float).eps, mel_pow)
        log_mel = np.log(mel_pow)

        # DCT to get MFCCs
        n_mels  = log_mel.shape[1]
        dct_mat = np.array([
            np.cos(np.pi * k * (2 * np.arange(n_mels) + 1) / (2 * n_mels))
            for k in range(self.N_MFCC)
        ])
        mfcc = np.dot(log_mel, dct_mat.T)  # (frames, N_MFCC)

        # Delta features
        def delta(m):
            d = np.zeros_like(m)
            for t in range(1, len(m)-1):
                d[t] = (m[t+1] - m[t-1]) / 2
            return d

        d1 = delta(mfcc)
        d2 = delta(d1)
        feat = np.concatenate([mfcc, d1, d2], axis=1)  # (frames, N_MFCC*3)

        # Summarise across time: mean + std
        vec = np.concatenate([feat.mean(axis=0), feat.std(axis=0)])
        norm = np.linalg.norm(vec)
        return vec / (norm + 1e-9)

    def embed(self, audio_bytes: bytes, sr: int = 16000):
        return self._extract_mfcc(audio_bytes, sr)

    def verify(self, audio_bytes: bytes, sample_rate: int = 16000) -> bool:
        """Returns True if voice matches enrolled profile."""
        if not self.enabled:
            return True
        try:
            emb = self._extract_mfcc(audio_bytes, sample_rate)
            if emb is None:
                return True  # too short to verify — allow
            similarity = float(np.dot(emb, self.profile) /
                               (np.linalg.norm(emb) * np.linalg.norm(self.profile) + 1e-9))
            print(f"[VOICE] Similarity: {similarity:.3f} (threshold: {VOICE_THRESHOLD})")
            if similarity >= VOICE_THRESHOLD:
                print("[VOICE] ✅ Owner confirmed")
                return True
            else:
                print(f"[VOICE] ❌ Unknown voice rejected")
                return False
        except Exception as e:
            print(f"[VOICE] Verification error: {e} — allowing")
            return True


class SpeechRecognizer:
    """
    Two-phase recognizer:
    Phase 1 — WakeWord: always listening, ultra-lightweight Vosk stream
    Phase 2 — Command:  records until silence, returns full transcript
    """

    def __init__(self):
        if not VOSK_OK:
            raise RuntimeError("vosk not installed. Run: pip install vosk")
        if not ensure_vosk_model():
            raise RuntimeError("Vosk model unavailable. Check download instructions.")

        print("[STT] Loading Vosk wake-word model...")
        self.model         = Model(MODEL_DIR)
        self._audio_q      = queue.Queue(maxsize=50)  # cap queue size to limit RAM
        self._stream       = None
        print("[STT] Model loaded")

    # ── Audio callback ────────────────────────────────────────

    def _audio_callback(self, indata, frames, time_info, status):
        self._audio_q.put(bytes(indata))

    def _start_stream(self):
        # Find best input device (prefer non-virtual, non-loopback)
        device = self._get_input_device()
        print(f"[MIC] Using device: {device}")
        self._stream = sd.RawInputStream(
            samplerate = SAMPLE_RATE,
            channels   = CHANNELS,
            dtype      = "int16",
            blocksize  = 8000,   # larger block = fewer interruptions, smoother audio
            device     = device,
            callback   = self._audio_callback,
        )
        self._stream.start()

    def _get_input_device(self):
        """
        Return the best microphone device index.
        Priority: device named in config > Windows default > first real mic.
        """
        try:
            from jarvis_core import load_config
            cfg         = load_config()
            forced_idx  = cfg.get("mic_device_index", None)
            if forced_idx is not None:
                print(f"[MIC] Using forced device index {forced_idx} from config")
                return int(forced_idx)
        except Exception:
            pass

        try:
            devices    = sd.query_devices()
            default_in = sd.default.device[0]

            print("[MIC] Available input devices:")
            for i, d in enumerate(devices):
                if d["max_input_channels"] > 0:
                    marker = " <-- default" if i == default_in else ""
                    print(f"  [{i}] {d['name']}{marker}")

            # Prefer Windows default if it has inputs
            if isinstance(default_in, int) and default_in >= 0:
                d = devices[default_in]
                if d["max_input_channels"] > 0:
                    print(f"[MIC] Using default: [{default_in}] {d['name']}")
                    return default_in

            # Otherwise pick first real mic (skip loopback/virtual/monitor)
            skip = ("loopback", "virtual", "monitor", "stereo mix", "what u hear")
            for i, d in enumerate(devices):
                name = d["name"].lower()
                if d["max_input_channels"] > 0 and not any(s in name for s in skip):
                    print(f"[MIC] Fallback device: [{i}] {d['name']}")
                    return i
        except Exception as e:
            print(f"[MIC] Device query failed: {e}")
        return None

    def _stop_stream(self):
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        # Drain queue completely to free memory
        while not self._audio_q.empty():
            try: self._audio_q.get_nowait()
            except queue.Empty: break
        import gc; gc.collect()

    # ── Phase 1: Wake word detection ─────────────────────────

    def wait_for_wake_word(self, stop_event: threading.Event) -> bool:
        """Blocks until wake word detected or stop_event set. Returns True if wake word found."""
        rec = KaldiRecognizer(self.model, SAMPLE_RATE)
        rec.SetWords(False)
        self._start_stream()
        print("[JARVIS] Listening for wake word...")
        try:
            while not stop_event.is_set():
                try:
                    data = self._audio_q.get(timeout=0.5)
                except queue.Empty:
                    continue
                if rec.AcceptWaveform(data):
                    text = json.loads(rec.Result()).get("text", "").lower()
                    if text:
                        print(f"[HEARD] {text}")
                    if any(w in text for w in WAKE_WORDS):
                        return True
                else:
                    partial = json.loads(rec.PartialResult()).get("partial", "").lower()
                    if any(w in partial for w in WAKE_WORDS):
                        rec.Result()  # flush
                        return True
        finally:
            self._stop_stream()
        return False

    # ── Phase 2: Command recording ────────────────────────────

    def record_command(self) -> str:
        """Convenience wrapper — returns text only."""
        text, _ = self.record_command_with_audio()
        return text

    def record_command_with_audio(self):
        """
        Record command and return (transcript, raw_audio_bytes).
        raw_audio_bytes is used for speaker verification.
        """
        if SR_OK:
            return self._record_google_with_audio()
        else:
            text = self._record_vosk()
            return text, None

    def _record_google_with_audio(self):
        """
        Record audio using sounddevice then transcribe with Google STT.
        Returns (transcript, raw_audio_bytes) tuple.
        raw_audio_bytes passed to speaker verifier.
        Uses adaptive energy threshold — calibrates to ambient noise first.
        """
        import io, wave
        import numpy as np

        print("[JARVIS] Calibrating mic...")

        device_idx  = self._get_input_device()
        sample_rate = 16000
        blocksize   = 1024

        # ── Step 1: Measure ambient noise level for 0.5s ──
        ambient_samples = []
        try:
            with sd.RawInputStream(samplerate=sample_rate, channels=1,
                                   dtype="int16", blocksize=blocksize,
                                   device=device_idx) as stream:
                for _ in range(int(0.5 * sample_rate / blocksize)):
                    data, _ = stream.read(blocksize)
                    chunk   = np.frombuffer(bytes(data), dtype=np.int16)
                    ambient_samples.append(np.sqrt(np.mean(chunk.astype(np.float32) ** 2)))
        except Exception as e:
            print(f"[STT] Calibration error: {e}")
            return self._record_vosk()

        ambient_rms   = float(np.mean(ambient_samples))
        # Speech threshold = ambient + 40% headroom (so background noise doesn't trigger)
        energy_thresh = ambient_rms * 1.4 + 200
        print(f"[JARVIS] Listening... (ambient={ambient_rms:.0f}, threshold={energy_thresh:.0f})")

        # ── Step 2: Record until silence after speech ──
        chunks         = []
        speech_started = False
        silent_chunks  = 0
        silence_limit  = int(1.2 * sample_rate / blocksize)  # 1.2s of silence
        no_speech_limit = int(6.0 * sample_rate / blocksize)  # give up after 6s
        total_chunks   = 0

        try:
            with sd.RawInputStream(samplerate=sample_rate, channels=1,
                                   dtype="int16", blocksize=blocksize,
                                   device=device_idx) as stream:
                while total_chunks < int(MAX_CMD_SEC * sample_rate / blocksize):
                    data, _ = stream.read(blocksize)
                    chunk   = np.frombuffer(bytes(data), dtype=np.int16)
                    rms     = np.sqrt(np.mean(chunk.astype(np.float32) ** 2))
                    chunks.append(bytes(data))
                    total_chunks += 1

                    if rms > energy_thresh:
                        speech_started = True
                        silent_chunks  = 0
                    elif speech_started:
                        silent_chunks += 1
                        if silent_chunks >= silence_limit:
                            print("[STT] End of speech detected")
                            break
                    else:
                        # No speech yet — give up after 6s
                        if total_chunks >= no_speech_limit:
                            print("[STT] No speech detected, timing out")
                            return "", None

        except Exception as e:
            print(f"[STT] Recording error: {e}")
            return self._record_vosk(), None

        if not speech_started:
            return "", None

        # ── Step 3: Build WAV and send to Google ──
        audio_bytes = b"".join(chunks)
        wav_buf = io.BytesIO()
        with wave.open(wav_buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(audio_bytes)
        wav_buf.seek(0)

        print("[STT] Sending to Google...")
        try:
            recognizer = sr_lib.Recognizer()
            with sr_lib.AudioFile(wav_buf) as source:
                audio = recognizer.record(source)
            text = recognizer.recognize_google(audio)
            print(f"[STT] Google heard: '{text}'")
            return text, audio_bytes   # return audio for voice verification
        except sr_lib.UnknownValueError:
            print("[STT] Could not understand — speak more clearly")
            return "", audio_bytes
        except sr_lib.RequestError as e:
            print(f"[STT] Google unavailable ({e}), using Vosk")
            return self._record_vosk(), None
        except Exception as e:
            print(f"[STT] Error: {e}")
            return "", None

    def _record_vosk(self) -> str:
        """Vosk offline fallback for command recording."""
        rec           = KaldiRecognizer(self.model, SAMPLE_RATE)
        transcript    = []
        silence_start = None
        start_time    = time.time()

        self._start_stream()
        try:
            while True:
                if time.time() - start_time > MAX_CMD_SEC:
                    break
                try:
                    data = self._audio_q.get(timeout=0.3)
                except queue.Empty:
                    if silence_start and (time.time() - silence_start) > SILENCE_SEC:
                        break
                    continue

                if rec.AcceptWaveform(data):
                    result = json.loads(rec.Result()).get("text", "")
                    if result.strip():
                        transcript.append(result)
                        silence_start = None
                    else:
                        if silence_start is None:
                            silence_start = time.time()
                else:
                    partial = json.loads(rec.PartialResult()).get("partial", "")
                    if not partial.strip() and transcript:
                        if silence_start is None:
                            silence_start = time.time()
                    else:
                        silence_start = None

            final = json.loads(rec.FinalResult()).get("text", "")
            if final.strip():
                transcript.append(final)
        finally:
            self._stop_stream()

        result = " ".join(transcript).strip()
        print(f"[STT Vosk] '{result}'")
        return result


# ═══════════════════════════════════════════════════════════════
#  JARVIS CORE
# ═══════════════════════════════════════════════════════════════

class JarvisCore:

    def __init__(self):
        self.config   = load_config()
        self.speaker  = Speaker(self.config)
        self.brain    = AIBrain(self.config)
        self.actions  = ActionExecutor()
        self.recognizer = None   # init lazily (takes a second to load model)
        self.verifier   = SpeakerVerifier()

        self.running       = False
        self.paused        = False
        self.dictating     = False   # dictation mode flag
        self._stop         = threading.Event()

        # State for tray
        self.status   = "initializing"   # "ready", "listening", "thinking", "speaking"
        self.on_status_change = None      # callback for tray icon updates

    def _set_status(self, status: str):
        self.status = status
        if self.on_status_change:
            self.on_status_change(status)

    def _greet(self):
        name = self.config.get("user_name", "Sir")
        import datetime
        hour = datetime.datetime.now().hour
        if hour < 12:   period = "morning"
        elif hour < 17: period = "afternoon"
        else:           period = "evening"
        self.speaker.speak(
            f"Good {period}, {name}. All systems are online. "
            f"Say 'Hey Jarvis' to activate me."
        )

    def start(self):
        """Start Jarvis in a background thread."""
        self.running  = True
        self._stop.clear()
        t = threading.Thread(target=self._run_loop, daemon=True)
        t.start()
        return t

    def stop(self):
        self.running = False
        self._stop.set()

    def _run_loop(self):
        try:
            self.recognizer = SpeechRecognizer()
        except Exception as e:
            self._set_status("error")
            self.speaker.speak(f"Speech recognition unavailable: {e}")
            return

        self._set_status("ready")
        self._greet()

        while self.running and not self._stop.is_set():
            if self.paused:
                time.sleep(0.5)
                continue

            # ── Phase 1: Wait for wake word ────────────────
            self._set_status("ready")
            detected = self.recognizer.wait_for_wake_word(self._stop)
            if not detected or not self.running:
                break

            # ── Wake word heard ────────────────────────────
            print("[JARVIS] Wake word detected!")
            self._set_status("listening")
            self._play_activation_chime()

            # ── Phase 2: Record command + verify speaker ───
            command, audio_bytes = self.recognizer.record_command_with_audio()

            # ── Speaker verification ───────────────────────
            if self.verifier.enabled and audio_bytes:
                if not self.verifier.verify(audio_bytes):
                    print("[JARVIS] Unknown speaker — ignoring command")
                    self.speaker.speak("I don't recognize that voice, Sir.")
                    continue

            if not command:
                self.speaker.speak("I didn't catch that, Sir.")
                continue

            print(f"[COMMAND] '{command}'")
            self._set_status("thinking")

            # ── Phase 3: Intercept dictation toggle ───────
            if any(w in command.lower() for w in
                   ["start dictation", "dictation mode", "start typing",
                    "type for me", "hands free typing"]):
                self.dictating = True
                self.speaker.speak("Dictation mode on Sir. I will type everything you say. Say stop dictation to exit.")
                self._run_dictation()
                self.dictating = False
                self.speaker.speak("Dictation mode off Sir.")
                continue

            # ── Phase 3: Intercept messaging commands directly ─
            direct = self._intercept_messaging(command)
            if direct:
                self._set_status("speaking")
                self.speaker.speak(direct)
                continue

            # ── Phase 4: Pre-announce what Jarvis is about to do ──
            announcement = self._make_announcement(command)
            if announcement:
                self._set_status("speaking")
                self.speaker.speak(announcement)

            # ── Phase 5: AI thinks ─────────────────────────
            response = self.brain.think(command)

            # ── Phase 6: Speak AI response (skip if already announced) ──
            spoken = re.sub(r'ACTION:\s*\{[^}]*\}', '', response, flags=re.DOTALL).strip()
            self._set_status("speaking")
            if not announcement:
                self.speaker.speak(spoken if spoken else "On it, Sir.")

            # ── Phase 7: Execute actions ────────────────────
            self.actions.execute_from_response(response)

    def _make_announcement(self, command: str) -> str:
        """
        Generate an instant announcement before the AI responds,
        so the user knows what Jarvis is about to do.
        Returns announcement string, or empty string for general questions.
        """
        cmd = command.lower().strip()

        # App opening
        import re as _re
        m = _re.search(r'open\s+(.+)', cmd)
        if m:
            app = m.group(1).strip()
            return f"Opening {app}, Sir."

        # Web search
        if any(w in cmd for w in ["search for", "search", "google", "look up", "find"]):
            m = _re.search(r'(?:search for|search|google|look up|find)\s+(.+)', cmd)
            query = m.group(1) if m else command
            return f"Searching for {query}, Sir."

        # Volume
        m = _re.search(r'(?:set\s+)?volume\s+(?:to\s+)?(\d+)', cmd)
        if m:
            return f"Setting volume to {m.group(1)} percent, Sir."
        if "volume up" in cmd or "increase volume" in cmd:
            return "Increasing volume, Sir."
        if "volume down" in cmd or "decrease volume" in cmd:
            return "Decreasing volume, Sir."

        # Brightness
        m = _re.search(r'(?:set\s+)?brightness\s+(?:to\s+)?(\d+)', cmd)
        if m:
            return f"Setting brightness to {m.group(1)} percent, Sir."
        if "increase brightness" in cmd or "brightness up" in cmd:
            return "Increasing brightness, Sir."
        if "decrease brightness" in cmd or "brightness down" in cmd:
            return "Decreasing brightness, Sir."

        # Screenshot
        if "screenshot" in cmd:
            return "Taking a screenshot, Sir."

        # Lock
        if "lock" in cmd and "computer" in cmd or cmd.strip() == "lock":
            return "Locking your screen, Sir."

        # Shutdown / restart / sleep
        if "shut down" in cmd or "shutdown" in cmd:
            return "Initiating shutdown in 30 seconds, Sir."
        if "restart" in cmd or "reboot" in cmd:
            return "Restarting in 30 seconds, Sir."
        if "sleep" in cmd:
            return "Putting the system to sleep, Sir."

        # Minimize / maximize
        if "minimize" in cmd:
            return "Minimizing all windows, Sir."
        if "maximize" in cmd:
            return "Maximizing all windows, Sir."

        # Close window
        if "close" in cmd and "window" in cmd:
            return "Closing the window, Sir."

        # URL
        if "open" in cmd and ("http" in cmd or ".com" in cmd or ".in" in cmd):
            return "Opening that website, Sir."

        # General question — let AI handle it with no pre-announcement
        return ""

    def _run_dictation(self):
        """
        Dictation mode — continuously listens and types everything heard
        at the current cursor position using pyautogui.
        Exits when user says 'exit dictation', 'stop dictation', or 'end dictation'.
        """
        STOP_PHRASES = ["exit dictation", "stop dictation", "end dictation"]

        print("[DICTATION] Mode active — speak to type, say 'exit dictation' to stop")

        while self.running and self.dictating:
            # Record directly — no wake word needed in dictation mode
            text, _ = self.recognizer.record_command_with_audio()
            if not text:
                continue

            text_lower = text.lower().strip()
            print(f"[DICTATION] Heard: '{text}'")

            # Check for stop command — do NOT type it
            if any(phrase in text_lower for phrase in STOP_PHRASES):
                break

            # Ignore very short noise
            if len(text.strip()) < 2:
                continue

            # Apply punctuation substitutions
            text = self._apply_punctuation(text)

            # Type using clipboard paste — works with ALL characters including unicode
            if PYAUTOGUI_OK:
                try:
                    import subprocess
                    # Copy to clipboard via PowerShell (no extra packages needed)
                    ps_cmd = f'Set-Clipboard -Value "{text} "'
                    subprocess.run(
                        ["powershell", "-Command", ps_cmd],
                        capture_output=True, timeout=3
                    )
                    pyautogui.hotkey("ctrl", "v")
                except Exception:
                    # Fallback: write char by char (ASCII only but always works)
                    pyautogui.write(text + " ", interval=0.03)
            else:
                print(f"[DICTATION] Would type: '{text}'")

        print("[DICTATION] Mode ended")

    def _apply_punctuation(self, text: str) -> str:
        """Convert spoken punctuation words to actual punctuation marks."""
        replacements = {
            " comma":          ",",
            " full stop":      ".",
            " period":         ".",
            " question mark":  "?",
            " exclamation mark":"!",
            " exclamation":    "!",
            " colon":          ":",
            " semicolon":      ";",
            " dash":           " -",
            " hyphen":         "-",
            " open bracket":   "(",
            " close bracket":  ")",
            " new line":       "\n",
            " new paragraph":  "\n\n",
            " delete that":    "",   # handled separately below
        }
        result = text
        for spoken, symbol in replacements.items():
            result = result.replace(spoken, symbol)
        # Capitalise first letter
        if result:
            result = result[0].upper() + result[1:]
        return result

    def _intercept_messaging(self, command: str):
        """
        Directly handle WhatsApp/email commands without going through AI.
        Returns spoken response string if handled, None if not a messaging command.
        """
        cmd = command.lower().strip()

        import re as _re

        # ── WhatsApp call (check BEFORE message so "whatsapp call X" doesn't match message) ──
        wa_call_patterns = [
            r"call\s+(\w+)\s+on\s+whatsapp",
            r"whatsapp\s+call\s+(\w+)",
            r"video\s+call\s+(\w+)\s+on\s+whatsapp",
        ]
        for pat in wa_call_patterns:
            m = _re.search(pat, cmd)
            if m:
                contact = m.group(1)
                result  = self.actions._whatsapp_call(contact)
                if "not found" in result:
                    return f"I couldn't find {contact} in your contacts Sir."
                return f"Opening WhatsApp for {contact} Sir. Click the call button to connect."

        # ── WhatsApp message ──────────────────────────────
        # Strip trailing "on whatsapp" / "via whatsapp" first so patterns work
        # regardless of where "on whatsapp" appears
        cmd_stripped = _re.sub(r'\s+(?:on|via|through|using)\s+whatsapp\s*$', '', cmd).strip()

        # Now extract: contact name + message body
        # We try to find a known contact name anywhere in the command,
        # then treat everything else as the message.
        wa_trigger = any(w in cmd for w in ["whatsapp", "message", "text", "msg"])
        if wa_trigger:
            cfg      = load_config()
            contacts = cfg.get("contacts", {})

            # Try to find a contact name in the command
            found_contact = None
            found_number  = None
            for name, number in contacts.items():
                if name in cmd_stripped:
                    found_contact = name
                    found_number  = number
                    break

            if found_contact:
                # Extract message: everything after the contact name,
                # minus trigger words before it
                after = cmd_stripped[cmd_stripped.index(found_contact) + len(found_contact):].strip()
                # Remove leading filler words
                after = _re.sub(r'^(?:saying|say|that|message|msg|to|:)\s*', '', after).strip()

                if not after:
                    # No message text — just open the chat
                    result = self.actions._whatsapp_call(found_contact)
                    return f"Opening WhatsApp chat for {found_contact} Sir. What would you like to say?"

                result = self.actions._whatsapp_message(found_contact, after)
                if "not found" in result:
                    return f"I couldn't find {found_contact} in your contacts Sir."
                return f"WhatsApp message to {found_contact} is ready Sir. Press Enter to send."

            # Contact not found — check if user said a name we don't have
            # Pattern: "message/whatsapp/text <word> ..."
            m = _re.search(r'(?:whatsapp|message|text|msg)\s+(\w+)', cmd_stripped)
            if m:
                unknown = m.group(1)
                if unknown not in ("a", "an", "the", "me", "my", "to", "on", "in"):
                    return f"I couldn't find {unknown} in your contacts Sir. Please add them to jarvis_config.json."

        # ── Email ─────────────────────────────────────────
        # Patterns: "send email to X subject Y body Z"
        #           "email X saying Y"
        email_patterns = [
            r"send\s+(?:an?\s+)?email\s+to\s+(\w+)\s+subject\s+(.+?)\s+body\s+(.+)",
            r"email\s+(\w+)\s+subject\s+(.+?)\s+body\s+(.+)",
            r"send\s+(?:an?\s+)?email\s+to\s+(\w+)\s+saying\s+(.+)",
            r"email\s+(\w+)\s+saying\s+(.+)",
        ]
        for pat in email_patterns:
            m = _re.search(pat, cmd)
            if m:
                if m.lastindex == 3:
                    to, subject, body = m.group(1), m.group(2), m.group(3)
                else:
                    to      = m.group(1)
                    subject = "Message from Jarvis"
                    body    = m.group(2)
                result = self.actions._send_email(to, subject, body)
                return f"Email to {to} is ready Sir. Review and click send."

        return None  # not a messaging command — let AI handle it

    def _play_activation_chime(self):
        """Play a short Jarvis-style activation beep using numpy + sounddevice."""
        try:
            sr   = 44100
            dur  = 0.18
            t    = np.linspace(0, dur, int(sr * dur), endpoint=False)
            # Two-tone ascending chime
            wave = (0.3 * np.sin(2 * np.pi * 880 * t) +
                    0.3 * np.sin(2 * np.pi * 1320 * t))
            fade = np.linspace(1, 0, len(wave))
            wave = (wave * fade * 32767).astype(np.int16)
            sd.play(wave, sr, blocking=False)
        except Exception:
            pass   # chime is cosmetic, don't crash if audio fails
