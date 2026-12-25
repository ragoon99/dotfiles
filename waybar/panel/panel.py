#!/usr/bin/python3
"""Control panel opened from Waybar. Running it again closes it.

Dependencies: python-gobject, gtk-layer-shell, wpctl, brightnessctl, mako,
systemd, wf-recorder, grim, slurp, swappy
"""
# The shebang is absolute because pyenv's python doesn't have python-gobject

import json
import pwd
import os
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import gi

# Layer shell needs Wayland, but the session defaults GTK apps to X11. Launched
# apps still get the original environment.
SESSION_ENV = dict(os.environ)
os.environ["GDK_BACKEND"] = "wayland"

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, GLib, Gtk, GtkLayerShell  # noqa: E402

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"
HOME = Path.home()
WIDTH = 350

BROWSER = "chromium"
TERMINAL = "ghostty"
SEARCH = "rofi -show combi"
VOLUME_LIMIT = 30  # same limit as the volume keys
CALCULATOR = "rofi -show calc -modi calc -no-show-match -no-sort"
SCREENSHOT = 'grim -g "$(slurp)" - | swappy -f -'
LOG_OUT = "command -v hyprshutdown >/dev/null 2>&1 && hyprshutdown || hyprctl dispatch 'hl.dsp.exit()'"
FOLDERS = [
    ("󰉍", "Downloads", HOME / "Downloads"),
    ("󱧶", "Documents", HOME / "Documents"),
    ("󱧺", "Videos", HOME / "Videos"),
    ("󰉏", "Pictures", HOME / "Pictures"),
    ("󱁿", "Dotfiles", HOME / "dotfiles"),
    ("󱂵", "Home", HOME),
]
KEEP_AWAKE = "panel-keep-awake"
RECORDING = "panel-recording"
# The unit's description holds the file name. Very short recordings can end up
# empty, because wf-recorder needs a few seconds to start.
STOP_RECORDING = f"""
file=$(systemctl --user show -P Description {RECORDING})
systemctl --user stop {RECORDING}
if [ -s "$file" ]; then
	notify-send "Recording saved" "$file"
else
	notify-send "Nothing was recorded" "The recording was stopped before it got going."
fi
"""


def run(*cmd):
    """Runs a short command and returns (succeeded, output)."""
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        return done.returncode == 0, done.stdout
    except (OSError, subprocess.TimeoutExpired):
        return False, ""


