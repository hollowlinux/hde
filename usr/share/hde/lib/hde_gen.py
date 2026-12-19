"""hde generator: resolved config -> labwc rc.xml + themerc-override + waybar config/css, then live reload."""
import os, re, sys, json, copy, signal, shutil, subprocess, difflib
import xml.etree.ElementTree as ET
from hde_conf import Config, BY_KEY, SCHEMA, ROOT, HOME, STATE, INSTALLED

LABWC_DIR = os.environ.get("HDE_LABWC_DIR", f"{HOME}/.config/labwc" if INSTALLED else f"{HOME}/.config/labwc-test")
GEN_DIR = os.environ.get("HDE_GEN_DIR", f"{HOME}/.config/hde/generated")
WL_DISPLAY = os.environ.get("HDE_WAYLAND_DISPLAY") or (os.environ.get("WAYLAND_DISPLAY", "wayland-0") if INSTALLED else "wayland-1")
THEMES_DIRS = [f"{HOME}/.local/share/themes", "/usr/share/themes"]
THEMES_DIR = THEMES_DIRS[0]

DEFAULT_ATTR = {"Execute": "command", "GoToDesktop": "to", "SendToDesktop": "to", "SnapToEdge": "direction",
                "MoveToEdge": "direction", "ShowMenu": "menu", "ToggleMaximize": None, "Close": None}


def yn(v):
    return "yes" if v is True else "no" if v is False else str(v)


# ---------------------------------------------------------------- rc.xml ----
def put(root, path, val):
    path, _, attr = path.partition("@")
    cur = root
    for p in path.split("/"):
        nxt = cur.find(p)
        if nxt is None:
            nxt = ET.SubElement(cur, p)
        cur = nxt
    if attr:
        cur.set(attr, val)
    else:
        cur.text = val


def parse_actions(spec):
    """'MoveTo:x=0,y=30;Close' -> [(name, {attrs})]"""
    out = []
    for part in filter(None, (p.strip() for p in str(spec).split(";"))):
        name, _, arg = part.partition(":")
        name = name.strip()
        attrs = {}
        if arg:
            if name == "Execute" or (name in DEFAULT_ATTR and DEFAULT_ATTR[name] and not re.match(r"^\w+=", arg)):
                attrs[DEFAULT_ATTR[name]] = arg
            else:
                for kv in arg.split(","):
                    if "=" in kv:
                        a, b = kv.split("=", 1)
                        attrs[a.strip()] = b.strip()
        out.append((name, attrs))
    return out


def gen_rc(cfg):
    root = ET.Element("labwc_config")
    g = cfg.get

    # theme + fonts (always)
    put(root, "theme/name", cfg.theme)
    for place in ("ActiveWindow", "InactiveWindow"):
        f = ET.SubElement(root.find("theme"), "font", place=place)
        ET.SubElement(f, "name").text = g("font.name")
        ET.SubElement(f, "size").text = str(g("font.size"))
        ET.SubElement(f, "weight").text = g("font.weight")
        if cfg.explicit("font.slant"):
            ET.SubElement(f, "slant").text = g("font.slant")

    # generic rc-mapped settings
    dev = None
    for e in SCHEMA:
        rc = e.get("rc")
        if not rc or not (cfg.explicit(e["key"]) or e.get("always")):
            continue
        v = g(e["key"])
        if rc.startswith("dev:"):
            if dev is None:
                dev = ET.SubElement(ET.SubElement(root, "libinput"), "device", category="default")
            ET.SubElement(dev, rc[4:]).text = yn(v)
        else:
            put(root, rc, yn(v))

    # workspaces
    n = g("workspaces.count")
    names = list(g("workspaces.names") or [])
    names = [(names[i] if i < len(names) and names[i] else f"ws{i+1}") for i in range(n)]
    d = root.find("desktops")
    if d is None:
        d = ET.SubElement(root, "desktops")
    d.set("number", str(n))
    nm = ET.SubElement(d, "names")
    for x in names:
        ET.SubElement(nm, "name").text = x

    # keybinds: defaults + user
    binds = {}
    for i in range(1, min(n, 9) + 1):
        binds[f"W-{i}"] = f"GoToDesktop:{names[i-1]}"
    try:  # shipped default keybinds, under the user's own [keybinds]
        import tomllib
        with open(f"{ROOT}/keybinds.default.toml", "rb") as f:
            binds.update({k: str(v) for k, v in tomllib.load(f).get("keybinds", {}).items()})
    except (FileNotFoundError, ValueError):
        pass
    for k, v in cfg.dynamic("keybinds").items():
        if str(v).lower() in ("none", ""):
            binds.pop(k, None)
        else:
            binds[k] = v
    kb = ET.SubElement(root, "keyboard")
    ET.SubElement(kb, "default")
    for key, spec in binds.items():
        kbd = ET.SubElement(kb, "keybind", key=key)
        for name, attrs in parse_actions(spec):
            # labwc finds a workspace by its NAME (ws1..), so "to=3" from a number-style config would match nothing
            if name in ("GoToDesktop", "SendToDesktop") and str(attrs.get("to", "")).isdigit() and 1 <= int(attrs["to"]) <= len(names):
                attrs["to"] = names[int(attrs["to"]) - 1]
            ET.SubElement(kbd, "action", name=name, **attrs)

    # window rules: popups sit under the top bar, plus user rules
    ty = g("bar.top.height") + 2 if g("bar.top.enabled") and g("bar.top.position") == "top" else 0
    rules = {f"hde-{w}": f"MoveTo:x=0,y={ty};MoveToEdge:direction=right,snapWindows=no" for w in ("calendar", "clock")}
    for k, v in cfg.dynamic("rules").items():
        if str(v).lower() in ("none", ""):
            rules.pop(k, None)
        else:
            rules[k] = v
    wr = ET.SubElement(root, "windowRules")
    if g("window.decoration") == "server":      # force hde's titlebar on every window, even ones that ask to draw their own
        r0 = ET.SubElement(wr, "windowRule", identifier="*")
        ET.SubElement(r0, "serverDecoration").text = "yes"
    for ident, spec in rules.items():
        r = ET.SubElement(wr, "windowRule", identifier=ident)
        for name, attrs in parse_actions(spec):
            ET.SubElement(r, "action", name=name, **attrs)

    # mouse: if we emit a <mouse> section, keep labwc's default binds
    m = root.find("mouse")
    if m is not None and m.find("default") is None:
        m.insert(0, ET.Element("default"))

    # raw extension
    raw = g("raw.rc_xml").strip()
    if raw:
        try:
            frag = ET.fromstring(f"<x>{raw}</x>")
        except ET.ParseError as ex:
            raise ValueError(f"raw.rc_xml is not valid xml: {ex}")
        for c in list(frag):
            root.append(c)

    ET.indent(root, space="  ")
    return '<?xml version="1.0"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


