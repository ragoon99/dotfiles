#!/usr/bin/python3
"""Turns components.toml into Waybar module lists and prints the resulting file.

Waybar's config includes this script's output, so it runs on every load and
reload. If components.toml has a mistake, the last working lists are kept.
"""

import json
import os
import subprocess
import tomllib
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent / "components.toml"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "waybar"
RESULT = CACHE / "components.json"


def module_lists():
    bar = tomllib.loads(SOURCE.read_text())["bar"]
    left, center, right, system = (
        [name for name, on in bar.get(section, {}).items() if on]
        for section in ("left", "center", "right", "system")
    )
    if not system:  # an empty group would leave an empty pill
        left, center, right = ([n for n in side if n != "group/system"] for side in (left, center, right))
    return {
        "modules-left": left,
        "modules-center": center,
        "modules-right": right,
        "group/system": {"modules": system},
    }


try:
    lists = json.dumps(module_lists(), indent=2)
    CACHE.mkdir(parents=True, exist_ok=True)
    RESULT.write_text(lists)
except (OSError, ValueError, KeyError, AttributeError) as error:
    try:
        subprocess.Popen(
            ["notify-send", "Waybar: components.toml not applied", str(error)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        pass
print(RESULT)
