"""
Run: python test_tts.py
Tests pyttsx3 speaking multiple sentences in a row.
"""
import pyttsx3
import time

phrases = [
    "Opening Chrome Sir",
    "Setting volume to fifty percent Sir",
    "Taking a screenshot Sir",
    "Searching for weather today Sir",
    "Minimizing all windows Sir",
]

print("Testing each phrase separately with fresh engine each time...")
for i, phrase in enumerate(phrases):
    print(f"[{i+1}] Speaking: '{phrase}'")
    try:
        engine = pyttsx3.init()
        engine.setProperty("rate", 175)
        engine.setProperty("volume", 0.9)
        engine.say(phrase)
        engine.runAndWait()
        engine.stop()
        del engine
        print(f"  Done")
        time.sleep(0.3)
    except Exception as e:
        print(f"  ERROR: {e}")

print("\nAll done.")