# --------------------------------------------------------------- themerc ----
def gen_themerc(cfg):
    g = cfg.get
    vals = {}
    for e in SCHEMA:
        if "tr" in e and cfg.explicit(e["key"]):
            vals[e["tr"]] = g(e["key"])
    if cfg.explicit("titlebar.height"):
        pad = g("titlebar.padding_y") if cfg.explicit("titlebar.padding_y") else 3
        vals.setdefault("window.titlebar.padding.height", pad)
        if not cfg.explicit("titlebar.button_height"):
            vals["window.button.height"] = max(8, g("titlebar.height") - 2 * pad)
    lines = [f"{k}: {v}" for k, v in vals.items()]
    raw = g("raw.themerc").strip()
    if raw:
        lines.append(raw)
    return ("# generated by hde, do not edit (hde-config set ...)\n" + "\n".join(lines) + "\n") if lines else ""


# ---------------------------------------------------------------- waybar ----
MODULE_LIBRARY = {
    "battery": {"format": "bat {capacity}%", "interval": 30, "tooltip": False},
    "network": {"format-wifi": "{essid}", "format-ethernet": "eth", "format-disconnected": "offline", "tooltip": False},
    "pulseaudio": {"format": "vol {volume}%", "format-muted": "muted", "on-click": "pavucontrol", "tooltip": False},
    "temperature": {"format": "{temperatureC}°", "interval": 5, "tooltip": False},
    "disk": {"format": "disk {percentage_used}%", "interval": 30, "tooltip": False},
    "backlight": {"format": "light {percent}%", "tooltip": False},
    "idle_inhibitor": {"format": "{icon}", "format-icons": {"activated": "awake", "deactivated": "idle"}},
    "load": {"format": "load {load1}", "interval": 5, "tooltip": False},
    "cpu": {"format": "cpu {usage}%", "interval": 2, "tooltip": False},
    "memory": {"format": "mem {percentage}%", "interval": 5, "tooltip": False},
    "tray": {"icon-size": 16, "spacing": 6},
    "clock": {"format": "{:%H:%M}", "tooltip": False},
}


def load_jsonc(path):
    txt = open(path).read()
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        return json.loads("\n".join(l for l in txt.splitlines() if not l.strip().startswith("//")))


