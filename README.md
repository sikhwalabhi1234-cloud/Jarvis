<div align="center">

# J.A.R.V.I.S
### Just A Rather Very Intelligent System

**An Iron Man inspired AI voice assistant for Windows**

[![Python](https://img.shields.io/badge/Python-3.12.7-blue?style=for-the-badge&logo=python)](https://python.org)
[![Groq](https://img.shields.io/badge/AI-Groq%20LLaMA%203.3-orange?style=for-the-badge)](https://groq.com)
[![Windows](https://img.shields.io/badge/Platform-Windows-0078D6?style=for-the-badge&logo=windows)](https://microsoft.com/windows)
[![License](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)](LICENSE)

*Say **"Hey Jarvis"** and watch your computer obey.*

</div>

---

## What Is This?

JARVIS is a fully offline wake-word + AI voice assistant that runs silently in your Windows system tray. It listens for your voice, understands natural language commands using the LLaMA 3.3 70B AI model, and controls your computer — all hands-free.

It features an **Iron Man arc reactor HUD** that appears on screen when active, **speaker verification** so only your voice works, and a **dictation mode** that types everything you say anywhere on screen.

---

## Features

| Feature | Description |
|---|---|
| Wake Word | Always-on offline detection — say "Hey Jarvis" to activate |
| AI Brain | Groq LLaMA 3.3 70B — fast, smart, free |
| Voice Recognition | Google Speech Recognition for accurate transcription |
| Speaker Verification | MFCC voice fingerprinting — only responds to your voice |
| WhatsApp Messaging | Send messages and open calls via WhatsApp Web |
| Email Composing | Opens Outlook/Gmail with pre-filled fields |
| Dictation Mode | Types everything you say at your cursor position |
| Arc Reactor HUD | Animated Iron Man display centered on screen |
| System Control | Volume, brightness, apps, screenshots, lock/unlock |
| 55+ Apps | Opens Outlook, Chrome, Spotify, Discord, VS Code and more |

---

## Demo

```
You:    "Hey Jarvis"
Jarvis: [chime] "Listening..."

You:    "Open Outlook"
Jarvis: "Opening Outlook, Sir."
        [Outlook opens]

You:    "WhatsApp Papa I'll be home late"
Jarvis: "WhatsApp message for Papa is ready Sir. Press Enter to send."
        [WhatsApp Web opens with message pre-typed]

You:    "Start dictation"
Jarvis: "Dictation mode on Sir. I will type everything you say."
        [Types your speech anywhere your cursor is]

You:    "Exit dictation"
Jarvis: "Dictation mode off Sir."
```

---

## Requirements

- Windows 10 or 11
- Python 3.12.7 (developed and tested on this version)
- Microphone
- Internet connection (for Google STT and Groq AI)
- Free Groq API key from https://console.groq.com

---

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/jarvis.git
cd jarvis
```

### 2. Install dependencies

```bash
pip install vosk sounddevice pyttsx3 groq pyautogui requests numpy SpeechRecognition
```

Optional — for precise volume control:
```bash
pip install pycaw comtypes
```

Optional — for brightness control:
```bash
pip install wmi
```

### 3. Download the Vosk wake word model

The model downloads automatically on first run (~50MB). Or download manually:

- Small model (50MB, recommended): https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip
- Large model (1.8GB, more accurate): https://alphacephei.com/vosk/models/vosk-model-en-us-0.22.zip

Extract to the jarvis/ folder as vosk-model/.

### 4. Add your Groq API key

Get a free key at https://console.groq.com — no credit card required.

Open jarvis_config.json and add your key:

```json
{
  "groq_api_key": "gsk_your_key_here",
  "user_name": "Sir"
}
```

### 5. Add your contacts (optional)

For WhatsApp and email features, add contacts to jarvis_config.json:

```json
{
  "contacts": {
    "john":  "+911234567890",
    "mom":   "+911234567891",
    "boss":  "boss@company.com"
  }
}
```

Contact names must be lowercase. Phone numbers must include country code (+91 for India, +1 for US).

### 6. Enroll your voice (optional but recommended)

```bash
python enroll_voice.py
```

This records you speaking 5 phrases and builds a voice fingerprint. After this, JARVIS will only respond to your voice. To disable, delete voice_profile.npy.

### 7. Launch JARVIS

```bash
pythonw jarvis_tray.py
```

JARVIS will greet you and start listening. Look for the icon in your system tray.

---

## Voice Commands

### Apps
```
"Open Chrome"  /  "Open Outlook"  /  "Open Spotify"
"Open VS Code"  /  "Open Discord"  /  "Open Teams"
... and 50+ more
```

### Web and Search
```
"Search for weather in Mumbai"
"Open youtube.com"
"Google latest iPhone price"
```

### WhatsApp
```
"WhatsApp Papa I'll be late"
"Message Mum on WhatsApp saying good morning"
"Call John on WhatsApp"
"Send WhatsApp to Sarah saying happy birthday"
```

### Email
```
"Send email to Boss subject Meeting body I'll join at 3pm"
"Email John saying happy birthday"
```

### System Control
```
"Set volume to 70"          "Increase brightness"
"Set brightness to 50"      "Take a screenshot"
"Minimize all windows"      "Maximize all windows"
"Lock my computer"          "Shut down"  /  "Restart"
```

### Dictation Mode
```
"Start dictation"    -- starts typing everything you say
"Exit dictation"     -- stops dictation mode
```

Punctuation commands while dictating:
```
"comma"  "full stop"  "question mark"  "exclamation mark"
"new line"  "new paragraph"  "colon"  "dash"
```

### General Questions
```
"What's the capital of France?"
"Tell me a joke"
"What time is it?"
```

---

## How It Works

```
Microphone
    |
[Vosk - Offline]  <-- Always listening for "Hey Jarvis"
    |
[Chime + Arc Reactor HUD appears]
    |
[Google STT]  <-- Records and transcribes your command
    |
[Speaker Verifier]  <-- MFCC voice fingerprint check
    |  (only passes if it's your voice)
    |
[Command Interceptor]  <-- WhatsApp / Email / Dictation handled directly
    |  (everything else goes to AI)
    |
[Groq LLaMA 3.3 70B]  <-- AI understands intent, generates response + action
    |
[Speaker - pyttsx3]  <-- Speaks response FIRST
    |
[Action Executor]  <-- Opens app / searches / controls system
```

---

## Project Structure

```
jarvis/
├── jarvis_core.py        # Main engine -- speech, AI, actions
├── jarvis_tray.py        # System tray + Iron Man arc reactor HUD
├── jarvis_config.json    # Your settings and API key
├── enroll_voice.py       # One-time voice enrollment script
├── vosk-model/           # Offline wake word model (auto-downloaded)
├── voice_profile.npy     # Your voice fingerprint (after enrollment)
├── test_mic.py           # Debug: test microphone
├── test_commands.py      # Debug: test commands without voice
├── test_whatsapp.py      # Debug: test WhatsApp actions
└── README.md
```

---

## Configuration Reference

| Key | Default | Description |
|---|---|---|
| groq_api_key | "" | Your Groq API key (required) |
| voice_engine | "pyttsx3" | "pyttsx3" (offline) or "elevenlabs" (premium) |
| tts_rate | 175 | Speaking speed in words per minute |
| tts_volume | 0.9 | Voice volume 0.0 to 1.0 |
| user_name | "Sir" | What Jarvis calls you |
| mic_device_index | null | Force a specific microphone (null = auto) |
| contacts | {} | Your WhatsApp and email contacts |

### Voice Verification Strictness

In jarvis_core.py:
```python
VOICE_THRESHOLD = 0.72  # raise to 0.80 for stricter, lower to 0.65 if it rejects you
```

---

## Troubleshooting

**Jarvis doesn't hear "Hey Jarvis"**
Try: "Hey Travis", "Hey Davis", or just "Jarvis" — all built-in as phonetic fallbacks.

**Commands not understood**
Run python test_mic.py to check your microphone signal level.

**Voice verification rejecting you**
Lower VOICE_THRESHOLD to 0.65, or re-enroll with python enroll_voice.py.

**App won't open**
Run python test_commands.py and type the command to see the exact error.

**Brightness not working**
WMI brightness only works on laptop screens — external monitors via HDMI are not controllable through Windows.

**WhatsApp not opening**
Contact name in your command must match the name in jarvis_config.json contacts (case-insensitive).

---

## Built With

- Vosk — offline wake word detection
- Groq — AI brain (LLaMA 3.3 70B)
- SpeechRecognition — Google STT for command transcription
- pyttsx3 — offline text-to-speech
- sounddevice — low-level microphone access
- PyAutoGUI — keyboard and mouse control
- NumPy — audio processing and MFCC voice fingerprinting
- Tkinter — arc reactor HUD overlay
- pycaw — Windows volume control

---

## License

MIT License — free to use, modify, and distribute.

---

## Acknowledgements

Inspired by the JARVIS AI from the Iron Man universe by Marvel Studios.
Built with Python and the Groq API.

---

"Sometimes you gotta run before you can walk." — Tony Stark

Star this repo if you found it useful!
