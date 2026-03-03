"""
Run: python test_full.py
Tests the full pipeline with visible output at every step.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("Step 1: importing jarvis_core...")
try:
    import jarvis_core
    print("  OK")
except Exception as e:
    print(f"  FAILED: {e}")
    import traceback; traceback.print_exc()
    sys.exit(1)

print("Step 2: loading config...")
try:
    cfg = jarvis_core.load_config()
    key = cfg.get("groq_api_key","")
    print(f"  OK — key: {key[:10]}...{key[-4:]}")
except Exception as e:
    print(f"  FAILED: {e}")
    import traceback; traceback.print_exc()
    sys.exit(1)

print("Step 3: init AIBrain...")
try:
    brain = jarvis_core.AIBrain(cfg)
    print("  OK")
except Exception as e:
    print(f"  FAILED: {e}")
    import traceback; traceback.print_exc()
    sys.exit(1)

print("Step 4: asking Groq 'open outlook'...")
try:
    resp = brain.think("open microsoft outlook")
    print(f"  Response: {resp}")
except Exception as e:
    print(f"  FAILED: {e}")
    import traceback; traceback.print_exc()
    sys.exit(1)

print("Step 5: executing actions from response...")
try:
    executor = jarvis_core.ActionExecutor()
    results  = executor.execute_from_response(resp)
    print(f"  Actions executed: {results}")
except Exception as e:
    print(f"  FAILED: {e}")
    import traceback; traceback.print_exc()

print("Step 6: init SpeechRecognizer...")
try:
    sr = jarvis_core.SpeechRecognizer()
    print("  OK — model loaded")
except Exception as e:
    print(f"  FAILED: {e}")
    import traceback; traceback.print_exc()
    sys.exit(1)

print("\nAll steps passed. Running full Jarvis for 30 seconds — say 'Hey Jarvis'...")
import threading, time
core = jarvis_core.JarvisCore()
core.start()
time.sleep(30)
core.stop()
print("Done.")
