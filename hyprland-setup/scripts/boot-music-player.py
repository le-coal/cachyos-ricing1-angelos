#!/usr/bin/env python3
"""AngelOS boot-mix vinyl player — GTK4 overlay for the background boot mix."""
import json
import math
import os
import signal
import subprocess
import sys
import threading
import time

import cairo
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib, Gtk

RUNTIME = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
STATE = os.path.join(RUNTIME, "angelos-boot-music.json")
FIFO = os.path.join(RUNTIME, "angelos-boot-music.fifo")
CTL = os.path.expanduser("~/.config/hypr/scripts/bootmusicctl")
LOG = "/tmp/opencode/boot-music-player.log"

CSS = b"""
window {
    background: rgba(26, 15, 36, 0.96);
    color: #fff0f8;
    border: 3px solid #ff5cad;
    border-radius: 0;
    box-shadow: 5px 5px 0 #07030b;
    font-family: "MesloLGM Nerd Font", "Noto Sans Mono", monospace;
}
.title { color: #ff5cad; font-weight: 900; font-size: 13px; letter-spacing: 1px; }
.pill { background: #4fe3ff; color: #1a0d24; font-weight: 900; font-size: 9px; padding: 2px 7px; }
.track-title { font-size: 16px; font-weight: 900; color: #fff0f8; }
.track-artist { font-size: 11px; font-weight: 700; color: #c9a8d8; }
.state-on { color: #57e3a2; font-size: 9px; font-weight: 900; letter-spacing: 1px; }
.state-off { color: #a987b8; font-size: 9px; font-weight: 900; letter-spacing: 1px; }
.state-err { color: #ff4f6d; font-size: 9px; font-weight: 900; letter-spacing: 1px; }
.track-no { color: #ffe066; font-size: 10px; font-weight: 900; }
.time { color: #a987b8; font-size: 10px; font-weight: 700; }
.hint { color: #6f5580; font-size: 9px; font-weight: 700; }
.vol-label { color: #4fe3ff; font-size: 9px; font-weight: 900; }
.vol-pct { color: #ffe066; font-size: 10px; font-weight: 900; }

button {
    background: #241432;
    color: #fff0f8;
    border: 2px solid #4a2c63;
    border-bottom-color: #07030b;
    border-right-color: #07030b;
    border-radius: 0;
    padding: 3px 8px;
    min-height: 0;
    font-weight: 900;
    box-shadow: 2px 2px 0 #07030b;
    transition: none;
}
button:hover { background: #ff5cad; color: #1a0d24; border-color: #07030b; }
button:active { box-shadow: none; }
.transport { font-size: 17px; min-height: 42px; }
.transport:hover { background: #4fe3ff; color: #1a0d24; }
.play { font-size: 20px; min-height: 46px; background: #ff5cad; color: #1a0d24; border-color: #07030b; }
.play:hover { background: #ffe066; color: #1a0d24; }
.close { font-size: 13px; padding: 2px 8px; }
.close:hover { background: #ff4f6d; color: #fff; }

scale trough { background: #150b1e; border: 2px solid #4a2c63; min-height: 10px; border-radius: 0; }
scale highlight { background: #4fe3ff; border-radius: 0; }
scale slider { background: #ff5cad; border: 2px solid #07030b; min-width: 20px; min-height: 24px; border-radius: 0; box-shadow: none; }
.progress highlight { background: #ffe066; }
.volume highlight { background: #57e3a2; }
.volume slider { background: #4fe3ff; }

frame { border: 2px solid #4a2c63; border-radius: 0; }
scrolledwindow { border: none; }
list, listbox { background: transparent; color: #fff0f8; }
listbox > row { background: transparent; border-radius: 0; padding: 0; }
listbox > row:hover { background: rgba(79, 227, 255, 0.10); }
listbox > row.current .idx { color: #ffe066; }
.current-row {
    background-color: rgba(255, 92, 173, 0.26);
    box-shadow: inset 3px 0 0 #ff5cad;
    border-radius: 0;
}
.pl-title { font-size: 11px; font-weight: 800; }
.pl-artist { font-size: 9px; color: #c9a8d8; }
.pl-dur { font-size: 10px; color: #a987b8; }
.idx { color: #4fe3ff; font-size: 10px; font-weight: 900; }
"""


def fmt_time(sec):
    try:
        sec = max(0, int(sec))
    except Exception:
        sec = 0
    return f"{sec // 60}:{sec % 60:02d}"


