"""YuanCon mouse-mode knobs -> official SOUND VOLTEX keyboard laser inputs.

No firmware update, USB mode switch, game patch, or virtual driver needed.
Windows Raw Input is filtered to the YuanCon *mouse collection* (not the
user's regular mouse) and output is restricted to a focused sv6c.exe window.

Default controls match the actual saved Konasute key config:
   Left knob:  left=A, right=S
   Right knob: left=L, right=semicolon

When the user stops rotating, key releases are sent quickly. Ctrl+Alt+F8
toggles the remapping and Ctrl+Alt+F9 exits cleanly. No keystrokes are sent
to arbitrary apps or while game settings/launchers are in the foreground.
"""
from __future__ import annotations

import argparse
import ctypes as C
from ctypes import wintypes as W
import json
import logging
from logging.handlers import RotatingFileHandler
import msvcrt
import os
from pathlib import Path
import psutil
import sys
import time

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "yuancon_knobs.json"
DEFAULTS = {
    "vendor_id": "1CCF",
    "product_id": "101C",
    "mouse_interface": "MI_03&COL02",
    "game_exe": "sv6c.exe",
    "left_ccw_scan": "1E",   # A
    "left_cw_scan": "1F",    # S
    "right_ccw_scan": "26",  # L
    "right_cw_scan": "27",   # ; (US keyboard scan code)
    "left_reverse": False,
    "right_reverse": False,
    "minimum_delta": 1,
    "hold_ms": 85,
    "hold_ms_per_tick": 2,
    "max_hold_ms": 115,
    "focus_only": True,
    "log_raw_mouse_motion": False,
}

USER32 = C.WinDLL("user32", use_last_error=True)
KERNEL32 = C.WinDLL("kernel32", use_last_error=True)
ULONG_PTR = C.c_size_t
LRESULT = C.c_ssize_t

WM_INPUT = 0x00FF
WM_INPUT_DEVICE_CHANGE = 0x00FE
WM_DESTROY = 0x0002
RIDI_DEVICENAME = 0x20000007
RID_INPUT = 0x10000003
RIDEV_INPUTSINK = 0x00000100
RIDEV_DEVNOTIFY = 0x00002000
RIM_TYPEMOUSE = 0
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008
INPUT_KEYBOARD = 1
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_F8 = 0x77
VK_F9 = 0x78
PM_REMOVE = 0x0001


class RAWINPUTDEVICE(C.Structure):
    _fields_ = [("usUsagePage", W.USHORT), ("usUsage", W.USHORT),
                ("dwFlags", W.DWORD), ("hwndTarget", W.HWND)]


class RAWINPUTDEVICELIST(C.Structure):
    _fields_ = [("hDevice", W.HANDLE), ("dwType", W.DWORD)]


class RAWINPUTHEADER(C.Structure):
    _fields_ = [("dwType", W.DWORD), ("dwSize", W.DWORD),
                ("hDevice", W.HANDLE), ("wParam", W.WPARAM)]


class RAWMOUSE(C.Structure):
    _fields_ = [("usFlags", W.USHORT), ("usPadding", W.USHORT),
                ("ulButtons", W.DWORD), ("ulRawButtons", W.DWORD),
                ("lLastX", W.LONG), ("lLastY", W.LONG),
                ("ulExtraInformation", W.DWORD)]


