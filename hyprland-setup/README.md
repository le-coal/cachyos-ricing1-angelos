# Hyprland Setup

Snapshot of my current Hyprland config, exported from `~/.config/hypr` for easy sharing / GitHub upload.

## What's inside

- `hyprland.lua` — main active Hyprland config (Hyprland 0.56 Lua config).
- `scripts/` — helper scripts used by the config (boot music/player, overlays, wallpaper, etc.).
- `hypr/` — additional config tree present in the original `~/.config/hypr` directory (includes Caelestia-style keybinds/variables/rules). Kept for completeness.

## Install

> Back up your existing config first.

```bash
# from the repo root
mkdir -p ~/.config/hypr
cp -a ./. ~/.config/hypr/
```

Or clone/copy only the parts you want.

## Notes

- Built around Hyprland 0.56.x (Lua config).
- Some scripts reference local paths/tools (`wtype`, `playerctl`, `brightnessctl`, AngelOS helpers, etc.); review before using.
- No secrets should be in this repo, but always double-check before publishing.