def spawn(command):
    """Starts a shell command that outlives the panel."""
    subprocess.Popen(
        ["sh", "-c", command],
        env=SESSION_ENV,
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


# Keep-awake and recording run as user services, so they survive the panel
# closing and their state can be read back the next time it opens.
def unit_active(unit):
    return run("systemctl", "--user", "is-active", "-q", unit)[0]


def start_unit(unit, *cmd, options=()):
    run("systemd-run", "--user", "-q", "--collect", f"--unit={unit}", *options, *cmd)


def wifi_state():
    for wireless in Path("/sys/class/net").glob("*/wireless"):
        if (wireless.parent / "operstate").read_text().strip() == "up":
            return True, "Wi-Fi: connected"
    return False, "Wi-Fi: not connected"


def notification_state():
    on = "do-not-disturb" not in run("makoctl", "mode")[1].split()
    return on, "Notifications: on" if on else "Notifications: muted"


def volume_state(device, label):
    ok, out = run("wpctl", "get-volume", device)
    on = ok and "MUTED" not in out
    return on, f"{label}: {'on' if on else 'muted'}"


def keep_awake_state():
    on = unit_active(KEEP_AWAKE)
    return on, "Keep awake: on" if on else "Keep awake: off"


def tailscale_state():
    try:
        status = json.loads(run(str(SCRIPTS / "waybar-tailscale.sh"))[1])
        return status["class"] == "connected", status["tooltip"]
    except (ValueError, KeyError):
        return False, "Tailscale: unknown"


def recording_state():
    on = unit_active(RECORDING)
    return on, "Stop recording" if on else "Record the screen"


def toggle_keep_awake():
    if unit_active(KEEP_AWAKE):
        run("systemctl", "--user", "stop", KEEP_AWAKE)
    else:
        start_unit(
            KEEP_AWAKE,
            "systemd-inhibit", "--what=idle", "--who=Panel", "--why=Keep awake", "sleep", "infinity",
        )


# Slider positions are 0-100. Brightness follows a square curve, because a linear
# one crams all the dark levels into the first few steps.
def read_brightness():
    ok, out = run("brightnessctl", "-m")
    try:
        raw, _, highest = out.split(",")[2:5]
        level = int(raw) / int(highest)
    except (IndexError, ValueError):
        return None
    return level**0.5 * 100, brightness_text(level**0.5 * 100)


@lru_cache
def highest_brightness():
    return int(run("brightnessctl", "max")[1])


def write_brightness(position):
    run("brightnessctl", "-q", "set", str(round((position / 100) ** 2 * highest_brightness())))


def brightness_text(position):
    return f"{(position / 100) ** 2:.0%}"


def read_volume():
    ok, out = run("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@")
    try:
        level = float(out.split()[1]) * 100
    except (IndexError, ValueError):
        return None
    return level, "muted" if "MUTED" in out else volume_text(level)


def write_volume(position):
    run("wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{position:.0f}%")


def volume_text(position):
    return f"{position:.0f}%"


def cpu_times():
    fields = [int(n) for n in Path("/proc/stat").read_text().splitlines()[0].split()[1:9]]
    return sum(fields), fields[3] + fields[4]


def ram():
    info = dict(line.split(":") for line in Path("/proc/meminfo").read_text().splitlines())
    total, free = (int(info[key].split()[0]) / 1024**2 for key in ("MemTotal", "MemAvailable"))
    return total - free, total


def add_class(widget, *names):
    for name in names:
        widget.get_style_context().add_class(name)
    return widget


def set_class(widget, name, enabled):
    context = widget.get_style_context()
    (context.add_class if enabled else context.remove_class)(name)


def card(child, **pack):
    box = add_class(Gtk.Box(**pack), "card")
    box.pack_start(child, True, True, 0)
    return box


class Slider:
    """A labelled slider that applies its value while it is being dragged."""

    def __init__(self, workers, icon, name, lowest, highest, read, write, text):
        self.workers, self.read, self.write, self.text = workers, read, write, text
        self.wanted = None
        self.writing = False
        self.changed_at = 0.0

        self.icon = Gtk.Label(label=icon)
        self.icon.set_tooltip_text(name)
        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lowest, highest, 1)
        self.scale.set_draw_value(False)
        self.scale.set_hexpand(True)
        self.scale.set_valign(Gtk.Align.CENTER)
        self.value = add_class(Gtk.Label(xalign=1, width_chars=6), "value")
        self.handler = self.scale.connect("value-changed", self.on_change)

    def on_change(self, scale):
        self.wanted = scale.get_value()
        self.changed_at = time.monotonic()
        self.value.set_text(self.text(self.wanted))
        if not self.writing:
            self.writing = True
            self.workers.submit(self.apply)

    def apply(self):
        # One value at a time, always the newest, so fast drags can't pile up
        while self.wanted is not None:
            position, self.wanted = self.wanted, None
            self.write(position)
        self.writing = False

    def sync(self):
        """Follows changes made elsewhere, such as with the media keys."""
        state = self.read()
        if state:
            GLib.idle_add(self.show, *state)

    def show(self, position, text):
        if time.monotonic() - self.changed_at < 1:
            return
        with self.scale.handler_block(self.handler):
            self.scale.set_value(position)
        self.value.set_text(text)