class KEYBDINPUT(C.Structure):
    _fields_ = [("wVk", W.WORD), ("wScan", W.WORD),
                ("dwFlags", W.DWORD), ("time", W.DWORD),
                ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(C.Structure):
    _fields_ = [("dx", W.LONG), ("dy", W.LONG), ("mouseData", W.DWORD),
                ("dwFlags", W.DWORD), ("time", W.DWORD),
                ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(C.Structure):
    _fields_ = [("uMsg", W.DWORD), ("wParamL", W.WORD), ("wParamH", W.WORD)]


class INPUT_UNION(C.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(C.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", W.DWORD), ("u", INPUT_UNION)]


WNDPROC = C.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)


class WNDCLASSEXW(C.Structure):
    _fields_ = [
        ("cbSize", W.UINT), ("style", W.UINT), ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", C.c_int), ("cbWndExtra", C.c_int),
        ("hInstance", W.HINSTANCE), ("hIcon", W.HICON),
        ("hCursor", W.HANDLE), ("hbrBackground", W.HBRUSH),
        ("lpszMenuName", W.LPCWSTR), ("lpszClassName", W.LPCWSTR),
        ("hIconSm", W.HICON),
    ]


USER32.RegisterRawInputDevices.argtypes = [C.POINTER(RAWINPUTDEVICE), W.UINT, W.UINT]
USER32.RegisterRawInputDevices.restype = W.BOOL
USER32.GetRawInputData.argtypes = [W.HANDLE, W.UINT, C.c_void_p, C.POINTER(W.UINT), W.UINT]
USER32.GetRawInputData.restype = W.UINT
USER32.GetRawInputDeviceInfoW.argtypes = [W.HANDLE, W.UINT, C.c_void_p, C.POINTER(W.UINT)]
USER32.GetRawInputDeviceInfoW.restype = W.UINT
USER32.GetRawInputDeviceList.argtypes = [C.POINTER(RAWINPUTDEVICELIST), C.POINTER(W.UINT), W.UINT]
USER32.GetRawInputDeviceList.restype = W.UINT
USER32.GetForegroundWindow.restype = W.HWND
USER32.GetWindowThreadProcessId.argtypes = [W.HWND, C.POINTER(W.DWORD)]
USER32.GetWindowThreadProcessId.restype = W.DWORD
USER32.SendInput.argtypes = [W.UINT, C.POINTER(INPUT), C.c_int]
USER32.SendInput.restype = W.UINT
USER32.GetAsyncKeyState.argtypes = [C.c_int]
USER32.GetAsyncKeyState.restype = W.SHORT
USER32.DefWindowProcW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
USER32.DefWindowProcW.restype = LRESULT
USER32.RegisterClassExW.argtypes = [C.POINTER(WNDCLASSEXW)]
USER32.RegisterClassExW.restype = W.ATOM
USER32.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD,
                                    C.c_int, C.c_int, C.c_int, C.c_int,
                                    W.HWND, W.HMENU, W.HINSTANCE, C.c_void_p]
USER32.CreateWindowExW.restype = W.HWND
USER32.PeekMessageW.argtypes = [C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT, W.UINT]
USER32.PeekMessageW.restype = W.BOOL
USER32.TranslateMessage.argtypes = [C.POINTER(W.MSG)]
USER32.DispatchMessageW.argtypes = [C.POINTER(W.MSG)]
KERNEL32.GetModuleHandleW.argtypes = [W.LPCWSTR]
KERNEL32.GetModuleHandleW.restype = W.HMODULE


def get_device_path(handle: int) -> str:
    char_count = W.UINT(0)
    USER32.GetRawInputDeviceInfoW(handle, RIDI_DEVICENAME, None, C.byref(char_count))
    if not char_count.value or char_count.value > 4096:
        return ""
    buffer = C.create_unicode_buffer(char_count.value + 2)
    USER32.GetRawInputDeviceInfoW(handle, RIDI_DEVICENAME, C.cast(buffer, C.c_void_p), C.byref(char_count))
    return buffer.value.upper()


def enumerate_mouse_paths() -> list[str]:
    count = W.UINT(0)
    USER32.GetRawInputDeviceList(None, C.byref(count), C.sizeof(RAWINPUTDEVICELIST))
    if not count.value or count.value > 1024:
        return []
    items = (RAWINPUTDEVICELIST * count.value)()
    result = USER32.GetRawInputDeviceList(items, C.byref(count), C.sizeof(RAWINPUTDEVICELIST))
    if result == 0xFFFFFFFF:
        return []
    return [get_device_path(item.hDevice) for item in items[:result]
            if item.dwType == RIM_TYPEMOUSE]


def get_active_process() -> str:
    window = USER32.GetForegroundWindow()
    if not window:
        return ""
    pid = W.DWORD()
    USER32.GetWindowThreadProcessId(window, C.byref(pid))
    if not pid.value:
        return ""
    try:
        return psutil.Process(pid.value).name().lower()
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return ""


def send_scancode(scancode: int, down: bool) -> bool:
    evt = INPUT(type=INPUT_KEYBOARD)
    evt.ki = KEYBDINPUT(wVk=0, wScan=scancode,
                        dwFlags=KEYEVENTF_SCANCODE | (0 if down else KEYEVENTF_KEYUP),
                        time=0, dwExtraInfo=0)
    ok = USER32.SendInput(1, C.byref(evt), C.sizeof(INPUT)) == 1
    if not ok:
        logging.warning("SendInput failed for %X %s, WinError=%s", scancode,
                        "down" if down else "up", C.get_last_error())
    return ok


def parse_options() -> dict:
    obj = DEFAULTS.copy()
    if CONFIG_PATH.is_file():
        obj.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig")))
    for key in ("left_ccw_scan", "left_cw_scan", "right_ccw_scan", "right_cw_scan"):
        obj[key] = int(str(obj[key]), 16)
    return obj


class LaserBridge:
    def __init__(self, options: dict):
        self.options = options
        self.hwnd = None
        self._wndproc = WNDPROC(self.wndproc)  # keep callback from garbage collection
        self._device_paths = {}
        self._held = {"left": None, "right": None}
        self._until = {"left": 0.0, "right": 0.0}
        self._enabled = True
        self._exit = False
        self._game_focused = False
        self._last_focus_check = 0.0
        self._last_motion_log = 0.0
        self._last_known_hardware = 0.0
        self._last_toggle_down = False
        self._last_exit_down = False
        self._last_game_log = False
        self._event_count = 0

    def eligible_device(self, path: str) -> bool:
        normalized = path.upper()
        opt = self.options
        return (f"VID_{opt['vendor_id'].upper()}" in normalized and
                f"PID_{opt['product_id'].upper()}" in normalized and
                opt['mouse_interface'].upper() in normalized)

    def set_axis(self, axis: str, delta: int, now: float):
        minimum = self.options["minimum_delta"]
        if abs(delta) < minimum:
            return
        direction_positive = delta > 0
        if self.options[f"{axis}_reverse"]:
            direction_positive = not direction_positive
        scan = self.options[f"{axis}_{'cw' if direction_positive else 'ccw'}_scan"]
        old = self._held[axis]
        if old is not None and old != scan:
            send_scancode(old, False)
            self._held[axis] = None
        if self._held[axis] is None:
            if send_scancode(scan, True):
                self._held[axis] = scan
        hold_ms = min(int(self.options["max_hold_ms"]),
                      int(self.options["hold_ms"]) +
                      int(self.options["hold_ms_per_tick"]) * max(0, abs(delta) - 1))
        self._until[axis] = now + hold_ms/1000.0

    def release(self, axis: str):
        scan = self._held[axis]
        if scan is not None:
            send_scancode(scan, False)
            self._held[axis] = None

    def release_all(self):
        self.release("left")
        self.release("right")

    def raw_input(self, lparam: int):
        size = W.UINT(0)
        get = USER32.GetRawInputData
        handle = W.HANDLE(lparam)
        get(handle, RID_INPUT, None, C.byref(size), C.sizeof(RAWINPUTHEADER))
        if size.value < C.sizeof(RAWINPUTHEADER)+C.sizeof(RAWMOUSE) or size.value > 32768:
            return
        buffer = C.create_string_buffer(size.value)
        result = get(handle, RID_INPUT, buffer, C.byref(size), C.sizeof(RAWINPUTHEADER))
        if result == 0xFFFFFFFF:
            return
        hdr = RAWINPUTHEADER.from_buffer_copy(buffer)
        if hdr.dwType != RIM_TYPEMOUSE:
            return
        hdevice = int(hdr.hDevice or 0)
        path = self._device_paths.get(hdevice)
        if path is None:
            path = get_device_path(hdevice)
            self._device_paths[hdevice] = path
        if not self.eligible_device(path):
            return
        rawmouse = RAWMOUSE.from_buffer_copy(buffer, C.sizeof(RAWINPUTHEADER))
        dx, dy = int(rawmouse.lLastX), int(rawmouse.lLastY)
        if not (dx or dy):
            return
        self._last_known_hardware = time.monotonic()
        self._event_count += 1
        if not self._enabled or not self._game_focused:
            return
        # YuanCon uses horizontal mouse motion for left knob and vertical
        # mouse motion for right knob in modes 1 and 2.
        now = time.monotonic()
        if dx:
            self.set_axis("left", dx, now)
        if dy:
            self.set_axis("right", dy, now)
        if self.options.get("log_raw_mouse_motion") and now-self._last_motion_log>0.25:
            logging.info("YuanCon RawInput motion (left=%d right=%d)",dx,dy)
            self._last_motion_log = now

    def wndproc(self, hwnd, message, wparam, lparam):
        if message == WM_INPUT:
            try:
                self.raw_input(lparam)
            except Exception:
                logging.exception("Raw Input processing failed")
        elif message == WM_INPUT_DEVICE_CHANGE:
            self._device_paths.clear()  # re-find device path after reconnection
            logging.info("USB/HID device change detected; refreshing raw device handles")
        elif message == WM_DESTROY:
            self._exit = True
        return USER32.DefWindowProcW(hwnd, message, wparam, lparam)

    def create_window(self):
        class_name = "YuanConLaserRawInput" + str(os.getpid())
        hinstance = KERNEL32.GetModuleHandleW(None)
        klass = WNDCLASSEXW()
        klass.cbSize = C.sizeof(WNDCLASSEXW)
        klass.lpfnWndProc = self._wndproc
        klass.hInstance = hinstance
        klass.lpszClassName = class_name
        if not USER32.RegisterClassExW(C.byref(klass)):
            raise OSError(C.get_last_error(), "RegisterClassExW failed")
        self.hwnd = USER32.CreateWindowExW(0, class_name, "YuanCon SDVX Input Bridge",
                                            0, 0, 0, 0, 0, None, None, hinstance, None)
        if not self.hwnd:
            raise OSError(C.get_last_error(), "CreateWindowExW failed")
        dev = RAWINPUTDEVICE(usUsagePage=0x01, usUsage=0x02,
                             dwFlags=RIDEV_INPUTSINK|RIDEV_DEVNOTIFY,
                             hwndTarget=self.hwnd)
        if not USER32.RegisterRawInputDevices(C.byref(dev),1,C.sizeof(dev)):
            raise OSError(C.get_last_error(), "RegisterRawInputDevices failed")
        logging.info("Registered device-filtered mouse Raw Input listener (window hidden)")

    def shortcuts(self):
        control = bool(USER32.GetAsyncKeyState(VK_CONTROL) & 0x8000)
        alt = bool(USER32.GetAsyncKeyState(VK_MENU) & 0x8000)
        toggle = control and alt and bool(USER32.GetAsyncKeyState(VK_F8) & 0x8000)
        stop = control and alt and bool(USER32.GetAsyncKeyState(VK_F9) & 0x8000)
        if toggle and not self._last_toggle_down:
            self._enabled = not self._enabled
            if not self._enabled:self.release_all()
            logging.info("Bridge %s by Ctrl+Alt+F8", "enabled" if self._enabled else "disabled")
        if stop and not self._last_exit_down:
            self._exit = True
            logging.info("Exiting bridge by Ctrl+Alt+F9")
        self._last_toggle_down = toggle
        self._last_exit_down = stop

    def tick(self):
        now = time.monotonic()
        self.shortcuts()
        if now - self._last_focus_check > 0.07:
            self._last_focus_check = now
            self._game_focused = (not self.options["focus_only"] or
                                  get_active_process() == self.options["game_exe"].lower())
            if self._game_focused != self._last_game_log:
                logging.info("SDVX game focused: %s", self._game_focused)
                self._last_game_log = self._game_focused
        if not self._game_focused or not self._enabled:
            self.release_all()
        else:
            for axis in ("left","right"):
                if self._held[axis] is not None and now > self._until[axis]:
                    self.release(axis)

    def run(self):
        self.create_window()
        matches = [x for x in enumerate_mouse_paths() if self.eligible_device(x)]
        logging.info("YuanCon mouse interface found: %s", bool(matches))
        for x in matches:logging.info("Mouse device: %s", x)
        if not matches:
            logging.warning("YuanCon mouse not currently enumerated. Waiting for connection.")
        logging.info("Knobs mapped to A/S and L/; only when sv6c.exe is focused")
        logging.info("Toggle: Ctrl+Alt+F8; quit: Ctrl+Alt+F9")
        msg = W.MSG()
        try:
            while not self._exit:
                while USER32.PeekMessageW(C.byref(msg),None,0,0,PM_REMOVE):
                    USER32.TranslateMessage(C.byref(msg))
                    USER32.DispatchMessageW(C.byref(msg))
                self.tick()
                time.sleep(0.003)
        finally:
            self.release_all()
            logging.info("Bridge stopped; game keys released")


def selftest():
    assert C.sizeof(RAWINPUTHEADER) == (24 if C.sizeof(C.c_void_p)==8 else 16)
    assert C.sizeof(RAWMOUSE) == 24
    assert C.sizeof(INPUT) == (40 if C.sizeof(C.c_void_p)==8 else 28)
    options = parse_options()
    bridge = LaserBridge(options)
    path = r"\\?\HID#VID_1CCF&PID_101C&MI_03&COL02#SAMPLE"
    assert bridge.eligible_device(path)
    assert not bridge.eligible_device(path.replace("COL02","COL01"))
    assert not bridge.eligible_device(path.replace("1CCF","F00D"))
    assert options['left_ccw_scan']==0x1e
    assert options['left_cw_scan']==0x1f
    assert options['right_ccw_scan']==0x26
    assert options['right_cw_scan']==0x27
    print("PASS ctypes sizes, YuanCon-specific device filter, game key mappings")
    devices=enumerate_mouse_paths()
    print("RawInput mouse devices detected:",len(devices))
    print("YuanCon mouse collection matches:")
    print(*[d for d in devices if bridge.eligible_device(d)],sep="\n")
    print("Foreground executable:", get_active_process())


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    if args.self_test:
        selftest()
        return
    handlers=[RotatingFileHandler(ROOT/'YuanCon_Knob_Bridge.log',maxBytes=500000,backupCount=2,encoding='utf-8')]
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO,format="[%(asctime)s] %(message)s",
                        datefmt="%H:%M:%S",handlers=handlers)
    lock_path=ROOT/'yuancon_bridge.lock'
    fd=os.open(str(lock_path),os.O_CREAT|os.O_RDWR)
    try:
        os.lseek(fd,0,os.SEEK_SET)
        msvcrt.locking(fd,msvcrt.LK_NBLCK,1)
    except OSError:
        logging.info("YuanCon knob bridge is already running")
        return
    logging.info("Starting firmware-free YuanCon SDVX knob bridge")
    try:
        LaserBridge(parse_options()).run()
    except Exception:
        logging.exception("Bridge error")
        raise
    finally:
        try:
            msvcrt.locking(fd,msvcrt.LK_UNLCK,1)
        except OSError:
            pass
        os.close(fd)


if __name__ == '__main__':
    main()
