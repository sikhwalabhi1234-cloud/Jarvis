"""
Run: python test_dictation.py
Tests dictation recording loop directly - type to simulate, no voice needed.
"""
import sys, os, time, io, wave
import numpy as np
import sounddevice as sd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import speech_recognition as sr_lib

SAMPLE_RATE = 16000
BLOCKSIZE   = 1024

# Get default mic
device_idx = sd.default.device[0]
print(f"Using mic: {sd.query_devices()[device_idx]['name']}")
print("=" * 55)

for i in range(3):
    print(f"\nRound {i+1}/3 — speak now (up to 6 seconds)...")

    # Calibrate
    ambient = []
    with sd.RawInputStream(samplerate=SAMPLE_RATE, channels=1,
                           dtype="int16", blocksize=BLOCKSIZE,
                           device=device_idx) as stream:
        for _ in range(int(0.4 * SAMPLE_RATE / BLOCKSIZE)):
            data, _ = stream.read(BLOCKSIZE)
            chunk   = np.frombuffer(bytes(data), dtype=np.int16)
            ambient.append(np.sqrt(np.mean(chunk.astype(np.float32)**2)))
    thresh = float(np.mean(ambient)) * 1.4 + 200
    print(f"  Ambient: {float(np.mean(ambient)):.0f}, Threshold: {thresh:.0f}")

    # Record
    chunks        = []
    started       = False
    silent        = 0
    silence_limit = int(1.2 * SAMPLE_RATE / BLOCKSIZE)

    with sd.RawInputStream(samplerate=SAMPLE_RATE, channels=1,
                           dtype="int16", blocksize=BLOCKSIZE,
                           device=device_idx) as stream:
        start = time.time()
        while time.time() - start < 6:
            data, _ = stream.read(BLOCKSIZE)
            chunk   = np.frombuffer(bytes(data), dtype=np.int16)
            rms     = np.sqrt(np.mean(chunk.astype(np.float32)**2))
            chunks.append(bytes(data))
            if rms > thresh:
                started = True
                silent  = 0
            elif started:
                silent += 1
                if silent >= silence_limit:
                    print(f"  Speech ended after {time.time()-start:.1f}s")
                    break
        else:
            if not started:
                print("  No speech detected — timed out")
                continue

    if not started:
        continue

    # Transcribe
    audio_bytes = b"".join(chunks)
    wav_buf = io.BytesIO()
    with wave.open(wav_buf, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE); wf.writeframes(audio_bytes)
    wav_buf.seek(0)

    try:
        r = sr_lib.Recognizer()
        with sr_lib.AudioFile(wav_buf) as src:
            audio = r.record(src)
        text = r.recognize_google(audio)
        print(f"  Transcribed: '{text}'")
    except Exception as e:
        print(f"  Transcription error: {e}")

print("\nDone.")