class Panel(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="dotfiles.waybar.panel")
        self.window = None
        self.workers = ThreadPoolExecutor(max_workers=8)
        self.toggles = []
        self.last_cpu = cpu_times()
        self.sliders = []

    def do_activate(self):
        # A second launch lands here in the running panel: close it
        if self.window:
            self.quit()
            return
        self.build()
        self.update_meters()
        self.refresh()
        self.sync_sliders()
        GLib.timeout_add(400, lambda: self.update_meters() and False)
        GLib.timeout_add_seconds(2, self.update_meters)
        GLib.timeout_add_seconds(3, self.refresh)
        GLib.timeout_add_seconds(1, self.sync_sliders)

    def build(self):
        provider = Gtk.CssProvider()
        provider.load_from_path(str(HERE / "panel.css"))
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_USER
        )

        # The window covers everything below the bar, so a click outside the
        # panel closes it
        self.window = window = Gtk.Window(application=self, name="panel-window")
        window.set_app_paintable(True)
        visual = window.get_screen().get_rgba_visual()
        if visual:
            window.set_visual(visual)
        GtkLayerShell.init_for_window(window)
        GtkLayerShell.set_namespace(window, "panel")
        GtkLayerShell.set_layer(window, GtkLayerShell.Layer.TOP)
        GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.EXCLUSIVE)
        for edge in ("TOP", "BOTTOM", "LEFT", "RIGHT"):
            GtkLayerShell.set_anchor(window, getattr(GtkLayerShell.Edge, edge), True)
        window.connect("button-press-event", lambda *_: self.quit())
        window.connect("key-press-event", self.on_key)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, name="panel")
        content.set_size_request(WIDTH, -1)
        for section in (
            self.profile_and_power(),
            self.shortcuts(),
            self.toggle_row(),
            self.slider_rows(),
            self.folders(),
            self.meters(),
        ):
            content.pack_start(section, False, False, 0)

        catcher = Gtk.EventBox(halign=Gtk.Align.END, valign=Gtk.Align.START)
        catcher.connect("button-press-event", lambda *_: True)
        catcher.add(content)
        window.add(catcher)
        window.show_all()

    def on_key(self, _window, event):
        if event.keyval == Gdk.KEY_Escape:
            self.quit()
        return False

    def button(self, icon, tooltip, action, *classes):
        button = add_class(Gtk.Button(label=icon), "tile", *classes)
        button.set_tooltip_text(tooltip)
        button.connect("clicked", lambda *_: action())
        return button

    def launch(self, command, delay=0.0):
        """Closes the panel and starts a command, optionally once it is gone."""
        spawn(f"sleep {delay}; {command}" if delay else command)
        self.quit()

    # Profile and power

    def profile_and_power(self):
        face = HOME / ".face"
        avatar = Gtk.Box(name="avatar", halign=Gtk.Align.CENTER)
        avatar.set_size_request(84, 84)
        image = face if face.exists() else Path("/usr/share/pixmaps/archlinux-logo.svg")
        style = Gtk.CssProvider()
        style.load_from_data(f'#avatar {{ background-image: url("{image.as_uri()}"); }}'.encode())
        avatar.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        set_class(avatar, "photo", face.exists())

        user = pwd.getpwuid(os.getuid())
        name = Gtk.Label(label=user.pw_gecos.split(",")[0] or user.pw_name, name="name")
        profile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, valign=Gtk.Align.CENTER)
        profile.add(avatar)
        profile.add(name)

        self.question = Gtk.Label(name="name")
        self.confirm = add_class(Gtk.Button(), "tile", "danger")
        self.confirm.connect("clicked", lambda *_: self.launch(self.pending))
        cancel = add_class(Gtk.Button(label="Cancel"), "tile")
        cancel.connect("clicked", lambda *_: self.stack.set_visible_child_name("profile"))
        answers = Gtk.Box(spacing=8, homogeneous=True)
        answers.add(cancel)
        answers.add(self.confirm)
        ask = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, valign=Gtk.Align.CENTER)
        ask.add(self.question)
        ask.add(answers)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.stack.add_named(profile, "profile")
        self.stack.add_named(ask, "confirm")

        power = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for icon, label, command in (
            ("󰐥", "Shut down", "systemctl poweroff"),
            ("󰜉", "Restart", "systemctl reboot"),
            ("󰍃", "Log out", LOG_OUT),
        ):
            power.add(self.button(icon, label, lambda a=label, c=command: self.ask_first(a, c), "power"))
        power.add(self.button("󰤄", "Suspend", lambda: self.launch("systemctl suspend"), "power"))

        row = Gtk.Box(spacing=8)
        row.pack_start(card(self.stack), True, True, 0)
        row.pack_start(card(power), False, False, 0)
        return row

    def ask_first(self, label, command):
        self.pending = command
        self.question.set_text(f"{label}?")
        self.confirm.set_label(label)
        self.stack.set_visible_child_name("confirm")

    # Shortcuts

    def shortcuts(self):
        self.record = self.button("󰑊", "Record the screen", self.toggle_recording)
        groups = (
            (
                self.button("󰊯", "Browser", lambda: self.launch(BROWSER)),
                self.button("󰆍", "Terminal", lambda: self.launch(TERMINAL)),
                self.button("󰍉", "Search", lambda: self.launch(SEARCH, 0.2)),
                self.button("󰕾", "Volume settings", lambda: self.launch("pavucontrol")),
            ),
            (
                self.button("󰄀", "Screenshot", lambda: self.launch(SCREENSHOT, 0.4)),
                self.record,
                self.button("󰌾", "Lock", lambda: self.launch("loginctl lock-session")),
                self.button("󰃬", "Calculator", lambda: self.launch(CALCULATOR, 0.2)),
            ),
        )
        row = Gtk.Box(spacing=8, homogeneous=True)
        for group in groups:
            grid = Gtk.Grid(row_spacing=8, column_spacing=8, column_homogeneous=True)
            for i, button in enumerate(group):
                button.set_hexpand(True)
                grid.attach(button, i % 2, i // 2, 1, 1)
            row.add(card(grid))
        self.toggles.append((self.record, None, None, recording_state, "recording"))
        return row

    def toggle_recording(self):
        if unit_active(RECORDING):
            self.launch(STOP_RECORDING)
            return
        file = HOME / "Videos" / time.strftime("recording-%Y%m%d-%H%M%S.mp4")
        # Interrupt instead of terminate, so wf-recorder finishes the file
        start_unit(
            RECORDING, "wf-recorder", "-f", str(file),
            options=(f"--description={file}", "--property=KillSignal=SIGINT", "--setenv=WAYLAND_DISPLAY"),
        )
        self.quit()

    # Toggles

    def toggle_row(self):
        mute = lambda device: lambda: run("wpctl", "set-mute", device, "toggle")  # noqa: E731
        sink, source = "@DEFAULT_AUDIO_SINK@", "@DEFAULT_AUDIO_SOURCE@"
        row = Gtk.Box(spacing=8, homogeneous=True)
        for icon_on, icon_off, state, action in (
            ("󰖩", "󰖪", wifi_state, None),
            ("󰂚", "󰂛", notification_state, lambda: run("makoctl", "mode", "-t", "do-not-disturb")),
            ("󰕾", "󰖁", lambda: volume_state(sink, "Sound"), mute(sink)),
            ("󰍬", "󰍭", lambda: volume_state(source, "Microphone"), mute(source)),
            ("󰅶", "󰛊", keep_awake_state, toggle_keep_awake),
            ("󰖂", "󰖂", tailscale_state, None),
        ):
            button = self.button(icon_off, "", lambda a=action: self.toggle(a))
            row.add(button)
            self.toggles.append((button, icon_on, icon_off, state, "on"))
        # Wi-Fi opens the network list instead of toggling
        self.wifi = row.get_children()[0]
        self.wifi.connect("clicked", lambda *_: self.launch(str(SCRIPTS / "waybar-wifi.sh"), 0.2))
        return card(row)

    def toggle(self, action):
        if action:
            # refresh returns True for its timer, which would repeat an idle call forever
            self.workers.submit(action).add_done_callback(
                lambda _: GLib.idle_add(lambda: self.refresh() and False)
            )

    def refresh(self):
        """Reads every toggle's state in the background, then updates its button."""
        for toggle in self.toggles:
            self.workers.submit(self.read_toggle, *toggle)
        return True

    def read_toggle(self, button, icon_on, icon_off, state, css_class):
        on, tooltip = state()

        def show():
            if icon_on:
                button.set_label(icon_on if on else icon_off)
            button.set_tooltip_text(tooltip)
            set_class(button, css_class, on)

        GLib.idle_add(show)

    # Sliders

    def slider_rows(self):
        grid = Gtk.Grid(row_spacing=12, column_spacing=12)
        self.sliders = [
            Slider(self.workers, "󰃠", "Brightness", 5, 100, read_brightness, write_brightness, brightness_text),
            Slider(self.workers, "󰕾", "Volume", 0, VOLUME_LIMIT, read_volume, write_volume, volume_text),
        ]
        for i, slider in enumerate(self.sliders):
            for column, widget in enumerate((slider.icon, slider.scale, slider.value)):
                grid.attach(widget, column, i, 1, 1)
        return card(grid)

    def sync_sliders(self):
        for slider in self.sliders:
            self.workers.submit(slider.sync)
        return True

    # Folders

    def folders(self):
        grid = Gtk.Grid(row_spacing=2, column_spacing=8, column_homogeneous=True)
        for i, (icon, name, path) in enumerate(FOLDERS):
            button = add_class(Gtk.Button(hexpand=True), "folder")
            label = Gtk.Label(xalign=0)
            label.set_text(f"{icon}  {name}")
            button.add(label)
            button.connect("clicked", lambda *_, p=path: self.launch(f"xdg-open '{p}'"))
            grid.attach(button, i % 2, i // 2, 1, 1)
        return card(grid)

    # Meters

    def meters(self):
        grid = Gtk.Grid(row_spacing=10, column_spacing=12)
        self.bars = {}
        rows = [("cpu", "󰍛", "CPU"), ("ram", "󰘚", "Memory"), ("/", "󰋊", "System disk")]
        # Only worth its own meter when it is a separate partition
        if os.stat("/home").st_dev != os.stat("/").st_dev:
            rows.append(("/home", "󱂵", "Home disk"))
        for i, (key, icon, name) in enumerate(rows):
            bar = Gtk.ProgressBar(hexpand=True, valign=Gtk.Align.CENTER)
            value = add_class(Gtk.Label(xalign=1, width_chars=12), "value")
            label = Gtk.Label(label=icon)
            label.set_tooltip_text(name)
            for column, widget in enumerate((label, bar, value)):
                grid.attach(widget, column, i, 1, 1)
            self.bars[key] = bar, value

        return card(grid)

    def update_meters(self):
        total, idle = cpu_times()
        elapsed = total - self.last_cpu[0]
        busy = 1 - (idle - self.last_cpu[1]) / elapsed if elapsed else 0
        self.last_cpu = total, idle
        used_ram, total_ram = ram()
        values = [
            ("cpu", busy, f"{busy:.0%}"),
            ("ram", used_ram / total_ram, f"{used_ram:.1f}/{total_ram:.1f} GB"),
        ]
        for mount in self.bars.keys() & {"/", "/home"}:
            disk = shutil.disk_usage(mount)
            values.append((mount, disk.used / disk.total, f"{disk.used / 1024**3:.0f}/{disk.total / 1024**3:.0f} GB"))
        for key, fraction, text in values:
            bar, value = self.bars[key]
            bar.set_fraction(fraction)
            value.set_text(text)
        return True


if __name__ == "__main__":
    Panel().run()
