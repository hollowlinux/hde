"""hde config core.

one schema declares every setting once. values resolve in layers:
    schema default  <  theme pack (themes/<name>/theme.conf)  <  user overrides (~/.config/hde/config.toml)
a setting only reaches labwc/waybar when it is *explicit* (pack or user) or marked always,
so an untouched desktop behaves exactly as before.

dynamic sections (not in the schema, free-form):
    [keybinds]   "W-e" = "Execute:foot"            ("none" removes a default bind)
    [rules]      "my-app" = "MoveTo:x=0,y=30"      (labwc window rules, same mini syntax)
action syntax:  Name  |  Name:arg  |  Name:k=v,k2=v2   joined with ';'
"""
import os, re, json, tomllib

HOME = os.path.expanduser("~")
ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
INSTALLED = ROOT.startswith("/usr/")   # packaged on hollow: real session defaults, data is read-only
STATE = os.environ.get("HDE_STATE") or f"{HOME}/.local/state/hde"   # runtime state (current-theme), always writable
USER_CFG = os.environ.get("HDE_CONFIG", f"{HOME}/.config/hde/config.toml")

SCHEMA = []
BY_KEY = {}


def s(key, type, default, label, page, group="", **kw):
    e = dict(key=key, type=type, default=default, label=label, page=page, group=group, **kw)
    SCHEMA.append(e)
    BY_KEY[key] = e


# ---- windows ---------------------------------------------------------------
W = "windows"
s("window.corner_radius", "int", 3, "corner radius", W, "frame", min=0, max=40, rc="theme/cornerRadius", always=True)
s("window.border_width", "int", 1, "border width", W, "frame", min=0, max=20, tr="border.width")
s("window.keep_border", "bool", True, "keep border when maximized", W, "frame", rc="theme/keepBorder")
s("window.maximized_decoration", "enum", "titlebar", "maximized decoration", W, "frame", options=["titlebar", "none"], rc="theme/maximizedDecoration")
s("window.drop_shadows", "bool", False, "drop shadows", W, "frame", rc="theme/dropShadows")
s("window.drop_shadows_tiled", "bool", False, "drop shadows on tiled windows", W, "frame", rc="theme/dropShadowsOnTiled")
s("window.shadow_size_active", "int", 60, "active shadow size", W, "frame", min=0, max=200, tr="window.active.shadow.size")
s("window.shadow_size_inactive", "int", 40, "inactive shadow size", W, "frame", min=0, max=200, tr="window.inactive.shadow.size")
s("window.decoration", "enum", "server", "who draws decorations", W, "frame", options=["server", "client"], rc="core/decoration")
s("window.gap", "int", 0, "gap between windows", W, "frame", min=0, max=100, rc="core/gap")

s("titlebar.height", "int", 28, "titlebar height (derives button height)", W, "titlebar", min=12, max=80)
s("titlebar.padding_y", "int", 3, "titlebar vertical padding", W, "titlebar", min=0, max=20, tr="window.titlebar.padding.height")
s("titlebar.padding_x", "int", 0, "titlebar horizontal padding", W, "titlebar", min=0, max=40, tr="window.titlebar.padding.width")
s("titlebar.button_width", "int", 26, "button width", W, "titlebar", min=8, max=80, tr="window.button.width")
s("titlebar.button_height", "int", 22, "button height", W, "titlebar", min=8, max=80, tr="window.button.height")
s("titlebar.button_spacing", "int", 0, "button spacing", W, "titlebar", min=0, max=30, tr="window.button.spacing")
s("titlebar.layout", "str", "icon:iconify,max,close", "button layout (left:right, items: icon menu iconify max close shade desk)", W, "titlebar", rc="theme/titlebar/layout")
s("titlebar.show_title", "bool", True, "show window title", W, "titlebar", rc="theme/titlebar/showTitle")
s("titlebar.title_align", "enum", "Left", "title alignment", W, "titlebar", options=["Left", "Center", "Right"], tr="window.label.text.justify")

s("font.name", "str", "Sans", "window font", W, "font", always=True)
s("font.size", "int", 10, "window font size", W, "font", min=6, max=32, always=True)
s("font.weight", "enum", "normal", "window font weight", W, "font", options=["normal", "bold"], always=True)
s("font.slant", "enum", "normal", "window font slant", W, "font", options=["normal", "italic"])

