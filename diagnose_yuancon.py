"""Read-only 15-second YuanCon knob mode test for official SDVX.

Does not send inputs, modify game, alter firmware, or need administrator access.
Rotate both knobs while this tool is active, without moving your regular mouse.
"""
import ctypes
from ctypes import wintypes
import datetime
import json
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parent
DEVICE_VID = 0x1CCF
DEVICE_PID = 0x101C
WINMM = ctypes.WinDLL("winmm")
USER32 = ctypes.WinDLL("user32")


class JOYINFOEX(ctypes.Structure):
    _fields_ = [(n, wintypes.DWORD) for n in (
        "dwSize", "dwFlags", "dwXpos", "dwYpos", "dwZpos", "dwRpos",
        "dwUpos", "dwVpos", "dwButtons", "dwButtonNumber", "dwPOV",
        "dwReserved1", "dwReserved2"
    )]


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


WINMM.joyGetNumDevs.restype = wintypes.UINT
WINMM.joyGetPosEx.argtypes = [wintypes.UINT, ctypes.POINTER(JOYINFOEX)]
WINMM.joyGetPosEx.restype = wintypes.UINT
USER32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
USER32.GetCursorPos.restype = wintypes.BOOL


def read_joy(index: int) -> dict | None:
    joy = JOYINFOEX()
    joy.dwSize = ctypes.sizeof(joy)
    joy.dwFlags = 0xFF
    if WINMM.joyGetPosEx(index, ctypes.byref(joy)):
        return None
    return {k: int(getattr(joy, "dw" + k + "pos")) for k in ["X", "Y", "Z", "R", "U", "V"]} | {"buttons": joy.dwButtons}


def main():
    import hid
    devs = hid.enumerate(DEVICE_VID, DEVICE_PID)
    gamepads = [d for d in devs if d["usage_page"] == 1 and d["usage"] == 4]
    mice = [d for d in devs if d["usage_page"] == 1 and d["usage"] == 2]
    print(f"YuanCon detected: {len(gamepads)} gamepad interface(s), {len(mice)} mouse interface(s).")
    print("Both may be listed in any mode; actual knob input matters.")
    print()
    print("Rotate the LEFT knob clockwise and counterclockwise, then the RIGHT knob.")
    print("Do not touch your normal computer mouse while testing.")
    print("Testing starts now and lasts 18 seconds.")
    print()
    axes = {}
    had_mouse = False
    delta = [0, 0]
    old_cursor = POINT()
    USER32.GetCursorPos(ctypes.byref(old_cursor))
    last_print = 0
    start = time.monotonic()
    until = start + 18
    changes = []
    while time.monotonic() < until:
        cursor = POINT()
        USER32.GetCursorPos(ctypes.byref(cursor))
        if (cursor.x, cursor.y) != (old_cursor.x, old_cursor.y):
            x, y = cursor.x - old_cursor.x, cursor.y - old_cursor.y
            delta[0] += abs(x)
            delta[1] += abs(y)
            had_mouse = True
            changes.append({"source": "cursor", "x": x, "y": y, "elapsed": round(time.monotonic() - start, 2)})
        old_cursor = cursor
        gamepad_active = False
        for index in range(min(WINMM.joyGetNumDevs(), 16)):
            state = read_joy(index)
            if state is None:
                continue
            previous = axes.get(index)
            if previous and previous != state:
                gamepad_active = True
                diff = {k: value for k, value in state.items() if value != previous[k]}
                changes.append({"source": "joy", "index": index, "changes": diff, "elapsed": round(time.monotonic() - start, 2)})
            axes[index] = state
        if time.monotonic() - last_print >= 2:
            last_print = time.monotonic()
            print(f"{18-(time.monotonic()-start):4.1f}s remaining | cursor movement X={delta[0]}, Y={delta[1]} | gamepad changed={any(c['source']=='joy' for c in changes)}", flush=True)
        time.sleep(0.015)
    joystick_events = [c for c in changes if c["source"] == "joy"]
    result = {
        "timestamp": datetime.datetime.now().isoformat(),
        "device": "YuanCon VID_1CCF PID_101C",
        "mouse_interface_exists": bool(mice),
        "gamepad_interface_exists": bool(gamepads),
        "cursor_x_total_abs": delta[0],
        "cursor_y_total_abs": delta[1],
        "gamepad_events": len(joystick_events),
        "mouse_events": sum(c["source"] == "cursor" for c in changes),
        "joystick_changed_axes": sorted(set(k for ev in joystick_events for k in ev["changes"].keys())),
        "observed_first_events": changes[:60],
    }
    (ROOT / "YUANCON_INPUT_TEST.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print()
    print("=== RESULT ===")
    print("Cursor motion total:", delta)
    print("Gamepad updates:", len(joystick_events))
    print("Changed axes:", result["joystick_changed_axes"])
    if len(joystick_events) and not had_mouse:
        print("LIKELY MODE 3: knob/gamepad data received. If SDVX ignores it, check game configuration or controller firmware.")
    elif had_mouse and not len(joystick_events):
        print("LIKELY WRONG MODE: only mouse motion detected. Re-enter mode 3 using START+BT-C while plugging in.")
    elif had_mouse and len(joystick_events):
        print("MIXED INPUT: both mouse and joystick changed. Did you move the regular mouse? Check full event log.")
    else:
        print("NO KNOB MOTION DETECTED: test again while spinning the knobs, or check USB/firmware.")
    print("Saved detailed evidence to YUANCON_INPUT_TEST.json")


if __name__ == "__main__":
    main()
