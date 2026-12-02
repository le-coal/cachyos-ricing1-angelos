#!/usr/bin/env python3
"""AngelOS translucent boot 'now playing' overlay (shown when cassette shifts)."""
import os, signal, sys
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk, Gdk, Pango
CSS = b"""
window { background: rgba(26,15,36,0.80); color:#fff0f8; border:2px solid rgba(79,227,255,0.55); border-radius:0; }
.h { color:#ff5cad; font-weight:800; font-size:11px; }
.t { color:#4fe3ff; font-weight:800; font-size:13px; }
.a { color:#ffe1f1; font-size:11px; }
"""
MUSIC = os.path.expanduser("~/Music")
def tracks():
    ex=(".mp3",".flac",".m4a",".ogg",".opus",".wav",".webm")
    try: return [f for f in sorted(os.listdir(MUSIC)) if f.lower().endswith(ex)]
    except Exception: return []
class W(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app); self.set_title("angelos-boot-nowplaying"); self.set_decorated(False)
        prov=Gtk.CssProvider(); prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        b=Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        for m,v in ((8,"top"),(8,"bottom"),(12,"start"),(12,"end")): getattr(b,f"set_margin_{v}")(m)
        h=Gtk.Label(label="♫ ANGEL OS  ·  BOOT OVERLAY", xalign=0); h.add_css_class("h")
        ts=tracks()
        t1=Gtk.Label(label=(ts[0] if ts else "Boot mix"), xalign=0); t1.add_css_class("t"); t1.set_ellipsize(Pango.EllipsizeMode.END); t1.set_max_width_chars(42)
        t2=Gtk.Label(label=(ts[1] if len(ts)>1 else "Playing offline"), xalign=0); t2.add_css_class("a"); t2.set_ellipsize(Pango.EllipsizeMode.END); t2.set_max_width_chars(44)
        b.append(h); b.append(t1); b.append(t2); self.set_child(b)
        GLib.timeout_add(6000, lambda: (app.quit(), False)[1])
class A(Gtk.Application):
    def __init__(self): super().__init__(application_id="angelos.boot.nowplaying")
    def do_activate(self): W(self).present()
if __name__=="__main__": signal.signal(signal.SIGINT,signal.SIG_DFL); sys.exit(A().run(sys.argv))
