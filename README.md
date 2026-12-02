✨ cachyos-ricing1-angelos

**A neon AngelOS-inspired Hyprland setup for CachyOS / Arch**

*Bubblegum pink · cyan glow · purple haze · sharp edges*

## 🌸 About

This repo is a snapshot of my current **Hyprland** config, exported from `~/.config/hypr` so it’s eas share, clone, and tweak.

The vibe is **AngelOS**: dark plum backgrounds, hot-pink/cyan borders, sharp corners, and a left-side Waybar workflow — with custom scripts for wallpapers, boot music, and desktop overlays.

> [!NOTE]
> This is a personal rice snapshot. Some scripts reference other local configs/tools (Waybar, AngelOS launcher, etc.). Treat it as a starting point and adjust paths to your setup.
>
> ## ⌨️ Keybinds (main)

| Bind | Action |
|---|---|
| `SUPER + Q` | Terminal (`kitty`) |
| `SUPER + C` | Close window |
| `SUPER + E` | File manager (`dolphin`) |
| `SUPER + R` | AngelOS launcher (`~/.config/angelos/launcher.sh`) |
| `SUPER + V` | Toggle floating |
| `SUPER + J` | Toggle split (dwindle) |
| `SUPER + M` | Exit Hyprland / shutdown flow |
| `SUPER + B` | Toggle/relaunch Waybar |
| `SUPER + SHIFT + B` | Restart Waybar |
| `SUPER + W` | Wallpaper picker |
| `SUPER + SHIFT + W` | Next wallpaper |
| `SUPER + S` | Toggle special workspace `magic` |
| `SHIFT + F8` | Show/hide boot-mix vinyl player overlay |
| `XF86Audio*` | Volume / media controls (wpctl + playerctl) |
| `XF86MonBrightness*` | Brightness controls (brightnessctl) |

🚀 Install

> [!WARNING]
> Back up your current config before copying anything over.

```bash
# 1) Clone
git clone https://github.com/le-coal/cachyos-ricing1-angelos.git
cd cachyos-ricing1-angelos

# 2) Backup existing Hyprland config
cp -a ~/.config/hypr ~/.config/hypr.bak.$(date +%s)

# 3) Copy this setup into place
#    (this repo currently stores the config inside hyprland-setup/)
mkdir -p ~/.config/hypr
cp -a ./hyprland-setup/. ~/.config/hypr/
```

Then reload/restart Hyprland.

🧩 Dependencies / Expectations

Depending on which parts you use, you may want:

- `hyprland` 0.56.x
- `waybar`, `kitty`, `dolphin`
- `wpctl` (PipeWire), `playerctl`, `brightnessctl`
- `python3`, `gtk4`/GDK libs (for overlay scripts)
- `wtype` (used by the disabled boot-mix chord replay logic)
- Your own AngelOS/Waybar/launcher assets where referenced by path


> For the full list, check the `KEYBINDINGS` section in [`hyprland.lua`](./hyprland.lua).
