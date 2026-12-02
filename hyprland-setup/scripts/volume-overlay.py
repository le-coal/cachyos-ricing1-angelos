#!/usr/bin/env python3
"""AngelOS volume overlay — pixel-core slider/bar."""
import os, signal, subprocess, sys, re
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk, Gdk

CSS = b"""
window { background: rgba(26,15,36,0.92); color: #fff0f8; border: 3px solid #4fe3ff; border-radius: 0; box-shadow: 4px 4px 0 #07030b; }
.title { color: #4fe3ff; font-weight: 900; font-size: 13px; }
.pct { color: #ff5cad; font-weight: 800; font-size: 12px; }
button { background: #241432; color: #fff0f8; border: 2px solid #4a2c63; border-radius: 0; padding: 2px 10px; min-height: 0; font-weight: 800; }
button:hover { background: #ff5cad; color: #1a0d24; border-color: #07030b; }
scale trough { background: #150b1e; border: 2px solid #4a2c63; min-height: 14px; border-radius: 0; }
scale highlight { background: #4fe3ff; border-radius: 0; }
scale slider { background: #ff5cad; border: 2px solid #07030b; min-width: 14px; min-height: 20px; border-radius: 0; box-shadow: none; }
"""

def get_vol():
    try:
        out = subprocess.check_output(["wpctl","get-volume","@DEFAULT_AUDIO_SINK@"], text=True)
        m = re.search(r'Volume:\s*([0-9.]+)', out)
        muted = "[MUTED]" in out
        pct = round(float(m.group(1))*100) if m else 0
        return pct, muted
    except Exception:
        return 0, False

def set_vol(pct):
    pct = max(0, min(150, int(pct)))
    subprocess.run(["wpctl","set-volume","-l","1.5","@DEFAULT_AUDIO_SINK@", f"{pct}%"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["pkill","-RTMIN+9","waybar"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def toggle_mute():
    subprocess.run(["wpctl","set-mute","@DEFAULT_AUDIO_SINK@","toggle"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["pkill","-RTMIN+9","waybar"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

class W(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        self.set_title("angelos-volume-overlay")
        self.set_decorated(False)
        self.set_resizable(False)
        prov = Gtk.CssProvider(); prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for m,v in ((10,"top"),(10,"bottom"),(12,"start"),(12,"end")): getattr(box,f"set_margin_{v}")(m)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        t = Gtk.Label(label="󰕾 VOLUME"); t.add_css_class("title"); t.set_hexpand(True); t.set_xalign(0)
        mute = Gtk.Button(label="Mute"); mute.connect("clicked", self.on_mute)
        close = Gtk.Button(label="✕"); close.connect("clicked", lambda *_: app.quit())
        head.append(t); head.append(mute); head.append(close)
        pct, muted = get_vol()
        self.pct = Gtk.Label(label=("Muted" if muted else f"{pct}%")); self.pct.add_css_class("pct")
        adj = Gtk.Adjustment(value=pct, lower=0, upper=150, step_increment=5, page_increment=10)
        self.scale = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adj)
        self.scale.set_size_request(240, -1); self.scale.set_draw_value(False)
        self.scale.connect("value-changed", self.on_change)
        box.append(head); box.append(self.pct); box.append(self.scale)
        self.set_child(box)

    def on_change(self, scale):
        pct = int(scale.get_value()); self.pct.set_text(f"{pct}%"); set_vol(pct)
    def on_mute(self, *_):
        toggle_mute(); pct, muted = get_vol(); self.pct.set_text("Muted" if muted else f"{pct}%")

class App(Gtk.Application):
    def __init__(self): super().__init__(application_id="angelos.volume.overlay")
    def do_activate(self): W(self).present()

if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    if "--toggle" in sys.argv:
        r = subprocess.run(["pgrep","-f","volume-overlay.py"], capture_output=True, text=True)
        pids = [p for p in r.stdout.split() if p != str(os.getpid())]
        if pids: subprocess.run(["pkill","-f","volume-overlay.py"]); sys.exit(0)
        sys.argv = [s for s in sys.argv if s != "--toggle"]
    App().run(sys.argv)
