"""
Run: python test_ai_whatsapp.py
Tests WhatsApp and Email commands using direct interception (no AI needed).
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from jarvis_core import JarvisCore, load_config

cfg  = load_config()
core = JarvisCore()

commands = [
    "whatsapp papa I'll be home late",
    "send a whatsapp message to mimmiya saying good morning",
    "send whatsapp to babudi saying call me when free",
    "call babudi on whatsapp",
    "whatsapp call papa",
    "send email to papa subject hello body how are you",
    "email mimmiya saying happy birthday",
]

print("=" * 60)
for cmd in commands:
    print(f"\nCOMMAND: '{cmd}'")
    result = core._intercept_messaging(cmd)
    if result:
        print(f"  INTERCEPTED: {result}")
    else:
        print(f"  NOT intercepted -- would go to AI")
print("=" * 60)
