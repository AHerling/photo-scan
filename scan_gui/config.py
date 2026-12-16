"""Persistent settings: last device, output directories, saved presets.

Stored as JSON in ~/.config/scan-gui/config.json. Tolerant by design:
a missing or corrupt file, or a value of the wrong type, silently falls
back to the defaults.
"""

import json
import os
from pathlib import Path

APP_CONFIG_DIR = Path.home() / ".config" / "scan-gui"
CONFIG_PATH = APP_CONFIG_DIR / "config.json"

DEFAULTS: dict = {
    "last_device": None,                       # device name from scanimage -L
    "raw_dir": str(Path.home()),               # scans (and photos) land in the home dir
    "presets": {},                             # M2: name -> {option: value}
}


def load_config() -> dict:
    cfg = {**DEFAULTS, "presets": {}}
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return cfg
    if not isinstance(data, dict):
        return cfg
    for key in ("last_device", "raw_dir"):
        if isinstance(data.get(key), str) and data[key]:
            cfg[key] = data[key]
    if isinstance(data.get("presets"), dict):
        cfg["presets"] = {
            name: values
            for name, values in data["presets"].items()
            if isinstance(values, dict)
        }
    return cfg


def save_config(cfg: dict) -> None:
    APP_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    # Write aside and swap, so a crash cannot leave half a file behind.
    temporary = CONFIG_PATH.with_name(CONFIG_PATH.name + ".tmp")
    temporary.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, CONFIG_PATH)
