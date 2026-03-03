"""
JARVIS Debug Tool — run this in a normal terminal (not pythonw) to see all output.

Usage:
    python jarvis_debug.py

It tests each component one by one and shows exactly what's failing.
"""
import sys, os
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

print("=" * 55)
print("  JARVIS DIAGNOSTIC TOOL")
print("=" * 55)

# ── 1. Config ─────────────────────────────────────────────────
print("\n[1] Loading config...")
from jarvis_core import load_config
cfg = load_config()
key = cfg.get("anthropic_api_key", "")
if not key or key == "YOUR_API_KEY_HERE":
    print("  ❌ API KEY MISSING — edit jarvis_config.json and add your Anthropic key")
    print("     Get one at: https://console.anthropic.com")
else:
    print(f"  ✅ API key found: {key[:12]}...{key[-4:]}")

# ── 2. Anthropic connection ───────────────────────────────────
print("\n[2] Testing Anthropic API connection...")
try:
    import anthropic
    client = anthropic.Anthropic(api_key=key)
    resp = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=30,
        messages=[{"role": "user", "content": "Say 'online' and nothing else."}]
    )
    print(f"  ✅ Claude responded: {resp.content[0].text.strip()}")
except anthropic.AuthenticationError:
    print("  ❌ INVALID API KEY — the key was rejected by Anthropic")
    print("     Double-check you copied the full key from console.anthropic.com")
except anthropic.APIConnectionError as e:
    print(f"  ❌ NO INTERNET / API UNREACHABLE: {e}")
except Exception as e:
    print(f"  ❌ API ERROR: {type(e).__name__}: {e}")

# ── 3. TTS ────────────────────────────────────────────────────
print("\n[3] Testing text-to-speech...")
try:
    import pyttsx3
    engine = pyttsx3.init()
    engine.say("Jarvis diagnostic test.")
    engine.runAndWait()
    print("  ✅ TTS working — you should have heard speech")
except Exception as e:
    print(f"  ❌ TTS FAILED: {e}")
    print("     Run: pip install pyttsx3")

# ── 4. Microphone ─────────────────────────────────────────────
print("\n[4] Testing microphone...")
try:
    import sounddevice as sd
    import numpy as np

    devices = sd.query_devices()
    print("  Available input devices:")
    input_devices = []
    for i, d in enumerate(devices):
        if d["max_input_channels"] > 0:
            marker = " <-- DEFAULT" if i == sd.default.device[0] else ""
            print(f"    [{i}] {d['name']}{marker}")
            input_devices.append(i)

    best = sd.default.device[0]
    use_device = best if (isinstance(best, int) and best >= 0 and
                          devices[best]["max_input_channels"] > 0) else (input_devices[0] if input_devices else None)
    print(f"  Using device [{use_device}]: {devices[use_device]['name'] if use_device is not None else 'None'}")

    print(f"  Recording 3s — speak now...")
    audio = sd.rec(int(3 * 16000), samplerate=16000, channels=1, dtype="int16", device=use_device)
    sd.wait()
    rms = np.sqrt(np.mean(audio.astype(np.float32) ** 2))
    print(f"  Audio RMS level: {rms:.1f}")
    if rms < 100:
        print("  ⚠️  Very quiet — check Windows Sound Settings > Input device")
        print("     Note the device numbers above and tell me which mic you want to use")
    elif rms < 500:
        print("  ⚠️  Low but may work — speak clearly and close to mic")
    else:
        print("  ✅ Microphone level is good")
except Exception as e:
    print(f"  ❌ MICROPHONE FAILED: {e}")
    print("     Run: pip install sounddevice")

# ── 5. Vosk model ─────────────────────────────────────────────
print("\n[5] Checking Vosk model...")
from jarvis_core import MODEL_DIR, ensure_vosk_model
if os.path.isdir(MODEL_DIR):
    print(f"  ✅ Model found at: {MODEL_DIR}")
else:
    print(f"  ⚠️  Model not found, attempting download...")
    ensure_vosk_model()

try:
    from vosk import Model, KaldiRecognizer
    m = Model(MODEL_DIR)
    print("  ✅ Vosk model loaded successfully")
except Exception as e:
    print(f"  ❌ VOSK FAILED: {e}")
    print("     Run: pip install vosk")

# ── 6. Live speech-to-text test ───────────────────────────────
print("\n[6] Live speech test — say something after the prompt...")
input("     Press ENTER then speak a short sentence: ")
try:
    import sounddevice as sd, queue as q, json as js
    from vosk import Model, KaldiRecognizer
    model  = Model(MODEL_DIR)
    rec    = KaldiRecognizer(model, 16000)
    aq     = q.Queue()

    def cb(indata, frames, t, status):
        aq.put(bytes(indata))

    with sd.RawInputStream(samplerate=16000, channels=1, dtype="int16",
                           blocksize=4000, callback=cb):
        print("  🎤 Speak now (5 seconds)...")
        import time
        end = time.time() + 5
        transcript = []
        while time.time() < end:
            try:
                data = aq.get(timeout=0.5)
                if rec.AcceptWaveform(data):
                    t = js.loads(rec.Result()).get("text","")
                    if t: transcript.append(t); print(f"  Heard: '{t}'")
            except q.Empty:
                pass
        final = js.loads(rec.FinalResult()).get("text","")
        if final: transcript.append(final)

    full = " ".join(transcript)
    if full.strip():
        print(f"  ✅ Transcribed: '{full}'")
    else:
        print("  ⚠️  Nothing transcribed — speak louder or check mic settings")
except Exception as e:
    print(f"  ❌ STT TEST FAILED: {e}")

# ── 7. Action executor test ───────────────────────────────────
print("\n[7] Testing action executor...")
from jarvis_core import ActionExecutor, AIBrain
import re

test_response = 'Of course, Sir. ACTION:{"type":"open_app","app":"notepad"}'
executor = ActionExecutor()
results = executor.execute_from_response(test_response)
if results:
    print(f"  ✅ Action parsed and executed: {results}")
    print("     Notepad should have opened")
else:
    print("  ❌ No actions parsed from response")

# ── 8. Full AI + action round trip ───────────────────────────
print("\n[8] Full AI round-trip test...")
if key and key != "YOUR_API_KEY_HERE":
    brain = AIBrain(cfg)
    response = brain.think("open notepad for me")
    print(f"  AI said: {response}")
    spoken  = re.sub(r'ACTION:\s*\{[^}]*\}', '', response, flags=re.DOTALL).strip()
    actions = executor.execute_from_response(response)
    print(f"  Spoken part: '{spoken}'")
    print(f"  Actions executed: {actions}")
    if actions:
        print("  ✅ Full pipeline working!")
    else:
        print("  ⚠️  AI responded but no ACTION block detected")
        print("     The AI may not be following the system prompt correctly")
        print("     Check the 'personality' field in jarvis_config.json")
else:
    print("  SKIPPED — no API key")

print("\n" + "=" * 55)
print("  Diagnostic complete.")
print("  Fix any ❌ items above, then run: pythonw jarvis_tray.py")
print("=" * 55)
