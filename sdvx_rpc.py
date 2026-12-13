"""Discord Rich Presence bridge for official SOUND VOLTEX EXCEED GEAR (Konasute).

Never injects or modifies game process. Reads the game's process start time for
the elapsed timer and optionally connects to sdvx_helper's local WebSocket feed
to get current song / chart details.
"""

from __future__ import annotations

import argparse
import copy
import json
import logging
import msvcrt
import os
from pathlib import Path
import signal
import sys
import subprocess
import threading
import time
from typing import Any

import psutil
from pypresence import Presence
from websocket import WebSocketTimeoutException, create_connection
from sdvx_presence_data import FeedState, LocalScores

ROOT = Path(__file__).resolve().parent
DEFAULTS = {
    "app_id": "1444878192463839412",  # Public Sound Voltex Exceed Gear RPC application
    "helper_ws_url": "ws://127.0.0.1:8767",
    "poll_seconds": 5,
    "discord_retry_seconds": 15,
    "game_process_names": ["sv6c.exe"],
    "allow_manual_chart_file": True,
    "auto_start_helper": True,
}


def config() -> dict[str, Any]:
    data = DEFAULTS.copy()
    file = ROOT / "config.json"
    if file.is_file():
        data.update(json.loads(file.read_text(encoding="utf-8-sig")))
    return data


def tidy(value: object, maximum: int = 124) -> str:
    return " ".join(str(value or "").split())[:maximum]


def parse_chart(message: object) -> dict[str, str] | None:
    if not isinstance(message, dict) or message.get("type") != "nowplaying":
        return None
    data = message.get("data")
    if not isinstance(data, dict):
        return None
    title = tidy(data.get("title"))
    if not title:
        return None
    difficulty = tidy(data.get("difficulty"))
    level = tidy(data.get("level"))
    if level.lower().startswith("lv."):
        level = level[3:]
    return {"title": title, "difficulty": difficulty, "level": level}


def manual_chart() -> dict[str, str] | None:
    path = ROOT / "chart.txt"
    if not path.is_file():
        return None
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return None
    if not lines or not lines[0].strip():
        return None
    return {"title": tidy(lines[0]), "difficulty": tidy(lines[1]) if len(lines) > 1 else "", "level": ""}


def process_state(names: list[str]) -> tuple[int, int] | None:
    matches = []
    name_set = {str(n).lower() for n in names}
    for p in psutil.process_iter(["pid", "name", "create_time"]):
        try:
            if str(p.info.get("name") or "").lower() in name_set:
                matches.append((int(p.info["pid"]), int(p.info["create_time"])))
        except (psutil.NoSuchProcess, psutil.AccessDenied, ValueError, TypeError):
            continue
    return min(matches, key=lambda p: p[1]) if matches else None


def activity(start: int, chart: dict[str, str] | None) -> dict[str, Any]:
    if not chart:
        return {"start": start, "details": "SOUND VOLTEX EXCEED GEAR", "state": "In game"}
    diff = " ".join(part for part in (chart.get("difficulty", ""), f'Lv.{chart["level"]}' if chart.get("level") else "") if part)
    return {"start": start, "details": tidy(chart["title"]), "state": tidy(diff or "Playing a chart")}


class HelperFeed:
    def __init__(self, url: str, stopping: threading.Event):
        self.url = url
        self.stopping = stopping
        self._lock = threading.Lock()
        self._state = FeedState()
        self._connected = False

    def start(self) -> None:
        threading.Thread(target=self._listen, name="sdvx-chart-feed", daemon=True).start()

    def current(self) -> FeedState:
        with self._lock:
            return copy.deepcopy(self._state) if self._connected else FeedState()

    def reset(self) -> None:
        with self._lock:
            self._state.reset()

    def _listen(self) -> None:
        while not self.stopping.is_set():
            ws = None
            try:
                ws = create_connection(self.url, timeout=3, enable_multithread=True)
                ws.settimeout(3)
                with self._lock:
                    self._connected = True
                    self._state.reset()
                logging.info("Connected to sdvx_helper; song selection, PB and results feed enabled")
                # These topic names are from the installed helper's HTML clients.
                for target in ('nowplaying', 'cursong', 'today_results', 'session_stats'):
                    ws.send(json.dumps({"type": "request_latest", "target": target}))
                while not self.stopping.is_set():
                    try:
                        raw = ws.recv()
                    except WebSocketTimeoutException:
                        continue
                    if not raw:
                        break
                    try:
                        message = json.loads(raw)
                    except (json.JSONDecodeError, TypeError):
                        continue
                    with self._lock:
                        before = (self._state.mode, self._state.song)
                        accepted = self._state.ingest(message)
                        after = (self._state.mode, self._state.song)
                    if accepted and before != after:
                        song = after[1] or {}
                        logging.info("Helper: %s | %s [%s] Lv.%s", after[0], song.get('title',''), song.get('difficulty',''), song.get('level',''))
            except (OSError, RuntimeError, ValueError):
                pass  # Helper not launched yet; retry quietly
            except Exception as e:
                logging.warning("Chart reader: %s", e)
            finally:
                if ws is not None:
                    try:
                        ws.close()
                    except Exception:
                        pass
                with self._lock:
                    self._state.reset()
                    self._connected = False
            self.stopping.wait(3)


