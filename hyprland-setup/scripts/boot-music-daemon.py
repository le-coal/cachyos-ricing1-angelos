#!/usr/bin/env python3
"""AngelOS boot-mix daemon — GStreamer backed, controllable via FIFO.

State is published to $XDG_RUNTIME_DIR/angelos-boot-music.json
Commands are read from $XDG_RUNTIME_DIR/angelos-boot-music.fifo
"""
import glob
import json
import os
import signal
import subprocess
import sys
import time

import gi
gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst

RUNTIME = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
STATE = os.path.join(RUNTIME, "angelos-boot-music.json")
FIFO = os.path.join(RUNTIME, "angelos-boot-music.fifo")
PIDFILE = os.path.join(RUNTIME, "angelos-boot-music.pid")
MUSIC = os.path.expanduser("~/Music")
EXTS = (".mp3", ".flac", ".m4a", ".ogg", ".opus", ".wav", ".webm")


def log(*a):
    print("[boot-mix]", *a, flush=True)


def find_tracks():
    files = []
    try:
        for e in os.scandir(MUSIC):
            if e.is_file() and os.path.splitext(e.name)[1].lower() in EXTS:
                files.append(e.path)
    except FileNotFoundError:
        pass
    return sorted(files)


def split_name(path):
    base = os.path.splitext(os.path.basename(path))[0]
    artist, title = ("Unknown Artist", base)
    if " - " in base:
        artist, title = base.split(" - ", 1)
    for junk in (" (Official Lyric Video)", " (Official Video)", " (Official Audio)",
                 " (Lyrics)", " (Audio)", " [Official Video]"):
        title = title.replace(junk, "")
    return artist.strip(), title.strip()


def probe_duration(path):
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", path],
            capture_output=True, text=True, timeout=4)
        return max(0.0, float(r.stdout.strip()))
    except Exception:
        return 0.0


