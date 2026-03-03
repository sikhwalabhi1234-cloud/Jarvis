"""
JARVIS — System Tray + Iron Man HUD overlay

Run with:  pythonw jarvis_tray.py
           (no console window)

Tray icon changes colour by state:
  Cyan  = ready / listening for wake word
  Green = listening to command
  Gold  = thinking
  Blue  = speaking
  Grey  = paused
"""

import sys, os, threading, time, tkinter as tk
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

try:
    import pystray
    from pystray import MenuItem as item
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    print("Run:  pip install pystray pillow")
    sys.exit(1)

from jarvis_core import JarvisCore


# ═══════════════════════════════════════════════════════════════
#  IRON MAN HUD OVERLAY  (Tkinter transparent window)
# ═══════════════════════════════════════════════════════════════

class HUDOverlay:
    """
    Arc Reactor HUD — centered on screen, Iron Man chest design.
    Light blue (#00c8ff) always. Animates when Jarvis is active.
    """

    ARC_BLUE    = "#00c8ff"
    ARC_GLOW    = "#006688"
    ARC_WHITE   = "#aaeeff"
    ARC_DIM     = "#003344"
    SIZE        = 480          # canvas size
    CX          = 240          # center x
    CY          = 240          # center y

    def __init__(self):
        self._root    = None
        self._canvas  = None
        self._visible = False
        self._status  = "ready"
        self._angle   = 0.0
        self._pulse   = 0.0
        self._lock    = threading.Lock()

    def _build_window(self):
        self._root = tk.Tk()
        self._root.title("JARVIS ARC")
        self._root.attributes("-topmost", True)
        self._root.attributes("-alpha",   0.0)
        self._root.overrideredirect(True)
        self._root.configure(bg="black")

        # Centre on screen
        sw = self._root.winfo_screenwidth()
        sh = self._root.winfo_screenheight()
        s  = self.SIZE
        x  = (sw - s) // 2
        y  = (sh - s) // 2
        self._root.geometry(f"{s}x{s}+{x}+{y}")

        self._canvas = tk.Canvas(self._root, width=s, height=s,
                                 bg="black", highlightthickness=0)
        self._canvas.pack()
        self._root.attributes("-transparentcolor", "black")
        self._animate()

    # ── helpers ────────────────────────────────────────────────
    def _pt(self, cx, cy, r, deg):
        """Point on circle at radius r, angle deg (degrees)."""
        rad = math.radians(deg)
        return cx + r * math.cos(rad), cy - r * math.sin(rad)

    def _hex_points(self, cx, cy, r, offset=0):
        """6 points of a regular hexagon."""
        return [self._pt(cx, cy, r, 60*i + offset) for i in range(6)]

    def _polygon(self, pts, **kw):
        flat = [v for p in pts for v in p]
        self._canvas.create_polygon(flat, **kw)

    def _ring(self, r, width, color, dash=None):
        c = self._canvas
        cx, cy = self.CX, self.CY
        kw = dict(outline=color, width=width, style="arc",
                  start=0, extent=359.9)
        if dash:
            kw["dash"] = dash
        c.create_arc(cx-r, cy-r, cx+r, cy+r, **kw)

    def _arc(self, r, width, color, start, extent):
        c = self._canvas
        cx, cy = self.CX, self.CY
        c.create_arc(cx-r, cy-r, cx+r, cy+r,
                     outline=color, width=width,
                     style="arc", start=start, extent=extent)

    # ── main draw ──────────────────────────────────────────────
    def _draw_arc_reactor(self):
        c   = self._canvas
        cx, cy = self.CX, self.CY
        t   = time.time()
        a   = self._angle
        B   = self.ARC_BLUE
        G   = self.ARC_GLOW
        W   = self.ARC_WHITE
        D   = self.ARC_DIM

        # ── glow backdrop ──
        for r, alpha in [(220,D),(190,G),(160,G)]:
            c.create_oval(cx-r, cy-r, cx+r, cy+r,
                          outline=G, width=1, fill="")

        # ── outermost ring with tick marks ──
        self._ring(210, 2, B)
        for i in range(72):
            ang  = math.radians(i * 5)
            r1   = 205 if i % 6 == 0 else 208
            x1,y1= cx + r1*math.cos(ang), cy - r1*math.sin(ang)
            x2,y2= cx + 212*math.cos(ang), cy - 212*math.sin(ang)
            w    = 2 if i % 6 == 0 else 1
            c.create_line(x1,y1,x2,y2, fill=B, width=w)

        # ── spinning outer arc segments ──
        for i in range(6):
            self._arc(190, 3, W, a + i*60, 35)
        for i in range(6):
            self._arc(190, 1, G, a + i*60 + 35, 25)

        # ── counter-spinning middle arc ──
        for i in range(8):
            self._arc(160, 2, B, -a*1.3 + i*45, 28)
        for i in range(8):
            self._arc(160, 1, G, -a*1.3 + i*45 + 28, 17)

        # ── outer hexagon (static) ──
        hex1 = self._hex_points(cx, cy, 140, offset=90)
        self._polygon(hex1, outline=B, fill="", width=2)
        # hex facet lines
        for pt in hex1:
            c.create_line(cx, cy, pt[0], pt[1], fill=D, width=1)

        # ── rotating inner hexagon ──
        hex2 = self._hex_points(cx, cy, 110, offset=90 + a*0.7)
        self._polygon(hex2, outline=W, fill="", width=2)

        # ── inner rings ──
        self._ring(90, 2, B)
        self._ring(75, 1, G)

        # ── spinning spokes ──
        for i in range(12):
            ang = math.radians(a*2 + i*30)
            x1  = cx + 76*math.cos(ang)
            y1  = cy - 76*math.sin(ang)
            x2  = cx + 88*math.cos(ang)
            y2  = cy - 88*math.sin(ang)
            c.create_line(x1,y1,x2,y2, fill=B, width=2)

        # ── triangular facets between inner ring and core ──
        for i in range(6):
            ang1 = math.radians(a*0.5 +  i*60)
            ang2 = math.radians(a*0.5 + (i+1)*60)
            p1   = (cx + 72*math.cos(ang1), cy - 72*math.sin(ang1))
            p2   = (cx + 72*math.cos(ang2), cy - 72*math.sin(ang2))
            p3   = (cx + 45*math.cos((ang1+ang2)/2), cy - 45*math.sin((ang1+ang2)/2))
            self._polygon([p1,p2,p3], outline=B, fill=D, width=1)

        # ── pulsing core ──
        pulse_r = 38 + 6 * abs(math.sin(t * 3))
        # glow layers
        for r, col in [(pulse_r+14, D), (pulse_r+8, G), (pulse_r+3, G)]:
            c.create_oval(cx-r, cy-r, cx+r, cy+r, outline=col, fill="", width=1)
        # core circle
        c.create_oval(cx-pulse_r, cy-pulse_r, cx+pulse_r, cy+pulse_r,
                      outline=W, fill=G, width=3)
        # inner bright dot
        ir = int(pulse_r * 0.5)
        c.create_oval(cx-ir, cy-ir, cx+ir, cy+ir,
                      outline=W, fill=B, width=2)

        # ── status label ──
        status_text = {
            "listening": "LISTENING",
            "thinking":  "PROCESSING",
            "speaking":  "RESPONDING",
            "ready":     "STANDBY",
            "paused":    "PAUSED",
        }.get(self._status, self._status.upper())

        # shadow then text
        c.create_text(cx+1, cy+175+1, text=status_text,
                      fill="black", font=("Courier", 13, "bold"))
        c.create_text(cx, cy+175, text=status_text,
                      fill=W, font=("Courier", 13, "bold"))

        c.create_text(cx+1, cy+196+1, text="J . A . R . V . I . S",
                      fill="black", font=("Courier", 9))
        c.create_text(cx, cy+196, text="J . A . R . V . I . S",
                      fill=B, font=("Courier", 9))

    def _animate(self):
        if self._root is None:
            return
        if not self._visible:
            self._root.after(500, self._animate)
            return

        self._canvas.delete("all")
        self._angle = (self._angle + 2.5) % 360
        self._draw_arc_reactor()
        self._root.after(50, self._animate)

    def show(self, status: str):
        with self._lock:
            self._status  = status
            self._visible = True
        if self._root:
            self._root.attributes("-alpha", 0.92)

    def hide(self):
        with self._lock:
            self._visible = False
        if self._root:
            self._root.attributes("-alpha", 0.0)

    def update_status(self, status: str):
        with self._lock:
            self._status = status
        if status in ("listening", "thinking", "speaking"):
            self.show(status)
        else:
            self.hide()

    def run_in_thread(self):
        self._build_window()
        self._root.mainloop()

    def stop(self):
        if self._root:
            self._root.quit()


