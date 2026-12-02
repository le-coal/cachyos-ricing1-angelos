#!/usr/bin/env python3
"""AngelOS WiFi overlay — scan/list nearby networks and connect."""
import os, signal, subprocess, sys, threading
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk, Gdk

CSS = b"""
window { background: rgba(26,15,36,0.94); color: #fff0f8; border: 3px solid #57e3a2; border-radius: 0; box-shadow: 4px 4px 0 #07030b; }
.title { color: #57e3a2; font-weight: 900; font-size: 13px; }
.status { color: #4fe3ff; font-size: 11px; font-weight: 700; }
.hint { color: #c9a8d8; font-size: 10px; }
button { background: #241432; color: #fff0f8; border: 2px solid #4a2c63; border-radius: 0; padding: 2px 8px; min-height: 0; font-weight: 700; }
button:hover { background: #57e3a2; color: #1a0d24; border-color: #07030b; }
button.conn:hover { background: #4fe3ff; color: #1a0d24; }
entry { background: #150b1e; color: #fff0f8; border: 2px solid #4a2c63; border-radius: 0; padding: 3px 6px; min-height: 0; }
list, listview, row { background: transparent; color: #fff0f8; }
row:selected { background: rgba(87,227,162,0.25); }
frame { border: 2px solid #4a2c63; border-radius: 0; }
scrolledwindow { border: none; }
"""

def sh(cmd, timeout=12):
    try: return subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT, timeout=timeout)
    except Exception as e: return getattr(e, "output", "") or ""