def gen_waybar(cfg):
    g = cfg.get
    src = f"{ROOT}/themes/{cfg.theme}"
    bars = load_jsonc(f"{src}/config.jsonc")
    raw = {}
    if g("raw.waybar_json").strip():
        try:
            raw = json.loads(g("raw.waybar_json"))
        except json.JSONDecodeError as ex:
            raise ValueError(f"raw.waybar_json is not valid json: {ex}")
    out = []
    for bar in bars:
        n = bar.get("name")
        if n in ("top", "bottom"):
            if not g(f"bar.{n}.enabled"):
                continue
            for opt in ("height", "position", "layer"):
                if cfg.explicit(f"bar.{n}.{opt}"):
                    bar[opt] = g(f"bar.{n}.{opt}")
            for side in ("left", "center", "right"):
                k = f"bar.{n}.modules_{side}"
                if cfg.explicit(k):
                    bar[f"modules-{side}"] = g(k)
            used = [m for s_ in ("left", "center", "right") for m in bar.get(f"modules-{s_}", [])]
            for m in used:
                base = m.split("#")[0]
                if m not in bar and base in MODULE_LIBRARY:
                    bar[m] = copy.deepcopy(MODULE_LIBRARY[base])
        bar.update(raw.get(n, {}))
        out.append(bar)

    def setopt(mod, opt, val):
        for bar in out:
            if mod in bar and isinstance(bar[mod], dict):
                bar[mod][opt] = val

    if cfg.explicit("clock.format"):
        f = g("clock.format")
        setopt("clock#time", "format", "{:" + f + "}")
        setopt("clock#time", "interval", 1 if "%S" in f else 30)
    if cfg.explicit("date.format"):
        cmd = f"date '+{g('date.format')}'" + (" | tr 'A-Z' 'a-z'" if g("ui.lowercase") else "")
        setopt("custom/date", "exec", cmd)
    for k, mod, opt in [("cpu.format", "cpu", "format"), ("cpu.interval", "cpu", "interval"),
                        ("memory.format", "memory", "format"), ("memory.interval", "memory", "interval"),
                        ("tray.icon_size", "tray", "icon-size"), ("tray.spacing", "tray", "spacing"),
                        ("taskbar.icon_size", "wlr/taskbar", "icon-size"),
                        ("workspaces.active_only", "ext/workspaces", "active-only")]:
        if cfg.explicit(k):
            setopt(mod, opt, g(k))

    tb = None   # the stock bottom bar (start + taskbar) is drawn by hde-taskbar instead, unless the user changed its modules
    if g("taskbar.custom"):
        for bar in out:
            mods = [bar.get(f"modules-{s_}", []) for s_ in ("left", "center", "right")]
            if bar.get("name") == "bottom" and bar.get("position", "bottom") in ("top", "bottom") and mods == [["custom/start", "wlr/taskbar"], [], []]:
                st, tk = bar.get("custom/start", {}), bar.get("wlr/taskbar", {})
                n_ws = g("workspaces.count")
                nm = list(g("workspaces.names") or [])
                tb = {"bar_name": "bottom", "position": bar.get("position", "bottom"), "height": bar.get("height", 30),
                      "layer": bar.get("layer", "top"), "icon_size": tk.get("icon-size", 20), "format": tk.get("format", "{icon}"),
                      "tooltip": tk.get("tooltip", True), "start_format": st.get("format", "start"),
                      "start_cmd": st.get("on-click", ""),
                      "workspaces": [(nm[i] if i < len(nm) and nm[i] else f"ws{i+1}") for i in range(n_ws)]}
                out.remove(bar)
                break

    css = open(f"{src}/style.css").read()
    extra = ["", "/* hde overrides */"]
    if cfg.explicit("bar.font_family"):
        extra.append(f'* {{ font-family: "{g("bar.font_family")}", sans-serif; }}')
    if cfg.explicit("bar.font_size"):
        extra.append(f"* {{ font-size: {g('bar.font_size')}px; }}")
    lib_ids = sorted({m.split("#")[0] for b in out for s_ in ("left", "center", "right") for m in b.get(f"modules-{s_}", [])
                      if m.split("#")[0] in MODULE_LIBRARY and f"#{m.split('#')[0]}" not in css})
    if lib_ids:
        extra.append(", ".join(f"#{m}" for m in lib_ids) + " { padding: 0 8px; margin: 3px 2px; }")
    if g("raw.css").strip():
        extra.append(g("raw.css"))
    return json.dumps(out, indent=2) + "\n", css + "\n".join(extra) + "\n", src, tb


# ----------------------------------------------------------------- apply ----
def check_theme(cfg):
    if not os.path.isdir(f"{ROOT}/themes/{cfg.theme}"):
        raise ValueError(f"no such hde theme: {cfg.theme}")
    if not any(os.path.isdir(f"{d}/{cfg.theme}") for d in THEMES_DIRS):
        raise ValueError(f"no labwc theme installed at {THEMES_DIR}/{cfg.theme}")


def build(cfg):
    check_theme(cfg)
    rc = gen_rc(cfg)
    ET.fromstring(rc.split("\n", 1)[1])  # sanity
    themerc = gen_themerc(cfg)
    wb_json, wb_css, src, tb = gen_waybar(cfg)
    return rc, themerc, wb_json, wb_css, src, tb


