#!/usr/bin/env python3
"""AngelOS wallpaper transition: FULL-SCREEN glitch + pixel dissolve. Started from scratch."""
import argparse, math, random, signal, time
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk, Gdk

PINK = (1.0, 0.36, 0.68)
CYAN = (0.31, 0.89, 1.0)
PURP = (0.65, 0.49, 1.0)
YEL  = (1.0, 0.88, 0.40)
LIME = (0.34, 0.89, 0.64)
BG   = (0.10, 0.06, 0.14)
COLS = [PINK, CYAN, PURP, YEL, LIME, (1, 1, 1)]

class ScreenFx(Gtk.DrawingArea):
    def __init__(self):
        super().__init__()
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.set_draw_func(self.on_draw)
        self.t0 = time.monotonic()
        self.dur = 1.15
        self.seed = random.randrange(10**9)
        self.done = None
        GLib.timeout_add(16, self.tick)

    def tick(self):
        self.queue_draw()
        if time.monotonic() - self.t0 >= self.dur:
            if self.done: self.done()
            return False
        return True

    def on_draw(self, _a, cr, w, h):
        if w < 2 or h < 2:
            return
        now = time.monotonic() - self.t0
        t = max(0.0, min(1.0, now / self.dur))
        random.seed(self.seed + int(now * 55))

        # envelope
        if t < 0.12:
            alpha = t / 0.12
        elif t < 0.70:
            alpha = 1.0
        else:
            alpha = max(0.0, 1.0 - (t - 0.70) / 0.30)
        A = alpha

        # 1) FULL-SCREEN opaque base (covers everything)
        cr.set_source_rgba(BG[0], BG[1], BG[2], 0.92 * A + 0.08 * A)
        cr.rectangle(0, 0, w, h)
        cr.fill()

        # 2) FULL-SCREEN animated color wash
        pulse = 0.5 + 0.5 * math.sin(now * 24)
        for i, c in enumerate([PINK, CYAN, PURP]):
            cr.set_source_rgba(c[0], c[1], c[2], (0.06 + 0.05 * pulse) * A * (1 if i != 1 else 0.8))
            cr.rectangle(0, 0, w, h)
            cr.fill()

        # 3) FULL-SCREEN pixel dissolve grid
        base_cell = 28
        # dissolve progresses: coarse -> fine -> dissolve out
        if t < 0.5:
            cell = max(6, int(base_cell * (1.1 - t * 1.2)))
        else:
            cell = max(4, int(8 + (t - 0.5) * 18))
        density = 0.92 if t < 0.65 else max(0.15, 0.92 - (t - 0.65) * 2.2)
        for y in range(-cell, h + cell, cell):
            row_shift = random.randint(-cell, cell) if random.random() < 0.25 * A else 0
            for x in range(-cell + row_shift, w + cell, cell):
                if random.random() > density * A:
                    continue
                c = COLS[(x // max(1, cell) + y // max(1, cell) + int(now * 8)) % len(COLS)]
                # glitch: occasional bright/full blocks
                oa = random.uniform(0.12, 0.75) * A
                if random.random() < 0.08 * A:
                    c = random.choice([PINK, CYAN, YEL]); oa = 0.85 * A
                cr.set_source_rgba(c[0], c[1], c[2], oa)
                bw = cell - random.choice([0, 0, 1, 2])
                bh = cell - random.choice([0, 0, 1, 2])
                cr.rectangle(x, y, max(1, bw), max(1, bh))
                cr.fill()

        # 4) FULL-SCREEN glitch slices (horizontal RGB split)
        for _ in range(int(28 * A)):
            sy = random.randint(0, h - 1)
            sh = random.randint(3, max(4, h // 8))
            dx = random.randint(-int(w * 0.12 * A) - 10, int(w * 0.12 * A) + 10)
            cr.set_source_rgba(CYAN[0], CYAN[1], CYAN[2], 0.22 * A)
            cr.rectangle(dx, sy, w, sh); cr.fill()
            cr.set_source_rgba(PINK[0], PINK[1], PINK[2], 0.20 * A)
            cr.rectangle(-dx // 2, sy + random.randint(-2, 2), w, sh); cr.fill()

        # 5) FULL-SCREEN scanlines
        cr.set_source_rgba(0, 0, 0, 0.18 * A)
        for y in range(0, h, 3):
            cr.rectangle(0, y, w, 1); cr.fill()

        # 6) FULL-SCREEN vertical pixel tears
        for _ in range(int(16 * A)):
            sx = random.randint(0, w - 1)
            sw = random.randint(3, 70)
            c = random.choice([PINK, CYAN, PURP, YEL])
            cr.set_source_rgba(c[0], c[1], c[2], random.uniform(0.08, 0.35) * A)
            cr.rectangle(sx, 0, sw, h); cr.fill()

        # 7) full-width flash bars
        if random.random() < 0.35 * A:
            fy = random.randint(0, max(1, h - 60))
            cr.set_source_rgba(1, 1, 1, 0.12 * A)
            cr.rectangle(0, fy, w, random.randint(2, 24)); cr.fill()

        # 8) tiny corner label only (no big box)
        cr.select_font_face("Monospace", 0, 1)
        cr.set_font_size(max(14, int(h * 0.018)))
        cr.set_source_rgba(CYAN[0], CYAN[1], CYAN[2], 0.75 * A)
        cr.move_to(18, h - 18)
        cr.show_text("ANGEL OS :: PIXEL DISSOLVE")


class Win(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        self.set_title("angelos-wallpaper-transition")
        self.set_decorated(False)
        # make it cover the monitor explicitly
        display = Gdk.Display.get_default()
        if display:
            monitors = display.get_monitors()
            if monitors.get_n_items() > 0:
                m = monitors.get_item(0)
                g = m.get_geometry()
                self.set_default_size(g.width, g.height)
        self.fullscreen()
        fx = ScreenFx()
        fx.done = app.quit
        self.set_child(fx)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["in", "out", "flash"], default="flash")
    ap.add_argument("--pidfile")
    a = ap.parse_args()
    app = Gtk.Application(application_id="angelos.wallpaper.transition")

    def on_activate(_app):
        w = Win(_app)
        w.present()
        if a.pidfile:
            try:
                open(a.pidfile, "w").write(str(os.getpid()))
            except Exception:
                pass
        # failsafe: never hang
        GLib.timeout_add(1800, lambda: (_app.quit(), False)[1])

    app.connect("activate", on_activate)
    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    app.run([])

if __name__ == "__main__":
    main()
