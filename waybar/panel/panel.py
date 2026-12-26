#!/usr/bin/python3
"""Control panel opened from Waybar. Running it again closes it.

Starting Python and GTK takes a moment, so the panel stays running while hidden.
Hyprland starts it with --gapplication-service, and Waybar shows or hides it over
D-Bus. Restart it to apply changes to this file or to the stylesheets. Its parts
are turned on and off in ../components.toml, which is read again when it changes.

Dependencies: python-gobject, gtk-layer-shell, wpctl, brightnessctl, mako, systemd
"""
# The shebang is absolute because pyenv's python doesn't have python-gobject

import json
import pwd
import os
import shutil
import subprocess
import sys
import time
import tomllib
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
COMPONENTS = HERE.parent / "components.toml"
HOME = Path.home()
WIDTH = 350

VOLUME_LIMIT = 30  # same limit as the volume keys
LOG_OUT = "command -v hyprshutdown >/dev/null 2>&1 && hyprshutdown || hyprctl dispatch 'hl.dsp.exit()'"
KEEP_AWAKE = "panel-keep-awake"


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


# Keep-awake runs as a user service, so it survives the panel closing and its
# state can be read back the next time it opens.
def unit_active(unit):
    return run("systemctl", "--user", "is-active", "-q", unit)[0]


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