# ---- colours (themerc overrides) ------------------------------------------
C = "colors"
for k, tr, lbl in [
    ("active_border", "window.active.border.color", "active border"),
    ("inactive_border", "window.inactive.border.color", "inactive border"),
    ("active_title", "window.active.title.bg.color", "active titlebar"),
    ("inactive_title", "window.inactive.title.bg.color", "inactive titlebar"),
    ("active_title_text", "window.active.label.text.color", "active title text"),
    ("inactive_title_text", "window.inactive.label.text.color", "inactive title text"),
    ("active_buttons", "window.active.button.unpressed.image.color", "active button icons"),
    ("inactive_buttons", "window.inactive.button.unpressed.image.color", "inactive button icons"),
    ("button_hover", "window.button.hover.bg.color", "button hover"),
    ("menu_bg", "menu.items.bg.color", "menu background"),
    ("menu_text", "menu.items.text.color", "menu text"),
    ("menu_active_bg", "menu.items.active.bg.color", "menu selection"),
    ("menu_active_text", "menu.items.active.text.color", "menu selection text"),
    ("menu_border", "menu.border.color", "menu border"),
    ("osd_bg", "osd.bg.color", "osd background"),
    ("osd_text", "osd.label.text.color", "osd text"),
    ("osd_border", "osd.border.color", "osd border"),
]:
    s("color." + k, "color", "#000000", lbl, C, "labwc", tr=tr)

# ---- menus / osd (themerc) --------------------------------------------------
M = "menus"
s("menu.width_min", "int", 20, "menu min width", M, "menu", min=0, max=1000, tr="menu.width.min")
s("menu.width_max", "int", 200, "menu max width", M, "menu", min=0, max=2000, tr="menu.width.max")
s("menu.item_pad_x", "int", 7, "item padding x", M, "menu", min=0, max=60, tr="menu.items.padding.x")
s("menu.item_pad_y", "int", 4, "item padding y", M, "menu", min=0, max=60, tr="menu.items.padding.y")
s("menu.border_width", "int", 1, "menu border", M, "menu", min=0, max=10, tr="menu.border.width")
s("menu.overlap_x", "int", 0, "submenu overlap x", M, "menu", min=-100, max=100, tr="menu.overlap.x")
s("menu.overlap_y", "int", 0, "submenu overlap y", M, "menu", min=-100, max=100, tr="menu.overlap.y")
s("osd.border_width", "int", 1, "osd border", M, "osd", min=0, max=20, tr="osd.border.width")

# ---- focus / snapping / placement / resistance -----------------------------
B = "behavior"
s("focus.follow_mouse", "bool", False, "focus follows mouse", B, "focus", rc="focus/followMouse")
s("focus.follow_mouse_requires_movement", "bool", True, "...only when the mouse moves", B, "focus", rc="focus/followMouseRequiresMovement")
s("focus.raise_on_focus", "bool", False, "raise window when focused", B, "focus", rc="focus/raiseOnFocus")
s("focus.raise_delay", "int", 0, "raise delay (ms)", B, "focus", min=0, max=5000, rc="focus/raiseOnFocusDelay")

s("snap.inner", "int", 1, "snap range, inner edges (px)", B, "snapping", min=0, max=200, rc="snapping/range/inner")
s("snap.outer", "int", 1, "snap range, outer edges (px)", B, "snapping", min=0, max=200, rc="snapping/range/outer")
s("snap.corner_range", "int", 50, "corner range (px)", B, "snapping", min=0, max=400, rc="snapping/cornerRange")
s("snap.overlay", "bool", True, "show snap overlay", B, "snapping", rc="snapping/overlay/enabled")
s("snap.overlay_placement", "enum", "above", "overlay placement", B, "snapping", options=["above", "below"], rc="snapping/overlay/placement")
s("snap.overlay_delay_inner", "int", 500, "overlay delay, inner (ms)", B, "snapping", min=0, max=5000, rc="snapping/overlay/delay/inner")
s("snap.overlay_delay_outer", "int", 500, "overlay delay, outer (ms)", B, "snapping", min=0, max=5000, rc="snapping/overlay/delay/outer")
s("snap.top_maximize", "bool", True, "maximize when dragged to top", B, "snapping", rc="snapping/topMaximize")
s("snap.notify_client", "enum", "always", "tell client about snapping", B, "snapping", options=["always", "region", "edge", "never"], rc="snapping/notifyClient")

s("place.policy", "enum", "center", "new window placement", B, "placement", options=["center", "automatic", "cursor", "cascade"], rc="placement/policy")
s("place.cascade_x", "int", 40, "cascade offset x", B, "placement", min=0, max=500, rc="placement/cascadeOffset/x")
s("place.cascade_y", "int", 40, "cascade offset y", B, "placement", min=0, max=500, rc="placement/cascadeOffset/y")

