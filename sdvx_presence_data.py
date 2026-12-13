"""Structured SDVX song/score presence from the local sdvx_helper WebSocket.

No game injection, no network calls, and no modification of Konasute files.
"""
from __future__ import annotations

from dataclasses import dataclass
from contextlib import closing
import html
import sqlite3
from pathlib import Path
from typing import Any

DIFFS = {0: 'NOV', 1: 'ADV', 2: 'EXH', 3: 'MXM', 4: 'INF', 5: 'GRV', 6: 'HVN', 7: 'VVD', 8: 'XCD', 9: 'ULT'}
LAMPS = {1: 'FAILED', 2: 'COMP', 3: 'EXC', 4: 'MAXXIVE', 5: 'UC', 6: 'PUC'}


def clean(value: object, limit: int = 120) -> str:
    return ' '.join(html.unescape(str(value or '')).split())[:limit]


def numeric_score(value: object) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        n = int(str(value).replace(',', '').strip())
    except (ValueError, TypeError):
        return None
    return n if 0 < n <= 10_000_000 else None


def difficulty(value: object) -> str:
    if isinstance(value, int):
        return DIFFS.get(value, '')
    s = clean(value, 20).upper()
    return DIFFS.get(int(s), '') if s.isdecimal() else s


def song_data(data: dict[str, Any]) -> dict[str, Any] | None:
    title = clean(data.get('title'))
    if not title:
        return None
    lv = clean(data.get('level') or data.get('lv'), 10)
    if lv.upper().startswith('LV.'):
        lv = lv[3:]
    elif lv.upper().startswith('LV'):
        lv = lv[2:]
    return {
        'title': title,
        'difficulty': difficulty(data.get('display_difficulty') or data.get('cdiff') or data.get('difficulty')),
        'level': lv,
        'artist': clean(data.get('artist')),
        'best_score': numeric_score(data.get('best_score')) or numeric_score(data.get('bestscore')),
        'best_lamp': LAMPS.get(data.get('best_lamp'), '') if isinstance(data.get('best_lamp'), int) else '',
        'score': numeric_score(data.get('score')),
    }


def key(song: dict | None) -> tuple[str, str]:
    return (clean(song.get('title')).casefold(), clean(song.get('difficulty')).upper()) if song else ('', '')


class LocalScores:
    """Read personal bests without modifying the helper's SQLite database."""
    def __init__(self, path: Path):
        self.path = path
        self.next_check = 0.0
        self.last_mtime = -1
        self.cache: dict[tuple[str, str], int] = {}

    def best(self, song: dict | None, now: float) -> int | None:
        if now >= self.next_check:
            self.next_check = now + 15
            try:
                mtime = self.path.stat().st_mtime_ns
                if mtime != self.last_mtime:
                    new: dict[tuple[str, str], int] = {}
                    with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True, timeout=1)) as db:
                        rows = db.execute('SELECT title,difficulty,score,bestscore FROM personal_results')
                        for title, diff, score, pb in rows:
                            candidate = numeric_score(pb) or numeric_score(score)
                            chart = clean(title).casefold(), difficulty(diff)
                            if candidate and chart[1]:
                                new[chart] = max(new.get(chart, 0), candidate)
                    self.cache = new
                    self.last_mtime = mtime
            except (OSError, sqlite3.DatabaseError, ValueError):
                pass
        return self.cache.get(key(song))


@dataclass
class FeedState:
    mode: str = 'idle'
    song: dict | None = None
    hovered: dict | None = None
    last_result: dict | None = None
    result_signature: str = ''
    result_initialized: bool = False
    plays: int | None = None

    def reset(self) -> None:
        self.mode = 'idle'
        self.song = None
        self.hovered = None
        self.last_result = None
        self.result_signature = ''
        self.result_initialized = False
        self.plays = None

    def ingest(self, message: object) -> bool:
        if not isinstance(message, dict) or not isinstance(message.get('data'), dict):
            return False
        kind, data = message.get('type'), message['data']
        if kind in ('cursong', 'history_cursong'):
            song = song_data(data)
            if not song:
                return False
            if key(song) == key(self.hovered):
                for field in ('best_score', 'best_lamp', 'level', 'artist'):
                    if not song.get(field):
                        song[field] = self.hovered.get(field)
            self.hovered, self.song, self.mode = song, song, 'select'
            return True
        if kind == 'nowplaying':
            song = song_data(data)
            if not song:
                return False
            if key(song) == key(self.hovered):
                for field in ('best_score', 'best_lamp', 'level'):
                    if not song.get(field):
                        song[field] = self.hovered.get(field)
            self.song, self.mode = song, 'play'
            return True
        if kind in ('today_result', 'today_results'):
            items = data.get('items')
            if not isinstance(items, list) or not items or not isinstance(items[0], dict):
                self.result_initialized = True
                return False
            record = items[0]
            song = song_data(record)
            if not song:
                return False
            sig = '|'.join(str(record.get(k, '')) for k in ('title', 'difficulty', 'score', 'timestamp', 'date'))
            changed, initialized = sig != self.result_signature, self.result_initialized
            self.result_initialized = True
            if changed:
                self.result_signature = sig
                self.last_result = song
                if initialized and self.mode == 'play':
                    self.song, self.mode = song, 'result'
            return changed
        if kind == 'session_stats':
            plays = data.get('plays')
            if isinstance(plays, int) and 0 <= plays <= 100000:
                self.plays = plays
                return True
        return False

    def activity(self, start: int, scores: LocalScores | None = None, now: float = 0) -> dict[str, Any]:
        out = {'start': start, 'details': 'SOUND VOLTEX EXCEED GEAR', 'state': 'In game'}
        if not self.song:
            if self.plays:
                out['state'] = f'In game | {self.plays} plays this session'
            return out
        song = self.song
        pb = song.get('best_score')
        cached = scores.best(song, now) if scores else None
        if cached:
            pb = max(pb or 0, cached)
        diff = ' '.join(part for part in (song.get('difficulty'), f'Lv.{song["level"]}' if song.get('level') else '') if part)
        prefix = {'select': 'Selecting', 'play': 'Playing', 'result': 'Finished'}.get(self.mode, 'Playing')
        parts = [prefix + ((' ' + diff) if diff else '')]
        if self.mode in ('play', 'result') and song.get('score'):
            parts.append(f'Score {song["score"]:,}')
        if pb:
            parts.append(f'PB {pb:,}')
        if self.mode == 'select' and song.get('best_lamp'):
            parts.append(song['best_lamp'])
        out['details'] = clean(song['title'], 128)
        out['state'] = clean(' | '.join(parts), 128)
        return out