class Vinyl(Gtk.DrawingArea):
    def __init__(self):
        super().__init__()
        self.set_content_width(200)
        self.set_content_height(200)
        self.set_draw_func(self.draw_vinyl)
        self.angle = 0.0
        self.playing = False
        GLib.timeout_add(33, self.tick)

    def tick(self):
        if self.playing:
            self.angle = (self.angle + 0.085) % (2 * math.pi)
            self.queue_draw()
        return True

    def draw_vinyl(self, area, cr, w, h):
        cx, cy = w / 2.0, h / 2.0
        r = min(w, h) / 2.0 - 12.0

        # glow + shadow
        cr.set_source_rgba(1.0, 0.36, 0.68, 0.10)
        cr.arc(cx, cy, r * 1.05, 0, 2 * math.pi)
        cr.fill()
        cr.set_source_rgba(0, 0, 0, 0.60)
        cr.arc(cx + 3, cy + 4, r, 0, 2 * math.pi)
        cr.fill()

        # disc
        grad = cairo.RadialGradient(cx - r * 0.35, cy - r * 0.35, r * 0.08, cx, cy, r)
        grad.add_color_stop_rgb(0.0, 0.16, 0.10, 0.20)
        grad.add_color_stop_rgb(0.55, 0.05, 0.03, 0.08)
        grad.add_color_stop_rgb(1.0, 0.01, 0.00, 0.02)
        cr.set_source(grad)
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        cr.fill()

        # rim
        cr.set_source_rgb(0.55, 0.22, 0.72)
        cr.set_line_width(2.5)
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        cr.stroke()

        # grooves
        for i in range(11):
            rr = r * (0.52 + i * 0.042)
            cr.set_source_rgba(1, 1, 1, 0.028 if i % 2 else 0.055)
            cr.set_line_width(1)
            cr.arc(cx, cy, rr, 0, 2 * math.pi)
            cr.stroke()

        # rotating label
        cr.save()
        cr.translate(cx, cy)
        cr.rotate(self.angle)
        cr.set_source_rgb(0.94, 0.18, 0.55)
        cr.arc(0, 0, r * 0.30, 0, 2 * math.pi)
        cr.fill()
        cr.set_source_rgb(0.31, 0.89, 0.64)
        cr.set_line_width(1.5)
        cr.arc(0, 0, r * 0.30, 0, 2 * math.pi)
        cr.stroke()

        cr.set_source_rgb(1.0, 0.94, 0.97)
        cr.select_font_face("MesloLGM Nerd Font", cairo.FONT_SLANT_NORMAL,
                            cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(max(7.0, r * 0.085))
        txt = "ANGELOS"
        ext = cr.text_extents(txt)
        cr.move_to(-ext.width / 2.0, ext.height * 0.35)
        cr.show_text(txt)

        # notch dot on the label (makes the spin obvious)
        cr.set_source_rgb(0.31, 0.89, 0.64)
        cr.arc(0, -r * 0.205, max(2.0, r * 0.030), 0, 2 * math.pi)
        cr.fill()
        cr.restore()

        # center hole
        cr.set_source_rgb(0.02, 0.01, 0.04)
        cr.arc(cx, cy, r * 0.045, 0, 2 * math.pi)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.28)
        cr.set_line_width(1)
        cr.arc(cx, cy, r * 0.045, 0, 2 * math.pi)
        cr.stroke()

        # static sheen
        cr.save()
        cr.translate(cx, cy)
        cr.rotate(-0.7)
        cr.set_source_rgba(1, 1, 1, 0.075)
        cr.set_line_width(max(4.0, r * 0.05))
        cr.arc(0, 0, r * 0.86, -0.55, 0.15)
        cr.stroke()
        cr.set_source_rgba(0.31, 0.89, 0.64, 0.55)
        cr.set_line_width(2)
        cr.arc(0, 0, r, -0.92, -0.38)
        cr.stroke()
        cr.restore()

        # tonearm
        px, py = cx + r * 0.92, cy - r * 0.90
        if self.playing:
            tx, ty = cx + r * 0.52, cy - r * 0.20
        else:
            tx, ty = cx + r * 0.88, cy - r * 1.00
        cr.set_source_rgb(0.62, 0.62, 0.74)
        cr.set_line_width(3)
        cr.move_to(px + (13 if self.playing else 9), py - 8)
        cr.line_to(px, py)
        cr.stroke()
        cr.set_source_rgb(0.82, 0.82, 0.92)
        cr.arc(px, py, max(3.0, r * 0.045), 0, 2 * math.pi)
        cr.fill()
        cr.set_source_rgb(0.78, 0.78, 0.90)
        cr.set_line_width(max(3.0, r * 0.035))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.move_to(px, py)
        cr.line_to(tx, ty)
        cr.stroke()
        cr.set_source_rgb(0.31, 0.89, 0.64)
        cr.arc(tx, ty, max(3.0, r * 0.040), 0, 2 * math.pi)
        cr.fill()


class PlayerWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        self.app = app
        self.set_title("angelos-boot-music-player")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_default_size(430, 630)

        prov = Gtk.CssProvider()
        prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.track_sig = None
        self.rows = []
        self.sel_index = -1
        self.seek_until = 0.0
        self.vol_until = 0.0
        self.playing = False
        self.last_error = ""

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        for m, side in ((10, "top"), (10, "bottom"), (12, "start"), (12, "end")):
            getattr(root, f"set_margin_{side}")(m)

        # header
        header = Gtk.Box(spacing=8)
        title = Gtk.Label(label="♫ ANGELOS BOOT MIX")
        title.add_css_class("title")
        title.set_hexpand(True)
        title.set_xalign(0)
        self.pill = Gtk.Label(label="33⅓ RPM")
        self.pill.add_css_class("pill")
        close = Gtk.Button(label="✕")
        close.add_css_class("close")
        close.connect("clicked", lambda *_: app.quit())
        header.append(title)
        header.append(self.pill)
        header.append(close)
        root.append(header)

        # vinyl
        vinyl_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        vinyl_wrap.set_halign(Gtk.Align.CENTER)
        self.vinyl = Vinyl()
        vinyl_wrap.append(self.vinyl)
        root.append(vinyl_wrap)

        # now playing
        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        self.track_title = Gtk.Label(label="—")
        self.track_title.add_css_class("track-title")
        self.track_title.set_xalign(0)
        self.track_title.set_ellipsize(3)
        self.track_title.set_max_width_chars(36)
        self.track_artist = Gtk.Label(label="connecting to the boot mix…")
        self.track_artist.add_css_class("track-artist")
        self.track_artist.set_xalign(0)
        self.track_artist.set_ellipsize(3)
        info.append(self.track_title)
        info.append(self.track_artist)

        meta = Gtk.Box(spacing=8)
        self.state_label = Gtk.Label(label="● CONNECTING")
        self.state_label.add_css_class("state-off")
        self.state_label.set_xalign(0)
        self.state_label.set_hexpand(True)
        self.track_no = Gtk.Label(label="0 / 0")
        self.track_no.add_css_class("track-no")
        meta.append(self.state_label)
        meta.append(self.track_no)
        info.append(meta)
        root.append(info)

        # progress
        self.prog_adj = Gtk.Adjustment(value=0, lower=0, upper=1,
                                       step_increment=5, page_increment=15)
        self.progress = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL,
                                  adjustment=self.prog_adj)
        self.progress.set_draw_value(False)
        self.progress.set_hexpand(True)
        self.progress.add_css_class("progress")
        self.progress.connect("change-value", self.on_seek)
        timeline = Gtk.Box(spacing=6)
        self.cur_time = Gtk.Label(label="0:00")
        self.cur_time.add_css_class("time")
        self.cur_time.set_xalign(0)
        self.dur_time = Gtk.Label(label="0:00")
        self.dur_time.add_css_class("time")
        self.dur_time.set_xalign(1)
        self.dur_time.set_hexpand(True)
        timeline.append(self.cur_time)
        timeline.append(self.dur_time)
        root.append(self.progress)
        root.append(timeline)

        # transport
        controls = Gtk.Box(spacing=7)
        controls.set_homogeneous(True)
        self.prev_btn = Gtk.Button(label="󰒮")
        self.prev_btn.add_css_class("transport")
        self.prev_btn.set_tooltip_text("Previous track")
        self.prev_btn.connect("clicked", lambda *_: self.send("prev"))
        self.play_btn = Gtk.Button(label="󰐊")
        self.play_btn.add_css_class("play")
        self.play_btn.set_tooltip_text("Play / pause")
        self.play_btn.connect("clicked", lambda *_: self.send("toggle"))
        self.next_btn = Gtk.Button(label="󰒭")
        self.next_btn.add_css_class("transport")
        self.next_btn.set_tooltip_text("Next track")
        self.next_btn.connect("clicked", lambda *_: self.send("next"))
        self.stop_btn = Gtk.Button(label="󰓛")
        self.stop_btn.add_css_class("transport")
        self.stop_btn.set_tooltip_text("Stop")
        self.stop_btn.connect("clicked", lambda *_: self.send("stop"))
        for b in (self.prev_btn, self.play_btn, self.next_btn, self.stop_btn):
            controls.append(b)
        root.append(controls)

        # volume
        vol = Gtk.Box(spacing=8)
        vl = Gtk.Label(label="VOL")
        vl.add_css_class("vol-label")
        self.vol_adj = Gtk.Adjustment(value=85, lower=0, upper=100,
                                      step_increment=5, page_increment=10)
        self.volume = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL,
                                adjustment=self.vol_adj)
        self.volume.set_draw_value(False)
        self.volume.set_hexpand(True)
        self.volume.add_css_class("volume")
        self.volume.connect("change-value", self.on_volume)
        self.vol_pct = Gtk.Label(label="85%")
        self.vol_pct.add_css_class("vol-pct")
        self.vol_pct.set_width_chars(4)
        vol.append(vl)
        vol.append(self.volume)
        vol.append(self.vol_pct)
        root.append(vol)

        # playlist
        frame = Gtk.Frame()
        self.list = Gtk.ListBox()
        self.list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.list.connect("row-activated", self.on_row_activated)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw.set_min_content_height(92)
        sw.set_child(self.list)
        frame.set_child(sw)
        self.frame = frame
        root.append(frame)

        hint = Gtk.Label(label="SPACE play/pause  ·  ← prev  ·  → next  ·  ESC close")
        hint.add_css_class("hint")
        hint.set_xalign(0.5)
        self.hint = hint
        root.append(hint)

        self.set_child(root)

        key = Gtk.EventControllerKey()
        key.connect("key-pressed", self.on_key)
        self.add_controller(key)

        threading.Thread(target=self.bootstrap, daemon=True).start()
        GLib.timeout_add(300, self.poll)

    # ── daemon helpers ───────────────────────────────────────────
    def bootstrap(self):
        try:
            subprocess.run([CTL, "ensure"], timeout=12,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:
            self.last_error = str(e)
        GLib.idle_add(self.poll_once)

    def send(self, cmd):
        try:
            fd = os.open(FIFO, os.O_WRONLY | os.O_NONBLOCK)
            try:
                os.write(fd, (cmd + "\n").encode())
            finally:
                os.close(fd)
        except OSError:
            threading.Thread(target=self.bootstrap, daemon=True).start()

    # ── state polling ────────────────────────────────────────────
    def poll_once(self):
        try:
            with open(STATE) as f:
                state = json.load(f)
            self.apply_state(state)
        except Exception:
            self.state_label.set_text("● STARTING…")
            self.state_label.remove_css_class("state-on")
            self.state_label.remove_css_class("state-err")
            self.state_label.add_css_class("state-off")
        return False

    def poll(self):
        self.poll_once()
        return True

    def apply_state(self, s):
        tracks = s.get("tracks") or []
        sig = tuple((t.get("path"), t.get("title")) for t in tracks)
        if sig != self.track_sig:
            self.track_sig = sig
            self.rebuild_playlist(tracks)

        idx = int(s.get("index") or 0)
        count = int(s.get("count") or len(tracks))
        playing = bool(s.get("playing"))
        self.playing = playing
        self.vinyl.playing = playing

        track = s.get("track") or {}
        title = track.get("title") or "—"
        artist = track.get("artist") or ""
        self.track_title.set_text(title)
        self.track_artist.set_text(artist if artist else "Unknown artist")
        self.track_no.set_text(f"{idx + 1 if count else 0} / {count}")

        self.play_btn.set_label("󰏤" if playing else "󰐊")
        self.play_btn.set_tooltip_text("Pause" if playing else "Play")

        self.state_label.remove_css_class("state-on")
        self.state_label.remove_css_class("state-off")
        self.state_label.remove_css_class("state-err")
        if s.get("error"):
            self.state_label.add_css_class("state-err")
            self.state_label.set_text("✕ PLAYER ERROR")
            self.state_label.set_tooltip_text(str(s.get("error")))
        elif playing:
            self.state_label.add_css_class("state-on")
            self.state_label.set_text("● NOW SPINNING")
            self.state_label.set_tooltip_text("")
        elif s.get("loaded"):
            self.state_label.add_css_class("state-off")
            self.state_label.set_text("❚❚ PAUSED")
            self.state_label.set_tooltip_text("")
        else:
            self.state_label.add_css_class("state-off")
            self.state_label.set_text("■ STOPPED")
            self.state_label.set_tooltip_text("")

        now = time.monotonic()
        pos = float(s.get("position") or 0)
        dur = max(1.0, float(s.get("duration") or 1))
        if abs(self.prog_adj.get_upper() - dur) > 0.1:
            self.prog_adj.set_upper(dur)
        if now >= self.seek_until:
            self.prog_adj.set_value(min(pos, dur))
        self.cur_time.set_text(fmt_time(pos))
        self.dur_time.set_text(fmt_time(dur))

        vol = float(s.get("volume") if s.get("volume") is not None else 85)
        if now >= self.vol_until:
            self.vol_adj.set_value(max(0, min(100, vol)))
        self.vol_pct.set_text(f"{int(vol)}%")

        if self.rows and idx != self.sel_index:
            self.sel_index = idx
        for i, row in enumerate(self.rows):
            row.mark.set_text("▶" if i == idx else f"{i + 1:02d}")
            if i == idx:
                row.add_css_class("current")
                row.box.add_css_class("current-row")
            else:
                row.remove_css_class("current")
                row.box.remove_css_class("current-row")

    # ── playlist ─────────────────────────────────────────────────
    def rebuild_playlist(self, tracks):
        self.list.remove_all()
        self.rows = []
        for i, t in enumerate(tracks):
            row = Gtk.ListBoxRow()
            row.index = i
            box = Gtk.Box(spacing=8)
            for m, side in ((3, "top"), (3, "bottom"), (6, "start"), (6, "end")):
                getattr(box, f"set_margin_{side}")(m)
            mark = Gtk.Label(label=f"{i + 1:02d}")
            mark.add_css_class("idx")
            mark.set_width_chars(2)
            mark.set_xalign(0.5)
            row.mark = mark
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            text.set_hexpand(True)
            name = Gtk.Label(label=t.get("title") or "?")
            name.add_css_class("pl-title")
            name.set_xalign(0)
            name.set_ellipsize(3)
            artist = Gtk.Label(label=t.get("artist") or "")
            artist.add_css_class("pl-artist")
            artist.set_xalign(0)
            artist.set_ellipsize(3)
            text.append(name)
            text.append(artist)
            dur = Gtk.Label(label=fmt_time(t.get("duration") or 0))
            dur.add_css_class("pl-dur")
            box.append(mark)
            box.append(text)
            box.append(dur)
            row.set_child(box)
            row.box = box
            self.list.append(row)
            self.rows.append(row)
        self.sel_index = -1

    def on_row_activated(self, lb, row):
        self.send(f"select {row.index}")

    # ── controls ─────────────────────────────────────────────────
    def on_seek(self, scale, scroll, value):
        self.seek_until = time.monotonic() + 1.0
        self.cur_time.set_text(fmt_time(value))
        self.send(f"seek {int(value)}")
        return False

    def on_volume(self, scale, scroll, value):
        self.vol_until = time.monotonic() + 1.0
        self.vol_pct.set_text(f"{int(value)}%")
        self.send(f"volume {int(value)}")
        return False

    def on_key(self, ctrl, keyval, keycode, state):
        if keyval == Gdk.KEY_space:
            self.send("toggle")
            return True
        if keyval == Gdk.KEY_Right:
            self.send("next")
            return True
        if keyval == Gdk.KEY_Left:
            self.send("prev")
            return True
        if keyval == Gdk.KEY_Escape:
            self.app.quit()
            return True
        return False


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="angelos.boot.music.player")

    def do_activate(self):
        PlayerWindow(self).present()


def running_instances():
    """Find other vinyl-player python processes without matching shells/editors."""
    me = os.getpid()
    pids = []
    try:
        entries = os.listdir("/proc")
    except Exception:
        return pids
    for entry in entries:
        if not entry.isdigit():
            continue
        pid = int(entry)
        if pid == me:
            continue
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                argv = [a.decode("utf-8", "replace") for a in f.read().split(b"\0") if a]
        except Exception:
            continue
        if not argv or "python" not in os.path.basename(argv[0]).lower():
            continue
        if any(os.path.basename(a) == "boot-music-player.py" for a in argv[1:]):
            pids.append(str(pid))
    return pids


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    if "--toggle" in sys.argv:
        pids = running_instances()
        if pids:
            subprocess.run(["kill"] + pids)
            sys.exit(0)
        sys.argv = [s for s in sys.argv if s != "--toggle"]
    App().run(sys.argv)
