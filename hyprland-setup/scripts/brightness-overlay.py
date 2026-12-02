#!/usr/bin/env python3
"""AngelOS brightness overlay — pixel-core slider/bar."""
import os, signal, subprocess, sys
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk, Gdk

DEV = "/sys/class/backlight/intel_backlight"
if not os.path.isdir(DEV):
    try:
        DEV = "/sys/class/backlight/" + os.listdir("/sys/class/backlight")[0]
    except Exception:
        DEV = ""
CSS = b"""
window { background: rgba(26,15,36,0.92); color: #fff0f8; border: 3px solid #ffe066; border-radius: 0; box-shadow: 4px 4px 0 #07030b; }
.title { color: #ffe066; font-weight: 900; font-size: 13px; }
.pct { color: #4fe3ff; font-weight: 800; font-size: 12px; }
button { background: #241432; color: #fff0f8; border: 2px solid #4a2c63; border-radius: 0; padding: 2px 10px; min-height: 0; font-weight: 800; }
button:hover { background: #ff5cad; color: #1a0d24; border-color: #07030b; }
scale trough { background: #150b1e; border: 2px solid #4a2c63; min-height: 14px; border-radius: 0; }
scale highlight { background: #ffe066; border-radius: 0; }
scale slider { background: #4fe3ff; border: 2px solid #07030b; min-width: 14px; min-height: 20px; border-radius: 0; box-shadow: none; }
"""

def get_vals():
    try:
        mx = int(open(os.path.join(DEV,"max_brightness")).read())
        cur = int(open(os.path.join(DEV,"brightness")).read())
        return cur, mx, max(1, min(100, round(cur*100/mx)))
    except Exception:
        return 1,1,30

def set_pct(pct):
    try:
        mx = int(open(os.path.join(DEV,"max_brightness")).read())
        val = max(1, min(mx, round(mx*pct/100)))
        name = os.path.basename(DEV)
        r = subprocess.run(["busctl","call","org.freedesktop.login1","/org/freedesktop/login1/session/auto",
                            "org.freedesktop.login1.Session","SetBrightness","ssu","backlight",name,str(val)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if r.returncode != 0:
            open(os.path.join(DEV,"brightness"),"w").write(str(val))
    except Exception:
        pass
    subprocess.run(["pkill","-RTMIN+8","waybar"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

class W(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        self.set_title("angelos-brightness-overlay")
        self.set_decorated(False)
        self.set_resizable(False)
        prov = Gtk.CssProvider(); prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for m,v in ((10,"top"),(10,"bottom"),(12,"start"),(12,"end")): getattr(box,f"set_margin_{v}")(m)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        t = Gtk.Label(label="☀ BRIGHTNESS"); t.add_css_class("title"); t.set_hexpand(True); t.set_xalign(0)
        close = Gtk.Button(label="✕"); close.connect("clicked", lambda *_: app.quit())
        head.append(t); head.append(close)
        _,_,pct = get_vals()
        self.pct = Gtk.Label(label=f"{pct}%"); self.pct.add_css_class("pct")
        adj = Gtk.Adjustment(value=pct, lower=1, upper=100, step_increment=5, page_increment=10)
        self.scale = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adj)
        self.scale.set_size_request(240, -1)
        self.scale.set_draw_value(False)
        self.scale.connect("value-changed", self.on_change)
        box.append(head); box.append(self.pct); box.append(self.scale)
        self.set_child(box)

    def on_change(self, scale):
        pct = int(scale.get_value())
        self.pct.set_text(f"{pct}%")
        set_pct(pct)

class App(Gtk.Application):
    def __init__(self): super().__init__(application_id="angelos.brightness.overlay")
    def do_activate(self): W(self).present()

if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    # toggle: if already running, kill existing and exit
    if "--toggle" in sys.argv:
        r = subprocess.run(["pgrep","-f","angelos-brightness-overlay"], capture_output=True, text=True)
        pids = [p for p in r.stdout.split() if p != str(os.getpid())]
        if pids:
            subprocess.run(["pkill","-f","brightness-overlay.py"])
            sys.exit(0)
        sys.argv = [s for s in sys.argv if s != "--toggle"]
    App().run(sys.argv)
