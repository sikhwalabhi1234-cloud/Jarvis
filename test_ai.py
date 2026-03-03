"""
Run this:  python test_ai.py
Shows raw Groq response and verifies ACTION blocks are parsed correctly.
"""
import sys, os, re, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from jarvis_core import load_config
cfg    = load_config()
apikey = cfg.get("groq_api_key", "")

if not apikey or apikey == "YOUR_GROQ_API_KEY_HERE":
    print("API key missing — open jarvis_config.json and set groq_api_key")
    sys.exit(1)

print(f"API key: {apikey[:10]}...{apikey[-4:]}\n")

from groq import Groq
from jarvis_core import ActionExecutor

client  = Groq(api_key=apikey)
SYSTEM  = cfg.get("personality", "You are Jarvis.")
history = []

def ask(command):
    global history
    print(f"YOU: {command}")
    print("-" * 55)
    history.append({"role": "user", "content": command})
    try:
        resp = client.chat.completions.create(
            model    = "llama-3.1-8b-instant",
            messages = [{"role": "system", "content": SYSTEM}] + history,
            max_tokens = 512,
        )
        raw = resp.choices[0].message.content
        history.append({"role": "assistant", "content": raw})
    except Exception as e:
        print(f"ERROR: {e}")
        return

    print(f"RAW RESPONSE:\n{raw}")
    print("-" * 55)

    matches = re.findall(r'ACTION:\s*(\{[^}]*\})', raw, re.DOTALL)
    print(f"ACTIONS FOUND: {len(matches)}")
    for m in matches:
        try:
            parsed = json.loads(m)
            print(f"  -> {parsed}")
            # Actually execute it
            executor = ActionExecutor()
            result   = executor._dispatch(parsed)
            print(f"  EXECUTED: {result}")
        except Exception as e:
            print(f"  PARSE ERROR: {m} — {e}")

    spoken = re.sub(r'ACTION:\s*\{[^}]*\}', '', raw, flags=re.DOTALL).strip()
    print(f"SPOKEN: {spoken}\n")

ask("open notepad")
ask("what time is it right now")
ask("search google for weather in new york")