s("resist.screen_edge", "int", 20, "screen edge resistance", B, "resistance", min=-1000, max=1000, rc="resistance/screenEdgeStrength")
s("resist.window_edge", "int", 20, "window edge resistance", B, "resistance", min=-1000, max=1000, rc="resistance/windowEdgeStrength")
s("resist.unsnap", "int", 20, "unsnap threshold", B, "resistance", min=0, max=1000, rc="resistance/unSnapThreshold")
s("resist.unmaximize", "int", 150, "unmaximize threshold", B, "resistance", min=0, max=1000, rc="resistance/unMaximizeThreshold")

s("switcher.preview", "bool", True, "alt-tab live preview", B, "alt-tab", rc="windowSwitcher@preview")
s("switcher.outlines", "bool", True, "alt-tab outlines", B, "alt-tab", rc="windowSwitcher@outlines")
s("switcher.unshade", "bool", True, "unshade windows while switching", B, "alt-tab", rc="windowSwitcher@unshade")
s("switcher.order", "enum", "focus", "alt-tab order", B, "alt-tab", options=["focus", "age"], rc="windowSwitcher@order")
s("switcher.show", "bool", True, "show alt-tab osd", B, "alt-tab", rc="windowSwitcher/osd@show")
s("switcher.style", "enum", "classic", "alt-tab style", B, "alt-tab", options=["classic", "thumbnail"], rc="windowSwitcher/osd@style")
s("switcher.output", "enum", "all", "alt-tab on which outputs", B, "alt-tab", options=["all", "focused", "pointer", "keyboard"], rc="windowSwitcher/osd@output")

# ---- workspaces / input / core ---------------------------------------------
K = "workspaces"
s("workspaces.count", "int", 8, "number of workspaces", K, "workspaces", min=1, max=32, always=True)
s("workspaces.names", "list", [], "workspace names (blank = ws1, ws2...)", K, "workspaces")
s("workspaces.initial", "int", 1, "starting workspace", K, "workspaces", min=1, max=32, rc="desktops/initial")
s("workspaces.popup_time", "int", 1000, "switch popup time (ms, 0 = none)", K, "workspaces", min=0, max=10000, rc="desktops/popupTime")
s("workspaces.prefix", "str", "", "popup name prefix", K, "workspaces", rc="desktops/prefix")

I = "input"
s("input.repeat_rate", "int", 25, "key repeat rate", I, "keyboard", min=1, max=200, rc="keyboard/repeatRate")
s("input.repeat_delay", "int", 600, "key repeat delay (ms)", I, "keyboard", min=50, max=3000, rc="keyboard/repeatDelay")
s("input.double_click", "int", 500, "double click time (ms)", I, "mouse", min=50, max=2000, rc="mouse/doubleClickTime")
s("input.natural_scroll", "bool", False, "natural scrolling", I, "pointer", rc="dev:naturalScroll")
s("input.tap", "bool", True, "tap to click", I, "pointer", rc="dev:tap")
s("input.pointer_speed", "float", 0.0, "pointer speed (-1 to 1)", I, "pointer", min=-1.0, max=1.0, rc="dev:pointerSpeed")
s("input.accel_profile", "enum", "adaptive", "acceleration profile", I, "pointer", options=["adaptive", "flat"], rc="dev:accelProfile")

Y = "system"
s("core.adaptive_sync", "enum", "no", "adaptive sync", Y, "display", options=["no", "yes", "fullscreen"], rc="core/adaptiveSync")
s("core.allow_tearing", "enum", "no", "allow tearing", Y, "display", options=["no", "yes", "fullscreen", "fullscreenForced"], rc="core/allowTearing")
s("core.reuse_output_mode", "bool", False, "reuse output mode", Y, "display", rc="core/reuseOutputMode")
s("core.xwayland_persistence", "bool", False, "keep xwayland running", Y, "display", rc="core/xwaylandPersistence")
s("core.primary_selection", "bool", True, "primary selection (middle-click paste)", Y, "display", rc="core/primarySelection")

# ---- bars (waybar) ----------------------------------------------------------
R = "bars"
for n in ("top", "bottom"):
    s(f"bar.{n}.enabled", "bool", True, f"{n} bar enabled", R, n)
    s(f"bar.{n}.height", "int", 28, f"{n} bar height", R, n, min=12, max=200)
    s(f"bar.{n}.position", "enum", n, f"{n} bar position", R, n, options=["top", "bottom", "left", "right"])
    s(f"bar.{n}.layer", "enum", "top", f"{n} bar layer", R, n, options=["background", "bottom", "top", "overlay"])
    for side in ("left", "center", "right"):
        s(f"bar.{n}.modules_{side}", "list", None, f"{n} bar, {side} modules", R, n)