def ensure_helper_running() -> bool:
    """Start chart reader when the game starts, without touching game files."""
    for p in psutil.process_iter(["name"]):
        try:
            if (p.info.get("name") or "").lower() == "sdvx_helper.exe":
                return True
        except (psutil.AccessDenied, psutil.NoSuchProcess):
            continue
    exe = ROOT / "sdvx_helper" / "sdvx_helper" / "sdvx_helper.exe"
    if not exe.is_file():
        logging.warning("sdvx_helper.exe not installed; game time will still work")
        return False
    try:
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = 2  # SW_SHOWMINIMIZED; helper's UI is still accessible
        subprocess.Popen([str(exe)], cwd=str(exe.parent), startupinfo=startup)
        logging.info("Started sdvx_helper to detect chart titles")
        return True
    except OSError as exc:
        logging.warning("Could not start sdvx_helper: %s", exc)
        return False


def run() -> None:
    # One running instance even when launched from Startup and manually.
    lock_fd = os.open(str(ROOT / 'rpc.lock'), os.O_RDWR | os.O_CREAT)
    try:
        os.lseek(lock_fd, 0, os.SEEK_SET)
        msvcrt.locking(lock_fd, msvcrt.LK_NBLCK, 1)
    except OSError:
        logging.info('Another SDVX RPC process is already active; exiting this copy')
        os.close(lock_fd)
        return
    options = config()
    stopping = threading.Event()
    for sig in ("SIGINT", "SIGTERM"):
        try:
            signal.signal(getattr(signal, sig), lambda *_: stopping.set())
        except (AttributeError, ValueError):
            pass

    feed = HelperFeed(options["helper_ws_url"], stopping)
    feed.start()
    score_db = LocalScores(ROOT / 'sdvx_helper' / 'sdvx_helper' / 'sdvx_helper.db')
    rpc = None
    connected = False
    next_retry = 0.0
    last_sent = None
    last_sent_at = 0.0
    previous_game = None
    logging.info("Ready: monitoring official sv6c.exe + Discord desktop")
    logging.info("To show song names, run the included sdvx_helper application")

    while not stopping.is_set():
        game = process_state(options["game_process_names"])
        if game != previous_game:
            feed.reset()  # Never carry a song over into a new game session.
            if game:
                logging.info("Game started: PID=%s, timestamp=%s",*game)
                if options.get("auto_start_helper", True):
                    ensure_helper_running()
            else:
                logging.info("Game is closed: Rich Presence cleared")
                if rpc and connected:
                    try:
                        rpc.clear()
                    except Exception:
                        connected = False
            previous_game = game
            last_sent = None

        if game is None:
            stopping.wait(float(options["poll_seconds"]))
            continue

        live = feed.current()
        if live.song:
            payload = live.activity(game[1], score_db, time.time())
        else:
            # Preserve the original optional manual chart mode.
            chart = manual_chart() if options.get("allow_manual_chart_file") else None
            payload = activity(game[1], chart)
            if not chart and live.plays:
                payload['state'] = f'In game | {live.plays} plays this session'

        if not connected and time.time() >= next_retry:
            try:
                rpc = Presence(str(options["app_id"]))
                rpc.connect()
                connected = True
                logging.info("Connected to Discord Rich Presence")
            except Exception as e:
                connected = False
                rpc = None
                next_retry = time.time() + float(options["discord_retry_seconds"])
                logging.warning("Open Discord desktop to enable RPC (%s)", type(e).__name__)

        if connected and rpc and (last_sent != payload or time.time() - last_sent_at > 65):
            # Respect Discord's ~15-second update rate limit.
            if time.time() - last_sent_at >= 15:
                try:
                    rpc.update(**payload)
                    last_sent = payload
                    last_sent_at = time.time()
                    logging.info("Presence: %s | %s", payload["details"], payload["state"])
                except Exception as e:
                    connected = False
                    rpc = None
                    next_retry = time.time() + float(options["discord_retry_seconds"])
                    logging.warning("Discord connection reset: %s", e)
        stopping.wait(float(options["poll_seconds"]))

    if rpc and connected:
        try:
            rpc.clear()
            rpc.close()
        except Exception:
            pass


def selftest() -> None:
    sample={"type":"nowplaying","data":{"title":"Test Chart","difficulty":"EXH","level":16,"images":{"jacket":"ignored"}}}
    got=parse_chart(sample)
    assert got == {"title":"Test Chart","difficulty":"EXH","level":"16"}
    assert parse_chart({"type":"hello","data":sample["data"]}) is None
    assert activity(1234,got) == {"start":1234,"details":"Test Chart","state":"EXH Lv.16"}
    assert activity(1234,None)["start"] == 1234
    print('PASS: chart event parser, RPC payload, and game session timestamp')


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    handlers = [logging.FileHandler(ROOT / 'SDVX_RPC.log',encoding='utf-8')]
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO,format="[%(asctime)s] %(message)s", datefmt="%H:%M:%S",handlers=handlers)
    if args.self_test:
        selftest()
    else:
        run()
