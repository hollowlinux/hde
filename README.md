# hde

the desktop used by [hollowlinux](https://github.com/hollowlinux/hollowlinux): a labwc-based session with its own taskbar, start menu, themes, sounds and settings.

layout mirrors the installed filesystem:

- `usr/share/hde/`: hde itself (`hde-*` commands, themes, sounds, wallpapers, menus)
- `usr/share/themes/`: labwc window themes (one per HDE theme)
- `usr/src/hde_socd-1.0/`: `hde_socd` kernel module (DKMS)
- `usr/local/bin/hde-*`: symlinks into `/usr/share/hde`
- `usr/share/wayland-sessions/hde.desktop`: session entry

install: copy `usr/` onto `/` (e.g. `sudo cp -a usr /`), then install the DKMS module and pick the HDE session from your login screen.
