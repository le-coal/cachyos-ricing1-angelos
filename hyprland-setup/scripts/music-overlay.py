#!/usr/bin/env python3
"""
AngelOS translucent now-playing overlay for Hyprland (GTK4).
Shows a small floating overlay when music plays/changes.
"""
import json
import os
import signal
import subprocess
import sys
import threading

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk, Gdk, Pango

APP_ID = "angelos.music.overlay"
CSS = b"""
window, .overlay {
  background: rgba(26, 15, 36, 0.78);
  color: #fff0f8;
  border: 2px solid rgba(255, 92, 173, 0.55);
  border-radius: 0;
}
.title { color: #4fe3ff; font-weight: 800; font-size: 14px; }
.artist { color: #ffe1f1; font-size: 12px; }
.status { color: #ff5cad; font-weight: 700; font-size: 11px; }
.badge {
  background: rgba(255, 92, 173, 0.22);
  color: #ffe066;
  border: 1px solid rgba(255, 224, 102, 0.35);
  padding: 2px 8px;
  font-weight: 800;
}
"""


class Overlay(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        self.set_title("angelos-music-overlay")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_default_size(360, 84)
        self.hide_timer = None

        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        root.add_css_class("overlay")
        root.set_margin_top(10); root.set_margin_bottom(10)
        root.set_margin_start(12); root.set_margin_end(12)

        badge = Gtk.Label(label="♫ NOW PLAYING")
        badge.add_css_class("badge")
        badge.set_valign(Gtk.Align.START)
        root.append(badge)

        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        text.set_hexpand(True)
        self.status_l = Gtk.Label(label="Playing", xalign=0)
        self.status_l.add_css_class("status")
        self.title_l = Gtk.Label(label="", xalign=0)
        self.title_l.add_css_class("title")
        self.title_l.set_ellipsize(Pango.EllipsizeMode.END)
        self.title_l.set_max_width_chars(34)
        self.artist_l = Gtk.Label(label="", xalign=0)
        self.artist_l.add_css_class("artist")
        self.artist_l.set_ellipsize(Pango.EllipsizeMode.END)
        self.artist_l.set_max_width_chars(36)
        text.append(self.status_l)
        text.append(self.title_l)
        text.append(self.artist_l)
        root.append(text)

        self.set_child(root)

    def show_track(self, status, title, artist, player):
        if not status or status.lower() != "playing":
            self.hide_overlay()
            return
        self.status_l.set_text(f"{player} · {status}" if player else status)
        self.title_l.set_text(title or "Unknown track")
        self.artist_l.set_text(artist or "")
        self.present()
        if self.hide_timer:
            GLib.source_remove(self.hide_timer)
        self.hide_timer = GLib.timeout_add(4500, self.hide_overlay)

    def hide_overlay(self):
        self.hide_timer = None
        self.set_visible(False)
        return False


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.overlay = None
        self.proc = None

    def do_activate(self):
        if not self.overlay:
            self.overlay = Overlay(self)
            self.overlay.set_visible(False)
        threading.Thread(target=self.watch, daemon=True).start()

    def watch(self):
        fmt = "{{status}}\t{{title}}\t{{artist}}\t{{playerName}}"
        try:
            self.proc = subprocess.Popen(
                ["playerctl", "--follow", "metadata", "--format", fmt],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
            )
            assert self.proc.stdout
            for line in self.proc.stdout:
                parts = (line.rstrip("\n") + "\t\t\t").split("\t")
                status, title, artist, player = parts[0], parts[1], parts[2], parts[3]
                GLib.idle_add(self.overlay.show_track, status, title, artist, player)
        except Exception:
            pass

    def do_shutdown(self):
        if self.proc:
            try: self.proc.terminate()
            except Exception: pass
        Gtk.Application.do_shutdown(self)


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    # Quick visual test without a real MPRIS player:
    # python3 ~/.config/hypr/scripts/music-overlay.py --test
    if "--test" in sys.argv:
        app = Gtk.Application(application_id=APP_ID + ".test")
        def on_act(a):
            w = Overlay(a)
            w.show_track("Playing", "AngelOS — Bubblegum", "Now Playing Overlay", "AngelOS")
            GLib.timeout_add(5500, lambda: (a.quit(), False)[1])
        app.connect("activate", on_act)
        sys.exit(app.run([]))
    app = App()
    app.run(sys.argv)