def toggle_keep_awake():
    if unit_active(KEEP_AWAKE):
        run("systemctl", "--user", "stop", KEEP_AWAKE)
    else:
        run(
            "systemd-run", "--user", "-q", "--collect", f"--unit={KEEP_AWAKE}",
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
        # No parent means the panel was rebuilt while the value was being read
        if time.monotonic() - self.changed_at < 1 or not self.scale.get_parent():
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
        self.timers = []
        self.components = {}
        self.components_changed = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.hold()  # keep running while hidden
        provider = Gtk.CssProvider()
        provider.load_from_path(str(HERE / "panel.css"))
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_USER
        )
        self.load_components()
        self.build()

    def load_components(self):
        """Returns whether components.toml changed. Keeps the old settings if it is broken."""
        try:
            changed = COMPONENTS.stat().st_mtime_ns
            if changed == self.components_changed:
                return False
            self.components_changed = changed
            self.components = tomllib.loads(COMPONENTS.read_text()).get("panel", {})
        except (OSError, ValueError) as error:
            print(f"components.toml not applied: {error}", file=sys.stderr)
            return False
        return True

    def enabled(self, *path):
        """Whether a part is turned on. Parts that aren't listed are on."""
        setting = self.components
        for key in path:
            if isinstance(setting, dict):
                setting = setting.get(key, True)
        return bool(setting)

    def do_activate(self):
        if self.window.get_visible():
            self.close()
        else:
            self.open()

    def open(self):
        if self.load_components():
            self.window.destroy()
            self.build()
        self.last_cpu = cpu_times()
        # Only runs while the panel is open
        for seconds, update in (
            (1, self.update_clock),
            (60, self.update_nepali_date),
            (2, self.update_meters),
            (3, self.refresh),
            (1, self.sync_sliders),
        ):
            update()
            self.timers.append(GLib.timeout_add_seconds(seconds, update))
        GLib.timeout_add(400, lambda: self.update_meters() and False)
        self.window.set_focus(None)
        self.window.show()

    def close(self):
        self.window.hide()
        while self.timers:
            GLib.source_remove(self.timers.pop())
        # Don't reopen on a "Shut down?" question
        if self.stack:
            self.stack.set_visible_child_full("main", Gtk.StackTransitionType.NONE)
        return True

    def build(self):
        self.toggles, self.sliders, self.bars, self.stack = [], [], {}, None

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
        window.connect("button-press-event", lambda *_: self.close())
        window.connect("key-press-event", self.on_key)
        window.connect("delete-event", lambda *_: self.close())

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, name="panel")
        content.set_size_request(WIDTH, -1)
        for section in (
            self.clock(),
            self.profile_and_power(),
            self.toggle_row(),
            self.slider_rows(),
            self.meters(),
        ):
            if section:
                content.pack_start(section, False, False, 0)

        catcher = Gtk.EventBox(halign=Gtk.Align.END, valign=Gtk.Align.START)
        catcher.connect("button-press-event", lambda *_: True)
        catcher.add(content)
        window.add(catcher)
        catcher.show_all()

    def on_key(self, _window, event):
        if event.keyval == Gdk.KEY_Escape:
            self.close()
        return False

    def button(self, icon, tooltip, action, *classes):
        button = add_class(Gtk.Button(label=icon), "tile", *classes)
        button.set_tooltip_text(tooltip)
        button.connect("clicked", lambda *_: action())
        return button

    def launch(self, command, delay=0.0):
        """Closes the panel and starts a command, optionally once it is gone."""
        spawn(f"sleep {delay}; {command}" if delay else command)
        self.close()

    # Date and time

    def clock(self):
        def column(xalign, *names):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
            labels = [add_class(Gtk.Label(xalign=xalign), name) for name in names]
            for label in labels:
                box.add(label)
            return box, *labels

        left, self.time, self.date = column(0, "big", "date")
        right, self.nepali_day, self.nepali_month = column(1, "big", "date")
        row = Gtk.Box()
        if self.enabled("clock"):
            row.pack_start(left, True, True, 0)
        if self.enabled("nepali-date"):
            row.pack_end(right, False, False, 0)
        return card(row) if row.get_children() else None

    def update_clock(self):
        self.time.set_text(time.strftime("%H:%M"))
        self.date.set_text(time.strftime("%A, %B %-d, %Y"))
        return True

    def update_nepali_date(self):
        def read():
            # Prints "year month day", or nothing while the date is unavailable
            try:
                year, month, day = json.loads(run(str(SCRIPTS / "waybar-nepalidate.sh"))[1])["text"].split()
            except (ValueError, KeyError):
                year = month = day = ""
            GLib.idle_add(self.nepali_day.set_text, day)
            GLib.idle_add(self.nepali_month.set_text, f"{month} {year}")

        if self.enabled("nepali-date"):
            self.workers.submit(read)
        return True

    # Profile and power

    def profile(self):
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
        return profile

    def power_buttons(self, orientation):
        power = Gtk.Box(orientation=orientation, spacing=6, homogeneous=True)
        for key, icon, label, command in (
            ("shutdown", "󰐥", "Shut down", "systemctl poweroff"),
            ("restart", "󰜉", "Restart", "systemctl reboot"),
            ("logout", "󰍃", "Log out", LOG_OUT),
        ):
            if self.enabled("power", key):
                power.add(self.button(icon, label, lambda a=label, c=command: self.ask_first(a, c), "power"))
        if self.enabled("power", "suspend"):
            power.add(self.button("󰤄", "Suspend", lambda: self.launch("systemctl suspend"), "power"))
        return power if power.get_children() else None

    def profile_and_power(self):
        # Without the profile, the power buttons take its place in a row
        if self.enabled("profile"):
            main, power = self.profile(), self.power_buttons(Gtk.Orientation.VERTICAL)
        else:
            main, power = self.power_buttons(Gtk.Orientation.HORIZONTAL), None
        if not main:
            return None

        self.question = Gtk.Label(name="name")
        self.confirm = add_class(Gtk.Button(), "tile", "danger")
        self.confirm.connect("clicked", lambda *_: self.launch(self.pending))
        cancel = add_class(Gtk.Button(label="Cancel"), "tile")
        cancel.connect("clicked", lambda *_: self.stack.set_visible_child_name("main"))
        answers = Gtk.Box(spacing=8, homogeneous=True)
        answers.add(cancel)
        answers.add(self.confirm)
        ask = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, valign=Gtk.Align.CENTER)
        ask.add(self.question)
        ask.add(answers)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.stack.add_named(main, "main")
        self.stack.add_named(ask, "confirm")

        row = Gtk.Box(spacing=8)
        row.pack_start(card(self.stack), True, True, 0)
        if power:
            row.pack_start(card(power), False, False, 0)
        return row

    def ask_first(self, label, command):
        self.pending = command
        self.question.set_text(f"{label}?")
        self.confirm.set_label(label)
        self.stack.set_visible_child_name("confirm")

    # Toggles

    def toggle_row(self):
        mute = lambda device: lambda: run("wpctl", "set-mute", device, "toggle")  # noqa: E731
        sink, source = "@DEFAULT_AUDIO_SINK@", "@DEFAULT_AUDIO_SOURCE@"
        row = Gtk.Box(spacing=8, homogeneous=True)
        for key, icon_on, icon_off, state, action in (
            ("wifi", "󰖩", "󰖪", wifi_state, None),
            ("notifications", "󰂚", "󰂛", notification_state, lambda: run("makoctl", "mode", "-t", "do-not-disturb")),
            ("sound", "󰕾", "󰖁", lambda: volume_state(sink, "Sound"), mute(sink)),
            ("microphone", "󰍬", "󰍭", lambda: volume_state(source, "Microphone"), mute(source)),
            ("keep-awake", "󰅶", "󰛊", keep_awake_state, toggle_keep_awake),
            ("tailscale", "󰖂", "󰖂", tailscale_state, None),
        ):
            if not self.enabled("toggles", key):
                continue
            button = self.button(icon_off, "", lambda a=action: self.toggle(a))
            row.add(button)
            self.toggles.append((button, icon_on, icon_off, state))
            if key == "wifi":  # opens the network list instead of toggling
                button.connect("clicked", lambda *_: self.launch(str(SCRIPTS / "waybar-wifi.sh"), 0.2))
        return card(row) if self.toggles else None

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

    def read_toggle(self, button, icon_on, icon_off, state):
        on, tooltip = state()

        def show():
            button.set_label(icon_on if on else icon_off)
            button.set_tooltip_text(tooltip)
            set_class(button, "on", on)

        GLib.idle_add(show)

    # Sliders

    def slider_rows(self):
        grid = Gtk.Grid(row_spacing=12, column_spacing=12)
        self.sliders = [
            Slider(self.workers, *options)
            for key, *options in (
                ("brightness", "󰃠", "Brightness", 5, 100, read_brightness, write_brightness, brightness_text),
                ("volume", "󰕾", "Volume", 0, VOLUME_LIMIT, read_volume, write_volume, volume_text),
            )
            if self.enabled("sliders", key)
        ]
        for i, slider in enumerate(self.sliders):
            for column, widget in enumerate((slider.icon, slider.scale, slider.value)):
                grid.attach(widget, column, i, 1, 1)
        return card(grid) if self.sliders else None

    def sync_sliders(self):
        for slider in self.sliders:
            self.workers.submit(slider.sync)
        return True

    # Meters

    def meters(self):
        grid = Gtk.Grid(row_spacing=10, column_spacing=12)
        rows = [
            ("cpu", "cpu", "󰍛", "CPU"),
            ("memory", "ram", "󰘚", "Memory"),
            ("system-disk", "/", "󰋊", "System disk"),
        ]
        # Only worth its own meter when it is a separate partition
        if os.stat("/home").st_dev != os.stat("/").st_dev:
            rows.append(("home-disk", "/home", "󱂵", "Home disk"))
        rows = [row[1:] for row in rows if self.enabled("meters", row[0])]
        for i, (key, icon, name) in enumerate(rows):
            bar = Gtk.ProgressBar(hexpand=True, valign=Gtk.Align.CENTER)
            value = add_class(Gtk.Label(xalign=1, width_chars=12), "value")
            label = Gtk.Label(label=icon)
            label.set_tooltip_text(name)
            for column, widget in enumerate((label, bar, value)):
                grid.attach(widget, column, i, 1, 1)
            self.bars[key] = bar, value

        return card(grid) if self.bars else None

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
            if key in self.bars:
                bar, value = self.bars[key]
                bar.set_fraction(fraction)
                value.set_text(text)
        return True


if __name__ == "__main__":
    Panel().run(sys.argv)
