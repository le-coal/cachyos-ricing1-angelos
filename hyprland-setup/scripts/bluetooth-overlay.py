#!/usr/bin/env python3
"""AngelOS Bluetooth overlay — show nearby/paired devices and connect."""
import os, signal, subprocess, sys, threading
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk, Gdk

CSS = b"""
window { background: rgba(26,15,36,0.94); color: #fff0f8; border: 3px solid #7b8cff; border-radius: 0; box-shadow: 4px 4px 0 #07030b; }
.title { color: #7b8cff; font-weight: 900; font-size: 13px; }
.status { color: #4fe3ff; font-size: 11px; font-weight: 700; }
.hint { color: #c9a8d8; font-size: 10px; }
button { background: #241432; color: #fff0f8; border: 2px solid #4a2c63; border-radius: 0; padding: 2px 8px; min-height: 0; font-weight: 700; }
button:hover { background: #7b8cff; color: #1a0d24; border-color: #07030b; }
button.conn:hover { background: #57e3a2; color: #1a0d24; }
button.danger:hover { background: #ff4f6d; color: #fff; }
frame { border: 2px solid #4a2c63; border-radius: 0; }
"""

def sh(cmd, timeout=10):
    try: return subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT, timeout=timeout)
    except Exception as e: return getattr(e, "output", "") or ""

def powered():
    return "Powered: yes" in sh(["bluetoothctl","show"], timeout=5)

