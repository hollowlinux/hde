# HDE (Hollow Desktop Environment)

The desktop used by [Hollow Linux](https://github.com/hollowlinux/hollowlinux): a labwc-based session with its own taskbar, start menu, themes, sounds and settings.

Layout mirrors the installed filesystem:

- `usr/share/hde/`: HDE itself (`hde-*` commands, themes, sounds, wallpapers, menus)
- `usr/share/themes/`: labwc window themes (one per HDE theme)
- `usr/src/hde_socd-1.0/`: `hde_socd` kernel module (DKMS)
- `usr/local/bin/hde-*`: symlinks into `/usr/share/hde`
- `usr/share/wayland-sessions/hde.desktop`: session entry

Install: copy `usr/` onto `/` (e.g. `sudo cp -a usr /`), then install the DKMS module and pick the HDE session from your login screen.

## License

- Code and everything else: GPL-3.0, see `LICENSE`.
- `usr/src/hde_socd-1.0/` (kernel module): GPL-2.0, as marked in its source.
- Sound packs in `usr/share/hde/sounds/`: CC BY-SA 4.0, see `LICENSE-CC-BY-SA-4.0` and each pack's `LICENSE.txt`.
