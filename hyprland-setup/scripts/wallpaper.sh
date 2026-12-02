#!/usr/bin/env bash
# Wallpaper manager for the Hyprland "mint glass" setup.
#
# Usage:
#   wallpaper.sh restore        # re-apply the last wallpaper (or the first one)
#   wallpaper.sh pick           # choose with fuzzel/rofi
#   wallpaper.sh next           # cycle to the next wallpaper
#   wallpaper.sh apply <file>   # apply a specific image
#   wallpaper.sh list           # print available wallpapers
#
# Wallpapers live in ~/Pictures/Wallpapers (override with WALLPAPER_DIR).

set -euo pipefail

WALL_DIR="${WALLPAPER_DIR:-$HOME/Pictures/Wallpapers}"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/wallpaper"
CURRENT_FILE="$STATE_DIR/current"
PID_FILE="${XDG_RUNTIME_DIR:-/tmp}/wallpaper.pid"
SWAYBG_HOME="$HOME/.local/opt/swaybg"

# ── locate swaybg ──────────────────────────────────────────────────────────
if command -v swaybg >/dev/null 2>&1; then
    SWAYBG_BIN="$(command -v swaybg)"
elif [ -x "$SWAYBG_HOME/usr/bin/swaybg" ]; then
    SWAYBG_BIN="$SWAYBG_HOME/usr/bin/swaybg"
else
    echo "wallpaper: swaybg not found (install it with: sudo pacman -S swaybg)" >&2
    exit 1
fi

mkdir -p "$STATE_DIR" "$WALL_DIR"

# ── collect wallpapers ─────────────────────────────────────────────────────
mapfile -t WALLS < <(
    find "$WALL_DIR" -maxdepth 1 -type f \
        \( -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.png' \
           -o -iname '*.webp' -o -iname '*.bmp' \) -print | sort
)

if [ "${#WALLS[@]}" -eq 0 ]; then
    echo "wallpaper: no images found in $WALL_DIR" >&2
    exit 1
fi

stop_daemon() {
    if [ -f "$PID_FILE" ]; then
        local pid
        pid="$(cat "$PID_FILE" 2>/dev/null || true)"
        if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
            kill "$pid" 2>/dev/null || true
            for _ in $(seq 1 20); do
                kill -0 "$pid" 2>/dev/null || break
                sleep 0.02
            done
        fi
        rm -f "$PID_FILE"
    fi
}

apply() {
    local file="$1" anim="${WALLPAPER_ANIM:-1}"
    [ -f "$file" ] || { echo "wallpaper: no such file: $file" >&2; exit 1; }

    # AngelOS custom transition animation (glitch + pixel)
    if [ "$anim" = "1" ] && [ -x "$HOME/.config/hypr/scripts/wallpaper-transition.py" ]; then
        (
          export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-1}" \
                 XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/1000}" \
                 HYPRLAND_INSTANCE_SIGNATURE="${HYPRLAND_INSTANCE_SIGNATURE:-}"
          python3 "$HOME/.config/hypr/scripts/wallpaper-transition.py" --phase flash \
            >/tmp/opencode/wallpaper-transition.log 2>&1
        ) &
        sleep 0.42
    fi

    stop_daemon
    nohup "$SWAYBG_BIN" --output '*' --image "$file" --mode fill \
        >/dev/null 2>&1 &
    echo "$!" > "$PID_FILE"
    printf '%s\n' "$file" > "$CURRENT_FILE"
    echo "wallpaper: $(basename "$file")"
}

restore() {
    # skip flashy transition on boot restore
    local prev_anim="${WALLPAPER_ANIM:-1}"
    export WALLPAPER_ANIM=0
    if [ -f "$CURRENT_FILE" ]; then
        local last
        last="$(cat "$CURRENT_FILE")"
        if [ -f "$last" ]; then
            apply "$last"
            export WALLPAPER_ANIM="$prev_anim"
            return
        fi
    fi
    apply "${WALLS[0]}"
    export WALLPAPER_ANIM="$prev_anim"
}

pick() {
    local prompt='wallpaper  ' choice
    if command -v fuzzel >/dev/null 2>&1; then
        choice="$(printf '%s\n' "${WALLS[@]}" | fuzzel --dmenu --prompt "$prompt")" || exit 0
    elif command -v rofi >/dev/null 2>&1; then
        choice="$(printf '%s\n' "${WALLS[@]}" | rofi -dmenu -i -p "$prompt")" || exit 0
    else
        echo "wallpaper: install fuzzel or rofi to use the picker" >&2
        exit 1
    fi
    [ -n "$choice" ] && apply "$choice"
}

next() {
    local current="" idx=-1 i wall
    [ -f "$CURRENT_FILE" ] && current="$(cat "$CURRENT_FILE")"
    for i in "${!WALLS[@]}"; do
        if [ "${WALLS[$i]}" = "$current" ]; then idx="$i"; break; fi
    done
    i=$(( (idx + 1) % ${#WALLS[@]} ))
    wall="${WALLS[$i]}"
    apply "$wall"
}

case "${1:-restore}" in
    restore) restore ;;
    pick)    pick ;;
    next)    next ;;
    apply)
        [ -n "${2:-}" ] || { echo "usage: wallpaper.sh apply <file>" >&2; exit 1; }
        apply "$2" ;;
    list)    printf '%s\n' "${WALLS[@]}" ;;
    *)
        echo "usage: wallpaper.sh {restore|pick|next|apply <file>|list}" >&2
        exit 1 ;;
esac