def set_power(on):
    subprocess.run(["bluetoothctl","power","on" if on else "off"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8)

def get_devices():
    # paired/known
    out = sh(["bluetoothctl","devices"], timeout=8)
    items = {}
    for line in out.splitlines():
        # Device MAC Name
        parts = line.split(" ", 2)
        if len(parts) >= 3 and parts[0]=="Device":
            mac, name = parts[1], parts[2]
            info = sh(["bluetoothctl","info",mac], timeout=5)
            connected = "Connected: yes" in info
            paired = "Paired: yes" in info
            items[mac] = {"mac":mac,"name":name,"connected":connected,"paired":paired,"seen":paired}
    return list(items.values())

def scan_brief(cb):
    def work():
        msg=""
        try:
            if not powered(): set_power(True)
            # start scan briefly
            p = subprocess.Popen(["bluetoothctl","scan","on"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            import time; time.sleep(5)
            subprocess.run(["bluetoothctl","scan","off"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
            try: p.terminate()
            except Exception: pass
            devs = get_devices()
            # also include any "Device" found in scan cache via devices command again
            out = sh(["bluetoothctl","devices"], timeout=8)
            known = {d["mac"] for d in devs}
            for line in out.splitlines():
                parts=line.split(" ",2)
                if len(parts)>=3 and parts[0]=="Device" and parts[1] not in known:
                    mac,name=parts[1],parts[2]; info=sh(["bluetoothctl","info",mac],timeout=4)
                    devs.append({"mac":mac,"name":name,"connected":"Connected: yes" in info,"paired":"Paired: yes" in info,"seen":True})
            GLib.idle_add(cb, devs, "Scan complete")
        except Exception as e:
            GLib.idle_add(cb, get_devices(), f"Scan: {e}")
    threading.Thread(target=work, daemon=True).start()

def do_action(mac, action, cb):
    def work():
        try:
            if action=="connect":
                r=subprocess.run(["bluetoothctl","connect",mac], capture_output=True, text=True, timeout=20)
            elif action=="disconnect":
                r=subprocess.run(["bluetoothctl","disconnect",mac], capture_output=True, text=True, timeout=12)
            elif action=="pair":
                r=subprocess.run(["bluetoothctl","pair",mac], capture_output=True, text=True, timeout=25)
            else:
                r=subprocess.run(["echo","?"], capture_output=True, text=True)
            ok = r.returncode==0 or "successful" in (r.stdout+r.stderr).lower() or "Connected: yes" in (r.stdout+r.stderr)
            msg=(r.stdout or r.stderr).strip().splitlines()[-1] if (r.stdout or r.stderr) else action
            GLib.idle_add(cb, ok, msg[:160])
        except Exception as e:
            GLib.idle_add(cb, False, str(e)[:160])
    threading.Thread(target=work, daemon=True).start()

class W(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        self.set_title("angelos-bluetooth-overlay")
        self.set_decorated(False); self.set_default_size(380, 420)
        prov = Gtk.CssProvider(); prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for m,v in ((10,"top"),(10,"bottom"),(10,"start"),(10,"end")): getattr(box,f"set_margin_{v}")(m)
        head=Gtk.Box(spacing=6)
        t=Gtk.Label(label="󰂯 BLUETOOTH  ·  DEVICES"); t.add_css_class("title"); t.set_hexpand(True); t.set_xalign(0)
        power=Gtk.Button(label="Power"); power.connect("clicked", self.on_power)
        scan=Gtk.Button(label="Scan"); scan.connect("clicked", lambda *_: self.scan())
        close=Gtk.Button(label="✕"); close.connect("clicked", lambda *_: app.quit())
        head.append(t); head.append(power); head.append(scan); head.append(close)
        self.status=Gtk.Label(label="Loading…", xalign=0); self.status.add_css_class("status")
        self.list=Gtk.ListBox(); self.list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        sw=Gtk.ScrolledWindow(); sw.set_min_content_height(230); sw.set_child(self.list)
        fr=Gtk.Frame(); fr.set_child(sw)
        hint=Gtk.Label(label="Scan finds nearby devices. Select → Connect/Pair. Some devices require system pairing/agent.", xalign=0); hint.add_css_class("hint"); hint.set_wrap(True)
        btns=Gtk.Box(spacing=6)
        conn=Gtk.Button(label="Connect"); conn.add_css_class("conn"); conn.connect("clicked", lambda *_: self.action("connect"))
        pair=Gtk.Button(label="Pair"); pair.connect("clicked", lambda *_: self.action("pair"))
        disc=Gtk.Button(label="Disconnect"); disc.add_css_class("danger"); disc.connect("clicked", lambda *_: self.action("disconnect"))
        for b in (conn,pair,disc): btns.append(b)
        box.append(head); box.append(self.status); box.append(fr); box.append(hint); box.append(btns)
        self.set_child(box)
        self.fill(get_devices(), "Ready")

    def scan(self):
        self.status.set_text("Scanning nearby (5s)…")
        scan_brief(self.fill)

    def fill(self, devs, msg=""):
        self.list.remove_all()
        devs.sort(key=lambda d: (not d.get("connected"), not d.get("paired"), d.get("name","").lower()))
        self.status.set_text((f"Power: {'on' if powered() else 'off'} · " if True else "") + msg + f" · {len(devs)} devices")
        for d in devs:
            row=Gtk.ListBoxRow(); b=Gtk.Box(spacing=8)
            for m,v in ((4,"top"),(4,"bottom"),(6,"start"),(6,"end")): getattr(b,f"set_margin_{v}")(m)
            mark="●" if d.get("connected") else ("◐" if d.get("paired") else "○")
            name=Gtk.Label(label=f"{mark} {d.get('name','?')}", xalign=0); name.set_hexpand(True); name.set_ellipsize(3)
            mac=Gtk.Label(label=d.get("mac",""))
            b.append(name); b.append(mac); row.set_child(b); row.mac=d.get("mac"); self.list.append(row)

    def action(self, action):
        r=self.list.get_selected_row(); mac=getattr(r,"mac",None)
        if not mac: self.status.set_text("Select a device"); return
        self.status.set_text(f"{action.title()} {mac}…")
        do_action(mac, action, self.done)

    def done(self, ok, msg):
        self.status.set_text(("✓ " if ok else "✗ ") + msg)
        GLib.timeout_add(1000, lambda: (self.fill(get_devices(),"Updated"), False)[1])

    def on_power(self, *_):
        set_power(not powered())
        GLib.timeout_add(600, lambda: (self.fill(get_devices(),"Power toggled"), False)[1])

class App(Gtk.Application):
    def __init__(self): super().__init__(application_id="angelos.bluetooth.overlay")
    def do_activate(self): W(self).present()

if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    if "--toggle" in sys.argv:
        r = subprocess.run(["pgrep","-f","bluetooth-overlay.py"], capture_output=True, text=True)
        pids = [p for p in r.stdout.split() if p != str(os.getpid())]
        if pids: subprocess.run(["pkill","-f","bluetooth-overlay.py"]); sys.exit(0)
        sys.argv = [s for s in sys.argv if s != "--toggle"]
    App().run(sys.argv)
