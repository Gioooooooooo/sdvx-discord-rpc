"""Back up and persist EXACT Konasute key settings from the provided screenshot.

Does not change display/audio settings or modify the game executable.
The game's settings.exe / sv6c.exe must not be running during the XML edit.
"""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET

import psutil

CONFIG = Path(r"C:\Games\SOUND VOLTEX EXCEED GEAR\Resource\config\1001_cf.xml")
BACKUPS = Path(__file__).resolve().parent / "SDVX_Settings_Backups"

# The XML stores keyboard scan codes as decimal values; joystick bindings
# use offset 256. Start is T (code 20), not its existing joystick button 10.
SCREENSHOT = {
    "KeyConfigA1": 32,            # D
    "KeyConfigB1": 33,            # F
    "KeyConfigC1": 36,            # J
    "KeyConfigD1": 37,            # K
    "KeyConfigFXL1": 47,          # V
    "KeyConfigFXR1": 49,          # N
    "KeyConfigLknobLturn1": 30,   # A
    "KeyConfigLknobRturn1": 31,   # S
    "KeyConfigRknobLturn1": 38,   # L
    "KeyConfigRknobRturn1": 39,   # ;
    "KeyConfigA2": 262,           # JOY button 7
    "KeyConfigB2": 260,           # JOY button 5
    "KeyConfigC2": 261,           # JOY button 6
    "KeyConfigD2": 263,           # JOY button 8
    "KeyConfigFXL2": 290,         # JOY D-pad down
    "KeyConfigFXR2": 257,         # JOY button 2
    "KeyConfigLknobLturn2": 291,  # JOY D-pad left
    "KeyConfigLknobRturn2": 289,  # JOY D-pad right
    "KeyConfigRknobLturn2": 256,  # JOY button 1
    "KeyConfigRknobRturn2": 258,  # JOY button 3
    "KeyConfigStart": 20,         # T / Enter is fixed
}


def as_dict(data: bytes) -> dict[str, str]:
    root = ET.fromstring(data)
    result = {}
    for item in root.findall("./Parameters/KeyValuePair"):
        key = item.findtext("./Key/string")
        value = item.findtext("./Value/string")
        if key is not None:
            result[key] = value or ""
    return result


def main():
    for proc in psutil.process_iter(["name", "exe"]):
        try:
            if proc.info["name"].lower() not in ("settings.exe", "sv6c.exe"):
                continue
            if "SOUND VOLTEX EXCEED GEAR" in (proc.info["exe"] or "").upper():
                raise RuntimeError("Close the game/settings before updating saved bindings")
        except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError):
            continue

    original = CONFIG.read_bytes()
    old = as_dict(original)
    expected_keys = set(SCREENSHOT)
    assert expected_keys <= old.keys(), "Configuration is missing key fields"

    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    BACKUPS.mkdir(parents=True, exist_ok=True)
    backup = BACKUPS / f"1001_cf_before_screenshot_{stamp}.xml"
    shutil.copy2(CONFIG, backup)

    # Only change values nested under the matching Key, preserving the whole
    # XML layout and all graphics/audio values byte-for-byte.
    text = original.decode("utf-8-sig")
    changes = []
    for key, code in SCREENSHOT.items():
        pattern = rf"(<Key>\s*<string>{re.escape(key)}</string>\s*</Key>\s*<Value>\s*<string>)(\d+)(</string>)"
        hits = list(re.finditer(pattern, text))
        if len(hits) != 1:
            raise ValueError(f"Expected exactly one {key} entry, got {len(hits)}")
        match = hits[0]
        old_code = int(match.group(2))
        if old_code != code:
            changes.append((key, old_code, code))
        text = text[:match.start(2)] + str(code) + text[match.end(2):]

    revised = text.encode("utf-8")
    result = as_dict(revised)
    for key, value in SCREENSHOT.items():
        assert result[key] == str(value), f"Wrong {key} code"
    for key in old:
        if key not in SCREENSHOT:
            assert old[key] == result[key], f"Unrelated setting unexpectedly changed: {key}"
    fd, tmpname = tempfile.mkstemp(prefix="1001_cf_sdvx_", suffix=".xml", dir=str(CONFIG.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(revised)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmpname, CONFIG)
    finally:
        if os.path.exists(tmpname):
            os.unlink(tmpname)

    persisted = as_dict(CONFIG.read_bytes())
    assert persisted == result, "Readback mismatch"
    print("BACKUP:", backup)
    print("SAVED:", CONFIG)
    for key, old_code, code in changes:
        print(f"CHANGED: {key}: {old_code} -> {code}")
    print(f"VERIFIED: {len(SCREENSHOT)} exact input bindings, unchanged display/audio")


if __name__ == "__main__":
    main()