class Player:
    def __init__(self):
        self.playbin = Gst.ElementFactory.make("playbin", "angelos-boot-mix")
        if not self.playbin:
            raise SystemExit("GStreamer playbin unavailable")
        self.playbin.set_property("volume", float(os.environ.get("BOOT_MIX_VOLUME", "0.85")))
        bus = self.playbin.get_bus()
        bus.add_signal_watch()
        bus.connect("message", self.on_message)

        self.tracks = find_tracks()
        self.meta = []
        for p in self.tracks:
            artist, title = split_name(p)
            self.meta.append({"path": p, "artist": artist, "title": title,
                              "duration": round(probe_duration(p), 1)})
        self.index = 0
        self.playing = False
        self.loaded = False
        self.last_error = ""
        self.fifo_buf = ""
        self.fifo_fd = -1
        self.mainloop = GLib.MainLoop()

    # ── player state ──────────────────────────────────────────────
    def current(self):
        return self.meta[self.index] if self.meta else {"path": "", "artist": "", "title": "", "duration": 0}

    def query_pos(self):
        if not self.loaded:
            return 0.0
        ok, pos = self.playbin.query_position(Gst.Format.TIME)
        return max(0.0, pos / 1e9) if ok and pos != Gst.CLOCK_TIME_NONE else 0.0

    def query_dur(self):
        if self.loaded:
            ok, dur = self.playbin.query_duration(Gst.Format.TIME)
            if ok and dur != Gst.CLOCK_TIME_NONE and dur > 0:
                return dur / 1e9
        return float(self.current().get("duration") or 0)

    def load(self, index, play=None):
        if not self.meta:
            return
        if play is None:
            play = self.playing
        self.index = index % len(self.meta)
        path = self.current()["path"]
        try:
            self.playbin.set_state(Gst.State.NULL)
            self.playbin.set_property("uri", GLib.filename_to_uri(path, None))
            self.playbin.set_state(Gst.State.PLAYING if play else Gst.State.PAUSED)
            self.loaded = True
            self.playing = bool(play)
            self.last_error = ""
            log("load", self.index, self.current()["title"], "play" if play else "paused")
        except Exception as e:
            self.last_error = str(e)
            log("load error", e)
        self.write_state()

    def play(self):
        if not self.loaded:
            self.load(self.index, play=True)
            return
        self.playbin.set_state(Gst.State.PLAYING)
        self.playing = True
        self.write_state()

    def pause(self):
        if self.loaded:
            self.playbin.set_state(Gst.State.PAUSED)
        self.playing = False
        self.write_state()

    def toggle(self):
        self.pause() if self.playing else self.play()

    def stop(self):
        self.playbin.set_state(Gst.State.NULL)
        self.playing = False
        self.loaded = False
        self.write_state()

    def next(self, play=None):
        if play is None:
            play = self.playing or not self.loaded
        self.load(self.index + 1, play=play)

    def prev(self):
        if self.loaded and self.query_pos() > 3.0:
            self.seek(0)
            return
        play = self.playing or not self.loaded
        self.load(self.index - 1, play=play)

    def seek(self, seconds):
        if not self.loaded:
            return
        ns = max(0, int(float(seconds) * 1e9))
        try:
            self.playbin.seek_simple(Gst.Format.TIME,
                                     Gst.SeekFlags.FLUSH | Gst.SeekFlags.KEY_UNIT, ns)
        except Exception as e:
            log("seek error", e)
        self.write_state()

    def set_volume(self, pct):
        try:
            self.playbin.set_property("volume", max(0.0, min(1.0, float(pct) / 100.0)))
        except Exception:
            pass
        self.write_state()

    # ── state publishing ─────────────────────────────────────────
    def write_state(self):
        data = {
            "ok": True,
            "pid": os.getpid(),
            "index": self.index,
            "count": len(self.meta),
            "playing": bool(self.playing),
            "loaded": bool(self.loaded),
            "position": round(self.query_pos(), 2),
            "duration": round(self.query_dur(), 2),
            "volume": round(float(self.playbin.get_property("volume")) * 100),
            "track": self.current(),
            "tracks": self.meta,
            "error": self.last_error,
            "updated": time.time(),
        }
        try:
            tmp = STATE + ".tmp"
            with open(tmp, "w") as f:
                json.dump(data, f)
            os.replace(tmp, STATE)
        except Exception as e:
            log("state write error", e)

    def tick(self):
        self.write_state()
        return True

    # ── gstreamer bus ────────────────────────────────────────────
    def on_message(self, bus, msg):
        t = msg.type
        if t == Gst.MessageType.EOS:
            self.next(play=True)
        elif t == Gst.MessageType.ERROR:
            err, dbg = msg.parse_error()
            self.last_error = err.message
            self.playing = False
            log("GST error", err.message, dbg)
            self.write_state()

    # ── control fifo ─────────────────────────────────────────────
    def setup_fifo(self):
        try:
            os.unlink(FIFO)
        except FileNotFoundError:
            pass
        os.mkfifo(FIFO, 0o600)
        self.fifo_fd = os.open(FIFO, os.O_RDWR | os.O_NONBLOCK)
        GLib.io_add_watch(self.fifo_fd, GLib.PRIORITY_DEFAULT, GLib.IO_IN, self.on_fifo)

    def on_fifo(self, fd, cond):
        try:
            chunk = os.read(fd, 4096)
        except BlockingIOError:
            return True
        except OSError as e:
            log("fifo read error", e)
            return True
        self.fifo_buf += chunk.decode("utf-8", "replace")
        while "\n" in self.fifo_buf:
            line, self.fifo_buf = self.fifo_buf.split("\n", 1)
            self.handle(line.strip())
        return True

    def handle(self, line):
        if not line:
            return
        parts = line.split(None, 1)
        cmd = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""
        log("cmd", cmd, arg)
        try:
            if cmd in ("play", "resume"):
                self.play()
            elif cmd in ("pause",):
                self.pause()
            elif cmd in ("toggle", "play-pause"):
                self.toggle()
            elif cmd in ("next",):
                self.next()
            elif cmd in ("prev", "previous"):
                self.prev()
            elif cmd == "stop":
                self.stop()
            elif cmd == "seek" and arg:
                self.seek(float(arg))
            elif cmd in ("seekrel", "seek-rel") and arg:
                self.seek(self.query_pos() + float(arg))
            elif cmd in ("volume", "vol") and arg:
                self.set_volume(float(arg))
            elif cmd in ("select", "track") and arg:
                self.load(int(arg), play=True)
            elif cmd == "status":
                self.write_state()
            elif cmd == "quit":
                self.shutdown()
            else:
                log("unknown command", line)
        except Exception as e:
            log("command error", e)

    def shutdown(self):
        try:
            self.write_state()
        finally:
            try:
                self.playbin.set_state(Gst.State.NULL)
            except Exception:
                pass
            try:
                os.unlink(PIDFILE)
            except OSError:
                pass
            self.mainloop.quit()


def already_running():
    try:
        with open(PIDFILE) as f:
            pid = int(f.read().strip())
        os.kill(pid, 0)
        return True
    except Exception:
        return False


def main():
    if already_running():
        log("already running")
        return
    Gst.init(None)
    player = Player()
    if not player.tracks:
        log("no tracks in", MUSIC)
        return
    with open(PIDFILE, "w") as f:
        f.write(str(os.getpid()))
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, lambda *_: player.shutdown())
    player.setup_fifo()
    player.load(0, play=True)
    GLib.timeout_add(400, player.tick)
    log("ready pid", os.getpid(), "tracks", len(player.tracks))
    player.mainloop.run()
    try:
        os.unlink(FIFO)
    except OSError:
        pass
    log("stopped")


if __name__ == "__main__":
    main()