def write_all(cfg, built):
    rc, themerc, wb_json, wb_css, src, tb = built
    os.makedirs(LABWC_DIR, exist_ok=True)
    rcp = f"{LABWC_DIR}/rc.xml"
    bak = f"{LABWC_DIR}/rc.xml.pre-hde"
    if os.path.exists(rcp) and not os.path.exists(bak):
        shutil.copy2(rcp, bak)
    open(rcp, "w").write(rc)
    tp = f"{LABWC_DIR}/themerc-override"
    if themerc:
        open(tp, "w").write(themerc)
    elif os.path.exists(tp):
        os.remove(tp)
    wb = f"{GEN_DIR}/waybar"
    shutil.rmtree(wb, ignore_errors=True)
    os.makedirs(wb)
    for f in os.listdir(src):  # images etc. so relative url() in css keeps working
        if not f.endswith((".jsonc", ".css", ".conf", ".bak-start")):
            os.symlink(f"{src}/{f}", f"{wb}/{f}")
    os.makedirs(STATE, exist_ok=True)
    open(f"{STATE}/current-theme", "w").write(cfg.theme + "\n")   # hde-start/popup/sound/settings read this
    open(f"{wb}/config.jsonc", "w").write(wb_json)
    open(f"{wb}/style.css", "w").write(wb_css)
    if tb:
        open(f"{wb}/taskbar.json", "w").write(json.dumps(tb, indent=2) + "\n")


def pids(pattern):
    r = subprocess.run(["pgrep", "-f", pattern], capture_output=True, text=True)
    return [int(x) for x in r.stdout.split() if int(x) != os.getpid()]


def reload():
    """Everything switches at the same moment: wallpaper first (it is independent), labwc re-reads its config, and
    waybar reloads IN PLACE (SIGUSR2: new config + css, no kill, no sleep, no gap). HDE_WAYBAR_RESTART=1 brings
    back the old kill-and-restart if a reload ever misbehaves."""
    msgs = []
    env = dict(os.environ, WAYLAND_DISPLAY=WL_DISPLAY)
    env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")

    def spawn(argv, log=subprocess.DEVNULL):
        return subprocess.Popen(argv, env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
    try:  # wallpaper follows the theme and per-monitor settings; it does nothing when nothing changed
        spawn([f"{ROOT}/hde-wallpaper"])
        msgs.append("wallpaper applied")
    except OSError:
        pass
    lp = os.environ.get("HDE_LABWC_PID")
    ids = [int(lp)] if lp else pids(rf"^labwc .*{re.escape(LABWC_DIR)}")
    for p in ids:
        os.kill(p, signal.SIGHUP)
    msgs.append(f"labwc reloaded ({len(ids)} instance)" if ids else "labwc test instance not running, rc.xml written only")
    old = pids(r"^waybar .*(waybar-test/themes|hde/generated)")
    if old and not os.environ.get("HDE_WAYBAR_RESTART"):
        for p in old:
            try:
                os.kill(p, signal.SIGUSR2)
            except ProcessLookupError:
                pass
        msgs.append("waybar reloaded")
    elif old or ids:
        for p in old:
            try:
                os.kill(p, signal.SIGTERM)
            except ProcessLookupError:
                pass
        import time
        time.sleep(0.6)
        os.makedirs(f"{HOME}/.cache", exist_ok=True)
        spawn(["waybar", "-c", f"{GEN_DIR}/waybar/config.jsonc", "-s", f"{GEN_DIR}/waybar/style.css"],
              log=open(f"{HOME}/.cache/hde-waybar.log", "w"))
        msgs.append("waybar started")
    tbold = pids(r"python3? .*hde-taskbar")
    if os.path.exists(f"{GEN_DIR}/waybar/taskbar.json"):
        if tbold:
            for p in tbold:
                try:
                    os.kill(p, signal.SIGUSR2)   # re-reads taskbar.json + css in place
                except ProcessLookupError:
                    pass
            msgs.append("taskbar reloaded")
        elif ids:
            os.makedirs(f"{HOME}/.cache", exist_ok=True)
            spawn([f"{ROOT}/hde-taskbar"], log=open(f"{HOME}/.cache/hde-taskbar.log", "w"))
            msgs.append("taskbar started")
    else:
        for p in tbold:
            try:
                os.kill(p, signal.SIGTERM)
            except ProcessLookupError:
                pass
    return msgs


def diff_rc(cfg):
    rc = gen_rc(cfg)
    try:
        old = open(f"{LABWC_DIR}/rc.xml").read()
    except FileNotFoundError:
        old = ""
    return "".join(difflib.unified_diff(old.splitlines(1), rc.splitlines(1), "rc.xml (current)", "rc.xml (generated)"))