# ═══════════════════════════════════════════════════════════════
#  TRAY ICON BUILDER
# ═══════════════════════════════════════════════════════════════

import math

ICON_COLORS = {
    "ready":     (0,   200, 255),
    "listening": (0,   255, 136),
    "thinking":  (255, 215, 0),
    "speaking":  (68,  136, 255),
    "paused":    (120, 120, 120),
    "error":     (255, 68,  68),
}

def _make_tray_icon(status="ready"):
    color = ICON_COLORS.get(status, (0, 200, 255))
    img   = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw  = ImageDraw.Draw(img)
    # Outer ring
    draw.ellipse([4, 4, 60, 60],  outline=color, width=4)
    # Inner ring
    draw.ellipse([16, 16, 48, 48], outline=color, width=2)
    # J letter in centre
    draw.text((24, 20), "J", fill=color)
    return img


# ═══════════════════════════════════════════════════════════════
#  TRAY APPLICATION
# ═══════════════════════════════════════════════════════════════

class JarvisTray:

    def __init__(self):
        self.jarvis  = JarvisCore()
        self.hud     = HUDOverlay()
        self._icon   = None

        # Wire Jarvis status changes to tray + HUD
        self.jarvis.on_status_change = self._on_status_change

    def _on_status_change(self, status: str):
        self.hud.update_status(status)
        if self._icon:
            self._icon.icon  = _make_tray_icon(status)
            labels = {
                "ready":     "JARVIS [Standby — say 'Hey Jarvis']",
                "listening": "JARVIS [Listening...]",
                "thinking":  "JARVIS [Thinking...]",
                "speaking":  "JARVIS [Speaking...]",
                "paused":    "JARVIS [Paused]",
            }
            self._icon.title = labels.get(status, f"JARVIS [{status}]")

    def _toggle_pause(self, icon, item):
        self.jarvis.paused = not self.jarvis.paused
        status = "paused" if self.jarvis.paused else "ready"
        self._on_status_change(status)
        print(f"[TRAY] {'Paused' if self.jarvis.paused else 'Resumed'}")

    def _reset_context(self, icon, item):
        self.jarvis.brain.reset_context()
        self.jarvis.speaker.speak("Conversation context cleared, Sir.")

    def _is_paused(self, item):
        return self.jarvis.paused

    def _quit(self, icon, item):
        print("[TRAY] Shutting down JARVIS...")
        self.jarvis.stop()
        self.hud.stop()
        icon.stop()

    def run(self):
        # Start Jarvis brain in background thread
        self.jarvis.start()

        # Build tray icon
        self._icon = pystray.Icon(
            name  = "jarvis",
            icon  = _make_tray_icon("ready"),
            title = "JARVIS [Standby]",
            menu  = pystray.Menu(
                item("J.A.R.V.I.S",              lambda i, it: None, enabled=False),
                pystray.Menu.SEPARATOR,
                item("Pause / Resume",            self._toggle_pause, checked=self._is_paused),
                item("Clear conversation",        self._reset_context),
                pystray.Menu.SEPARATOR,
                item("Quit",                      self._quit),
            )
        )

        # Run HUD in its own thread (Tkinter needs to be in main or dedicated thread)
        hud_thread = threading.Thread(target=self.hud.run_in_thread, daemon=True)
        hud_thread.start()

        # Tray blocks main thread
        self._icon.run()


if __name__ == "__main__":
    JarvisTray().run()
