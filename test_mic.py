"""
Run: python test_mic.py
Tests ONLY the microphone recording and Google STT step by step.
"""
import sys, os, time, io, wave
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
import sounddevice as sd
import speech_recognition as sr_lib

# ── Show all devices ──────────────────────────────────────────
print("=" * 55)
print("AVAILABLE MICROPHONES:")
devices = sd.query_devices()
for i, d in enumerate(devices):
    if d["max_input_channels"] > 0:
        marker = " <-- DEFAULT" if i == sd.default.device[0] else ""
        print(f"  [{i}] {d['name']}{marker}")

device_idx = sd.default.device[0]
print(f"\nUsing device [{device_idx}]: {devices[device_idx]['name']}")
print("=" * 55)

# ── Step 1: Raw recording ─────────────────────────────────────
print("\nStep 1: Recording 4 seconds of audio — SPEAK NOW...")
sample_rate = 16000
duration    = 4

try:
    recording = sd.rec(int(duration * sample_rate),
                       samplerate=sample_rate, channels=1,
                       dtype="int16", device=device_idx)
    sd.wait()
    rms = np.sqrt(np.mean(recording.astype(np.float32) ** 2))
    print(f"  Recorded {len(recording)} samples, RMS level: {rms:.1f}")
    if rms < 100:
        print("  ❌ Audio too quiet — mic may be wrong device or muted")
        print("     Try setting mic_device_index in jarvis_config.json to a different number")
        sys.exit(1)
    else:
        print("  ✅ Audio captured OK")
except Exception as e:
    print(f"  ❌ Recording failed: {e}")
    sys.exit(1)

# ── Step 2: Build WAV ─────────────────────────────────────────
print("\nStep 2: Building WAV buffer...")
try:
    wav_buf = io.BytesIO()
    with wave.open(wav_buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(recording.tobytes())
    wav_buf.seek(0)
    print(f"  ✅ WAV buffer size: {wav_buf.getbuffer().nbytes} bytes")
except Exception as e:
    print(f"  ❌ WAV build failed: {e}")
    sys.exit(1)

# ── Step 3: Google STT ────────────────────────────────────────
print("\nStep 3: Sending to Google Speech Recognition...")
try:
    recognizer = sr_lib.Recognizer()
    with sr_lib.AudioFile(wav_buf) as source:
        audio = recognizer.record(source)
    print("  Audio loaded, calling Google API...")
    text = recognizer.recognize_google(audio)
    print(f"  ✅ Google heard: '{text}'")
except sr_lib.UnknownValueError:
    print("  ❌ Google could not understand the audio")
    print("     Speak louder and more clearly")
except sr_lib.RequestError as e:
    print(f"  ❌ Google API error: {e}")
    print("     Check your internet connection")
except Exception as e:
    print(f"  ❌ Error: {type(e).__name__}: {e}")
    import traceback; traceback.print_exc()

# ── Step 4: Test silence detection ───────────────────────────
print("\nStep 4: Testing silence detection (speak after beep)...")
print("  Recording up to 6 seconds, stops when you stop speaking...")

import numpy as np

chunks         = []
speech_started = False
silent_chunks  = 0
energy_thresh  = 500
silence_sec    = 1.2
blocksize      = 1024
chunks_per_sec = sample_rate // blocksize

try:
    with sd.RawInputStream(samplerate=sample_rate, channels=1,
                           dtype="int16", blocksize=blocksize,
                           device=device_idx) as stream:
        print("  🎤 Speak now...")
        start = time.time()
        while time.time() - start < 6:
            data, _ = stream.read(blocksize)
            chunk = np.frombuffer(bytes(data), dtype=np.int16)
            rms   = np.sqrt(np.mean(chunk.astype(np.float32) ** 2))
            chunks.append(bytes(data))
            print(f"  RMS: {rms:.0f}  speech_started={speech_started}  silent={silent_chunks}", end="\r")
            if rms > energy_thresh:
                speech_started = True
                silent_chunks  = 0
            elif speech_started:
                silent_chunks += 1
                if silent_chunks > int(silence_sec * chunks_per_sec):
                    print(f"\n  Silence detected after {time.time()-start:.1f}s")
                    break

    if speech_started:
        print(f"\n  ✅ Speech+silence detection working")
        # Transcribe it
        audio_bytes = b"".join(chunks)
        wav_buf2 = io.BytesIO()
        with wave.open(wav_buf2, "wb") as wf:
            wf.setnchannels(1); wf.setsampwidth(2)
            wf.setframerate(sample_rate); wf.writeframes(audio_bytes)
        wav_buf2.seek(0)
        recognizer2 = sr_lib.Recognizer()
        with sr_lib.AudioFile(wav_buf2) as src:
            audio2 = recognizer2.record(src)
        try:
            result = recognizer2.recognize_google(audio2)
            print(f"  ✅ Transcribed: '{result}'")
        except Exception as e:
            print(f"  ❌ Transcription error: {e}")
    else:
        print(f"\n  ❌ No speech detected — RMS never exceeded {energy_thresh}")
        print(f"     Lower energy_thresh or check mic")

except Exception as e:
    print(f"\n  ❌ Stream error: {e}")
    import traceback; traceback.print_exc()

print("\n" + "=" * 55)
print("Done. Share output above to diagnose any issues.")
