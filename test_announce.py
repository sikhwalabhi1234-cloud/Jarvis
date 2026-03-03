"""
Run: python test_announce.py
Tests announcement + execution order directly.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from jarvis_core import JarvisCore, load_config

core = JarvisCore()

commands = [
    "open chrome",
    "set volume to 50",
    "take a screenshot",
    "search for weather today",
    "minimize all windows",
]

print("=" * 60)
for cmd in commands:
    print(f"\nCOMMAND: '{cmd}'")
    ann = core._make_announcement(cmd)
    print(f"  Announcement: '{ann}'")
    if ann:
        print(f"  Speaking: '{ann}'")
        core.speaker.speak(ann)
    else:
        print("  No announcement — AI would handle")
print("=" * 60)
