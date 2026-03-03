"""
Run: python test_whatsapp.py
Tests WhatsApp and Email actions directly without needing voice.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from jarvis_core import ActionExecutor, load_config

cfg      = load_config()
contacts = cfg.get("contacts", {})
executor = ActionExecutor()

print("=" * 55)
print("CONTACTS IN CONFIG:")
if contacts:
    for name, number in contacts.items():
        if not name.startswith("_"):
            print(f"  {name}: {number}")
else:
    print("  NO CONTACTS FOUND in jarvis_config.json")

print()
print("TEST 1: WhatsApp message to 'john'")
result = executor._whatsapp_message("john", "Hey I will be late today")
print(f"  Result: {result}")

print()
print("TEST 2: WhatsApp call to 'mom'")
result = executor._whatsapp_call("mom")
print(f"  Result: {result}")

print()
print("TEST 3: Send email")
result = executor._send_email("john", "Test Subject", "Hello this is a test")
print(f"  Result: {result}")

print()
print("TEST 4: Full action parse (simulates AI response)")
fake = 'Opening WhatsApp Sir. ACTION:{"type":"whatsapp_message","contact":"john","message":"I will be late"}'
print(f"  Simulated AI response: {fake}")
results = executor.execute_from_response(fake)
print(f"  Actions executed: {results}")

print()
print("=" * 55)
print("If tests 1-3 say 'not found' your contacts are missing.")
print("If browser opens correctly the feature works.")
