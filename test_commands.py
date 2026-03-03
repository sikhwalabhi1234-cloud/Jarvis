"""
Run: python test_commands.py
Simulates exactly what happens in the run loop for any command.
Type a command and see every step.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from jarvis_core import JarvisCore, load_config

core = JarvisCore()

print("=" * 60)
print("Type any command and press Enter. Type 'quit' to exit.")
print("=" * 60)

while True:
    command = input("\nCommand: ").strip()
    if command.lower() == "quit":
        break
    if not command:
        continue

    print(f"\n[STEP 1] Command received: '{command}'")

    # Step 2: Check messaging intercept
    print("[STEP 2] Checking messaging intercept...")
    direct = core._intercept_messaging(command)
    if direct:
        print(f"  INTERCEPTED: {direct}")
        continue

    # Step 3: Send to AI
    print("[STEP 3] Sending to AI...")
    response = core.brain.think(command)
    print(f"  AI response: {response}")

    # Step 4: Parse actions
    print("[STEP 4] Executing actions...")
    results = core.actions.execute_from_response(response)
    print(f"  Results: {results}")

    # Step 5: What would be spoken
    import re
    spoken = re.sub(r'ACTION:\s*\{[^}]*\}', '', response, flags=re.DOTALL).strip()
    print(f"[STEP 5] Would speak: '{spoken}'")
