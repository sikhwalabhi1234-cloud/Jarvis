"""
JARVIS Voice Enrollment — pure numpy, no extra dependencies.
Run this ONCE to teach Jarvis your voice.

Usage:  python enroll_voice.py

Records you speaking 5 phrases, builds a voice fingerprint,
saves it as voice_profile.npy. After this Jarvis only responds to you.

To disable:   delete voice_profile.npy
To re-enroll: run this script again
"""

import sys, os, time
import numpy as np
import sounddevice as sd

BASE_DIR      = os.path.dirname(os.path.abspath(__file__))
VOICE_PROFILE = os.path.join(BASE_DIR, "voice_profile.npy")
SAMPLE_RATE   = 16000
BLOCKSIZE     = 1024

sys.path.insert(0, BASE_DIR)
from jarvis_core import SpeakerVerifier, load_config

print("=" * 55)
print("  JARVIS — Voice Enrollment")
print("=" * 55)
print()

# ── Show mic devices ──────────────────────────────────────────
devices    = sd.query_devices()
default_in = sd.default.device[0]
print("Available microphones:")
for i, d in enumerate(devices):
    if d["max_input_channels"] > 0:
        marker = " <-- will use" if i == default_in else ""
        print(f"  [{i}] {d['name']}{marker}")
print()

PHRASES = [
    "Hey Jarvis, run diagnostics on all systems",
    "Open Microsoft Outlook and check my emails",
    "Set volume to fifty percent please",
    "Jarvis search for the weather forecast today",
    "Lock my computer when I leave the room",
]


def record_phrase(prompt: str) -> bytes:
    """Record speech with adaptive silence detection. Returns raw int16 bytes."""
    input(f"  Press ENTER then say: \"{prompt}\"  ")
    print("  🎤 Listening...", end="", flush=True)

    # Calibrate ambient noise
    ambient = []
    with sd.RawInputStream(samplerate=SAMPLE_RATE, channels=1,
                           dtype="int16", blocksize=BLOCKSIZE,
                           device=default_in) as stream:
        for _ in range(int(0.4 * SAMPLE_RATE / BLOCKSIZE)):
            data, _ = stream.read(BLOCKSIZE)
            chunk   = np.frombuffer(bytes(data), dtype=np.int16)
            ambient.append(np.sqrt(np.mean(chunk.astype(np.float32) ** 2)))

    thresh = float(np.mean(ambient)) * 1.5 + 300

    # Record until silence after speech
    chunks        = []
    started       = False
    silent_chunks = 0
    silence_limit = int(1.0 * SAMPLE_RATE / BLOCKSIZE)

    with sd.RawInputStream(samplerate=SAMPLE_RATE, channels=1,
                           dtype="int16", blocksize=BLOCKSIZE,
                           device=default_in) as stream:
        for _ in range(int(8 * SAMPLE_RATE / BLOCKSIZE)):
            data, _ = stream.read(BLOCKSIZE)
            chunk   = np.frombuffer(bytes(data), dtype=np.int16)
            rms     = np.sqrt(np.mean(chunk.astype(np.float32) ** 2))
            chunks.append(bytes(data))
            if rms > thresh:
                started = True
                silent_chunks = 0
            elif started:
                silent_chunks += 1
                if silent_chunks >= silence_limit:
                    break

    print(" Done")
    return b"".join(chunks)


# ── Record 5 phrases ─────────────────────────────────────────
print("Speak each phrase clearly at normal volume.\n")
verifier   = SpeakerVerifier()   # used for MFCC extraction
embeddings = []

for i, phrase in enumerate(PHRASES):
    print(f"Phrase {i+1}/5:")
    while True:
        try:
            audio = record_phrase(phrase)
            emb   = verifier.embed(audio)
            if emb is None:
                print("  ⚠️  Recording too short — try again")
                continue
            embeddings.append(emb)
            print(f"  ✅ Captured\n")
            break
        except Exception as e:
            print(f"  ❌ Error: {e} — try again")

# ── Build profile = mean of all embeddings ────────────────────
print("Building voice profile...")
profile = np.mean(embeddings, axis=0)
profile = profile / (np.linalg.norm(profile) + 1e-9)

# ── Self-similarity check ─────────────────────────────────────
print("\nSelf-similarity scores (should all be > 0.80):")
all_ok = True
for i, emb in enumerate(embeddings):
    sim = float(np.dot(emb, profile) /
                (np.linalg.norm(emb) * np.linalg.norm(profile) + 1e-9))
    ok  = sim > 0.75
    if not ok: all_ok = False
    print(f"  Phrase {i+1}: {sim:.3f}  {'✅' if ok else '⚠️ low'}")

if not all_ok:
    print("\n⚠️  Some scores are low — consider re-enrolling in a quieter environment")

# ── Save ──────────────────────────────────────────────────────
np.save(VOICE_PROFILE, profile)
print(f"\n✅ Voice profile saved: {VOICE_PROFILE}")
print()
print("=" * 55)
print("  Enrollment complete!")
print("  Jarvis will now ONLY respond to your voice.")
print()
print("  Adjust strictness in jarvis_core.py:")
print("    VOICE_THRESHOLD = 0.72  # higher = stricter")
print()
print("  To disable: delete voice_profile.npy")
print("  To re-enroll: run this script again")
print("=" * 55)
