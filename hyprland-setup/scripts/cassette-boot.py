#!/usr/bin/env python3
"""AngelOS boot cassette animation (top-right). Has Hide/Close buttons; also shifts on first new window."""
import os, signal, socket, subprocess, sys, threading
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk, Gdk

SIG = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "")
RUNTIME = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
SOCK2 = os.path.join(RUNTIME, "hypr", SIG, ".socket2.sock")
CSS = b"""
window { background: rgba(26,15,36,0.82); color: #fff0f8; border: 2px solid rgba(255,92,173,0.55); border-radius: 0; }
.label { font-family: "JetBrainsMono Nerd Font", monospace; font-size: 13px; font-weight: 700; color: #4fe3ff; }
.sub { color: #ff5cad; font-size: 10px; font-weight: 700; }
button { background: rgba(74,44,99,0.72); color: #fff0f8; border: 1px solid rgba(255,92,173,0.40); border-radius: 0; padding: 3px 10px; min-height: 0; font-weight: 700; }
button:hover { background: rgba(255,92,173,0.85); color: #1a0d24; border-color: rgba(255,255,255,0.35); }
button.close:hover { background: rgba(255,79,109,0.90); color: #ffffff; }
"""

FRAMES = [
    "╔═╦══╦═╗\n║◐║▒▒║◑║\n║ ╚══╝ ║\n╚══════╝",
    "╔═╦══╦═╗\n║◓║▒▒║◒║\n║ ╚══╝ ║\n╚══════╝",
    "╔═╦══╦═╗\n║◑║▒▒║◐║\n║ ╚══╝ ║\n╚══════╝",
    "╔═╦══╦═╗\n║◒║▒▒║◓║\n║ ╚══╝ ║\n╚══════╝",
]

class Cassette(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        self.set_title("angelos-cassette-boot")
        self.set_decorated(False)
        self.set_resizable(False)
        prov = Gtk.CssProvider(); prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.set_margin_top(8); box.set_margin_bottom(8); box.set_margin_start(10); box.set_margin_end(10)
        self.art = Gtk.Label(label=FRAMES[0]); self.art.add_css_class("label")
        self.sub = Gtk.Label(label="♪ BOOT MIX  ·  LOOP"); self.sub.add_css_class("sub")
        btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btns.set_halign(Gtk.Align.CENTER)
        hide = Gtk.Button(label="Hide")
        close = Gtk.Button(label="Close"); close.add_css_class("close")
        hide.connect("clicked", lambda *_: self.set_visible(False))
        close.connect("clicked", lambda *_: self.get_application().quit())
        btns.append(hide); btns.append(close)
        box.append(self.art); box.append(self.sub); box.append(btns)
        self.set_child(box)
        self.i = 0
        GLib.timeout_add(140, self.tick)
        threading.Thread(target=self.watch_hypr, daemon=True).start()

    def tick(self):
        self.i = (self.i + 1) % len(FRAMES)
        self.art.set_text(FRAMES[self.i])
        return True

    def watch_hypr(self):
        if not SIG or not os.path.exists(SOCK2): return
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.connect(SOCK2); buf = ""
            while True:
                data = s.recv(4096)
                if not data: break
                buf += data.decode("utf-8", "ignore")
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    if line.startswith("openwindow>>"):
                        low = line.lower()
                        if "cassette" in low or "music-overlay" in low or "boot-nowplaying" in low:
                            continue
                        GLib.idle_add(self.shift)
                        return
        except Exception: pass

    def shift(self):
        try:
            subprocess.Popen(["python3", os.path.expanduser("~/.config/hypr/scripts/boot-nowplaying.py")],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception: pass
        self.get_application().quit()
        return False

class App(Gtk.Application):
    def __init__(self): super().__init__(application_id="angelos.cassette.boot")
    def do_activate(self):
        self.win = Cassette(self); self.win.present()

if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    App().run(sys.argv)