s("bar.font_family", "str", "Sans", "bar font", R, "text")
s("bar.font_size", "int", 12, "bar font size (px)", R, "text", min=6, max=40)
s("ui.lowercase", "bool", True, "lowercase date", R, "text")
s("clock.format", "str", "%H:%M:%S", "clock format (strftime)", R, "modules")
s("date.format", "str", "%a %d %b", "date format (strftime)", R, "modules")
s("cpu.format", "str", "cpu {usage}%", "cpu label", R, "modules")
s("cpu.interval", "int", 2, "cpu refresh (s)", R, "modules", min=1, max=60)
s("memory.format", "str", "mem {percentage}%", "memory label", R, "modules")
s("memory.interval", "int", 5, "memory refresh (s)", R, "modules", min=1, max=60)
s("tray.icon_size", "int", 16, "tray icon size", R, "modules", min=8, max=64)
s("tray.spacing", "int", 6, "tray spacing", R, "modules", min=0, max=40)
s("taskbar.icon_size", "int", 26, "taskbar icon size", R, "modules", min=8, max=96)
s("taskbar.custom", "bool", True, "hde taskbar (right-click menu, pinned apps) instead of waybar's", R, "modules")
s("workspaces.active_only", "bool", True, "bar shows only the active workspace", R, "modules")

# ---- raw escape hatches: anything the schema doesn't know yet --------------
X = "raw"
s("raw.rc_xml", "text", "", "extra rc.xml (children of <labwc_config>)", X, "raw")
s("raw.themerc", "text", "", "extra themerc-override lines", X, "raw")
s("raw.css", "text", "", "extra waybar css (appended last)", X, "raw")
s("raw.waybar_json", "text", "", 'extra waybar json: {"top": {...}, "bottom": {...}}', X, "raw")

# ---- appearance (the appearance page itself is hand-built in hde-settings; this key is just stored here)
s("appearance.animation", "bool", True, "animate theme changes", "appearance", "animation")

# ---- wallpaper: file name (built in, ~/Pictures/wallpapers) or full path; per monitor: wallpaper.output.<name>
WP = "wallpaper"
s("wallpaper.file", "str", "default-wp.png", "wallpaper (file name or full path; images and mp4/webm/gif video)", WP, "all monitors")
s("wallpaper.fit", "enum", "fill", "how it fits a landscape monitor", WP, "fit", options=["fill", "fit", "stretch", "center", "tile"])
s("wallpaper.fit_portrait", "enum", "fill", "how it fits a vertical monitor", WP, "fit", options=["fill", "fit", "stretch", "center", "tile"])
s("wallpaper.bg", "color", "#000000", "bars colour (fit / center)", WP, "fit")

PAGES = [W, C, M, B, K, I, Y, R, WP, X]
HEX = re.compile(r"^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$")


def coerce(key, v):
    e = BY_KEY[key]
    t = e["type"]
    if t == "bool":
        if isinstance(v, bool):
            return v
        x = str(v).strip().lower()
        if x in ("1", "true", "yes", "on"):
            return True
        if x in ("0", "false", "no", "off"):
            return False
        raise ValueError(f"{key}: expected yes/no, got {v!r}")
    if t in ("int", "float"):
        try:
            n = int(v) if t == "int" else float(v)
        except (TypeError, ValueError):
            raise ValueError(f"{key}: expected a number, got {v!r}")
        if "min" in e and n < e["min"] or "max" in e and n > e["max"]:
            raise ValueError(f"{key}: {n} outside {e.get('min')}..{e.get('max')}")
        return n
    if t == "enum":
        v = str(v)
        if v not in e["options"]:
            raise ValueError(f"{key}: must be one of {', '.join(e['options'])}")
        return v
    if t == "color":
        v = str(v).strip()
        if not HEX.match(v):
            raise ValueError(f"{key}: expected #rrggbb, got {v!r}")
        return v.lower()
    if t == "list":
        if isinstance(v, str):
            v = [x.strip() for x in v.split(",") if x.strip()]
        return [str(x) for x in v]
    return str(v)


def flatten(d, prefix=""):
    out = {}
    for k, v in d.items():
        p = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            out.update(flatten(v, p))
        else:
            out[p] = v
    return out


