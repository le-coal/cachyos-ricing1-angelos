#!/usr/bin/env bash
# AngelOS boot: play ~/Music tracks offline (loop) and show cassette animation until a window opens.
set -uo pipefail
MUSIC="$HOME/Music"
LOG="/tmp/opencode/boot-music.log"
mkdir -p /tmp/opencode
exec >>"$LOG" 2>&1
echo "=== boot-music $(date) ==="

# session env (Hyprland exec can be early)
export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-1}"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_RUNTIME_DIR/bus}"

# wait for session/audio to be ready
for i in $(seq 1 30); do
  [ -S "$XDG_RUNTIME_DIR/bus" ] && break
  sleep 0.5
done
sleep 4

# collect tracks
mapfile -t TRACKS < <(find "$MUSIC" -maxdepth 1 -type f \( -iname '*.mp3' -o -iname '*.flac' -o -iname '*.m4a' -o -iname '*.ogg' -o -iname '*.opus' -o -iname '*.wav' -o -iname '*.webm' \) | sort)
echo "tracks=${#TRACKS[@]}"
[ "${#TRACKS[@]}" -gt 0 ] || exit 0

# stop previous
pkill -f 'angelos-boot-mpg123' 2>/dev/null || true
pkill -f 'boot-music-daemon.py' 2>/dev/null || true
pkill -f 'cassette-boot.py' 2>/dev/null || true
sleep 0.3

# cassette animation (top-right) — hides on first new window, then shows overlay
export HYPRLAND_INSTANCE_SIGNATURE="${HYPRLAND_INSTANCE_SIGNATURE:-$(ls "$XDG_RUNTIME_DIR/hypr" 2>/dev/null | head -n1)}"
nohup python3 "$HOME/.config/hypr/scripts/cassette-boot.py" >/tmp/opencode/cassette-boot.log 2>&1 < /dev/null &
echo "cassette started"

# playback (offline loop) through the controllable GStreamer daemon
if [ -x "$HOME/.config/hypr/scripts/bootmusicctl" ] && \
   "$HOME/.config/hypr/scripts/bootmusicctl" ensure >/dev/null 2>&1; then
  echo "boot-mix daemon started"
elif command -v ffplay >/dev/null 2>&1; then
  # fallback if GStreamer/daemon is unavailable (not controllable)
  nohup bash -c 'while true; do for t in "$@"; do ffplay -nodisp -autoexit -loglevel error "$t" || true; done; done' _ "${TRACKS[@]}" </dev/null >>"$LOG" 2>&1 &
  echo "ffplay fallback started"
else
  echo "no player found"
fi
disown 2>/dev/null || true