def scan_networks(rescan=True):
    if rescan:
        subprocess.run(["nmcli","dev","wifi","rescan"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    out = sh(["nmcli","-t","-f","IN-USE,SSID,SIGNAL,SECURITY","dev","wifi","list","--rescan","no"], timeout=10)
    seen = {}
    for line in out.splitlines():
        parts = line.split(":")
        if len(parts) < 4: continue
        inuse, ssid, sig, sec = parts[0], parts[1], parts[2], ":".join(parts[3:])
        if not ssid: continue
        key = ssid
        if key not in seen or int(sig or 0) > int(seen[key][1] or 0):
            seen[key] = (inuse.strip()=="*", sig, sec, ssid)
    items = list(seen.values())
    items.sort(key=lambda x: (not x[0], -(int(x[1] or 0))))
    return items

def saved_names():
    out = sh(["nmcli","-t","-f","NAME,TYPE","connection","show"])
    return {l.split(":")[0] for l in out.splitlines() if l.endswith(":802-11-wireless") or ":802-11-wireless" in l}

def connect(ssid, sec, password, cb):
    def work():
        msg = ""
        try:
            if ssid in saved_names():
                r = subprocess.run(["nmcli","connection","up",ssid], capture_output=True, text=True, timeout=25)
                msg = r.stdout.strip() or r.stderr.strip()
                ok = r.returncode == 0
            elif sec and sec not in ("--",""):
                if not password:
                    ok, msg = False, "Password required. Enter password and try Connect."
                else:
                    r = subprocess.run(["nmcli","dev","wifi","connect",ssid,"password",password],
                                       capture_output=True, text=True, timeout=30)
                    msg = r.stdout.strip() or r.stderr.strip()
                    ok = r.returncode == 0
            else:
                r = subprocess.run(["nmcli","dev","wifi","connect",ssid], capture_output=True, text=True, timeout=25)
                msg = r.stdout.strip() or r.stderr.strip()
                ok = r.returncode == 0
        except Exception as e:
            ok, msg = False, str(e)
        GLib.idle_add(cb, ok, msg[:180])
    threading.Thread(target=work, daemon=True).start()

class W(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        self.set_title("angelos-wifi-overlay")
        self.set_decorated(False); self.set_default_size(360, 420)
        prov = Gtk.CssProvider(); prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for m,v in ((10,"top"),(10,"bottom"),(10,"start"),(10,"end")): getattr(box,f"set_margin_{v}")(m)
        head = Gtk.Box(spacing=6)
        t=Gtk.Label(label="󰖩 WIFI  ·  NEARBY"); t.add_css_class("title"); t.set_hexpand(True); t.set_xalign(0)
        scan=Gtk.Button(label="Scan"); scan.connect("clicked", lambda *_: self.refresh(True))
        settings=Gtk.Button(label="Edit"); settings.connect("clicked", lambda *_: subprocess.Popen(["nm-connection-editor"]))
        close=Gtk.Button(label="✕"); close.connect("clicked", lambda *_: app.quit())
        for w in (scan,settings,close): head.append(w)
        box.append(t if False else head) # keep title in flow? head has title
        head.prepend(t)
        self.status=Gtk.Label(label="Scanning…", xalign=0); self.status.add_css_class("status")
        self.list = Gtk.ListBox(); self.list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        sw = Gtk.ScrolledWindow(); sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw.set_min_content_height(220); sw.set_child(self.list)
        fr = Gtk.Frame(); fr.set_child(sw)
        self.pw = Gtk.Entry(); self.pw.set_placeholder_text("Password (if secured network)"); self.pw.set_visibility(False)
        self.pw.set_invisible_char("•")
        hint = Gtk.Label(label="Select a network → Connect. Saved networks connect without password.", xalign=0); hint.add_css_class("hint"); hint.set_wrap(True)
        btns = Gtk.Box(spacing=6)
        conn = Gtk.Button(label="Connect"); conn.add_css_class("conn"); conn.connect("clicked", self.on_connect)
        disc = Gtk.Button(label="Disconnect"); disc.connect("clicked", self.on_disconnect)
        btns.append(conn); btns.append(disc)
        box.append(self.status); box.append(fr); box.append(hint); box.append(self.pw); box.append(btns)
        self.set_child(box)
        self.items=[]; self.refresh(True)

    def refresh(self, rescan=True):
        self.status.set_text("Scanning…")
        self.list.remove_all()
        def work():
            items = scan_networks(rescan)
            GLib.idle_add(self.fill, items)
        threading.Thread(target=work, daemon=True).start()

    def fill(self, items):
        self.items=items
        active = next((i[3] for i in items if i[0]), None)
        self.status.set_text(f"Connected: {active}" if active else f"{len(items)} networks found")
        for inuse,sig,sec,ssid in items:
            sec_str = sec or ""
            row=Gtk.ListBoxRow()
            b=Gtk.Box(spacing=8); b.set_margin_top(4); b.set_margin_bottom(4); b.set_margin_start(6); b.set_margin_end(6)
            mark=Gtk.Label(label=("●" if inuse else "○"))
            sigl=Gtk.Label(label=f"{sig}%")
            name=Gtk.Label(label=ssid, xalign=0); name.set_hexpand(True); name.set_ellipsize(3)
            lock=Gtk.Label(label=("🔒" if sec_str not in ("--","") else "open"))
            b.append(mark); b.append(name); b.append(sigl); b.append(lock)
            row.set_child(b); row.ssid=ssid; row.sec=sec_str; self.list.append(row)

    def selected(self):
        r=self.list.get_selected_row(); return getattr(r,"ssid",None), getattr(r,"sec","")

    def on_connect(self, *_):
        ssid,sec = self.selected()
        if not ssid: self.status.set_text("Select a network first"); return
        self.status.set_text(f"Connecting to {ssid}…")
        connect(ssid, sec, self.pw.get_text(), self.done)

    def done(self, ok, msg):
        self.status.set_text(("✓ " if ok else "✗ ") + (msg or ("Connected" if ok else "Failed")))
        if not ok and ("secret" in msg.lower() or "password" in msg.lower()):
            self.status.set_text("✗ Password/secrets needed. Enter password or use Edit.")
        GLib.timeout_add(1200, lambda: (self.refresh(False), False)[1])

    def on_disconnect(self, *_):
        subprocess.run(["nmcli","dev","disconnect","wlan0"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.status.set_text("Disconnected"); GLib.timeout_add(800, lambda: (self.refresh(False), False)[1])

class App(Gtk.Application):
    def __init__(self): super().__init__(application_id="angelos.wifi.overlay")
    def do_activate(self): W(self).present()

if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    if "--toggle" in sys.argv:
        r = subprocess.run(["pgrep","-f","wifi-overlay.py"], capture_output=True, text=True)
        pids = [p for p in r.stdout.split() if p != str(os.getpid())]
        if pids: subprocess.run(["pkill","-f","wifi-overlay.py"]); sys.exit(0)
        sys.argv = [s for s in sys.argv if s != "--toggle"]
    App().run(sys.argv)