def load_toml(path):
    try:
        with open(path, "rb") as f:
            return flatten(tomllib.load(f))
    except FileNotFoundError:
        return {}


def theme_pack(name):
    """theme.conf (KEY=VALUE) -> schema keys."""
    m = {"RADIUS": "window.corner_radius", "FONT_SIZE": "font.size", "FONT_WEIGHT": "font.weight", "FONT_NAME": "font.name", "WALLPAPER": "wallpaper.file"}
    out = {}
    try:
        for line in open(f"{ROOT}/themes/{name}/theme.conf"):
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                a, b = line.split("=", 1)
                if a.strip() in m:
                    out[m[a.strip()]] = b.strip().strip('"')
    except FileNotFoundError:
        pass
    # optional richer pack: themes/<name>/pack.toml with any schema keys
    out.update(load_toml(f"{ROOT}/themes/{name}/pack.toml"))
    return out


def current_theme(user):
    if "theme.name" in user:
        return str(user["theme.name"])
    for p in (f"{STATE}/current-theme", f"{ROOT}/current-theme"):
        try: return open(p).read().strip() or "default-dark"
        except FileNotFoundError: pass
    return "default-dark"


class Config:
    def __init__(self, path=USER_CFG):
        self.path = path
        self.user = load_toml(path)
        self.theme = current_theme(self.user)
        self.pack = {k: v for k, v in theme_pack(self.theme).items() if k in BY_KEY}
        self.errors = []
        for layer in (self.pack, self.user):
            for k in list(layer):
                if k in BY_KEY:
                    try:
                        layer[k] = coerce(k, layer[k])
                    except ValueError as ex:
                        self.errors.append(str(ex))
                        del layer[k]

    def explicit(self, k):
        return k in self.user or k in self.pack

    def get(self, k):
        if k in self.user:
            return self.user[k]
        if k in self.pack:
            return self.pack[k]
        return BY_KEY[k]["default"]

    def source(self, k):
        return "user" if k in self.user else "theme" if k in self.pack else "default"

    def dynamic(self, prefix):
        p = prefix + "."
        return {k[len(p):]: v for k, v in self.user.items() if k.startswith(p)}

    # ---- writing -----------------------------------------------------------
    def _retheme(self):
        """the theme (and its pack values) must follow theme.name the moment it changes, not on the next start"""
        self.theme = current_theme(self.user)
        self.pack = {k: v for k, v in theme_pack(self.theme).items() if k in BY_KEY}
        for k in list(self.pack):
            try:
                self.pack[k] = coerce(k, self.pack[k])
            except ValueError as ex:
                self.errors.append(str(ex))
                del self.pack[k]

    def set(self, k, v):
        if k in BY_KEY:
            self.user[k] = coerce(k, v)
        elif k.startswith(("keybinds.", "rules.", "wallpaper.output.", "wallpaper.output_fit.")) or k == "theme.name":
            self.user[k] = str(v)
        else:
            raise KeyError(f"unknown setting {k!r} (try: hde-config list)")
        if k == "theme.name":
            self._retheme()

    def reset(self, k):
        self.user.pop(k, None)
        if k == "theme.name":
            self._retheme()

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tables = {}
        for k, v in self.user.items():
            if k.startswith(("keybinds.", "rules.")):
                sec, name = k.split(".", 1)
            elif "." in k:
                sec, name = k.rsplit(".", 1)
            else:
                sec, name = "", k
            tables.setdefault(sec, {})[name] = v

        def val(v):
            if isinstance(v, bool):
                return "true" if v else "false"
            if isinstance(v, (int, float)):
                return repr(v)
            if isinstance(v, list):
                return "[" + ", ".join(json.dumps(x, ensure_ascii=False) for x in v) + "]"
            return json.dumps(str(v), ensure_ascii=False)

        def key(n):
            return n if re.fullmatch(r"[A-Za-z0-9_-]+", n) else json.dumps(n)

        out = ["# hde user settings. edit by hand or with: hde-config set <key> <value>", ""]
        for sec in sorted(tables, key=lambda x: (x != "", x)):
            if sec:
                out.append("[" + ".".join(key(p) for p in sec.split(".")) + "]")
            for n in sorted(tables[sec]):
                out.append(f"{key(n)} = {val(tables[sec][n])}")
            out.append("")
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            f.write("\n".join(out))
        os.replace(tmp, self.path)


def schema_json():
    return json.dumps(dict(pages=PAGES, settings=SCHEMA), indent=1)
