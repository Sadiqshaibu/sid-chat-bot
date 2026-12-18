#!/usr/bin/env python3
"""
Leon chat bot — sticker bank.

A real person in a group does not only type — sometimes they drop a
sticker instead of a reply. Leon does the same, using stickers the
community itself has sent: whenever a message contains a sticker,
its file_id is saved to the bank, and about 1 in 8 short casual
replies go out as a sticker instead of text (never sticker + text
together, never for serious questions or advice).

Storage: ONE brain — a Redis store (see brain.py) when a Redis
client is given: ``leon:stickers`` -> JSON list of sticker file_ids.
Without Redis, the old JSON file (stickers.json next to this file,
gitignored) is the fallback and behaves exactly as before. On
Render's free tier the disk resets on every redeploy, so the file
fallback still forgets — Redis is what makes the bank permanent.
Missing or corrupt data -> start empty, never crash.
"""

from __future__ import annotations

import json
import logging
import os
import random
import re

from brain import STICKERS_KEY

logger = logging.getLogger("sid-chat-bot.stickers")

MAX_STICKERS = 50       # cap on the bank; oldest drops when full
STICKER_CHANCE = 1 / 8  # about 1 in 8 casual replies is a sticker

# Words that mark a message as serious or heavy — stickers never go
# on these, even when the message is short (best-effort guard, not
# perfect: the AI still reads the mood from the words).
_SERIOUS_WORDS = (
    "cry", "crying", "die", "died", "dead", "hospital", "sick",
    "lose my", "lost my", "accident", "arrest", "broke",
)


def is_casual_reply(text: str) -> bool:
    """True for short casual messages (greetings, reactions, small gist).

    Stickers are only for these — never for questions, long messages,
    or anything that looks serious or heavy.
    """
    text = (text or "").strip()
    if not text:
        return False
    if len(text) > 80 or len(text.split()) > 12:
        return False
    if "?" in text:
        return False
    lowered = text.lower()
    return not any(w in lowered for w in _SERIOUS_WORDS)


def should_send_sticker(is_casual: bool, bank_empty: bool,
                        rng: random.Random = random) -> bool:
    """Decide whether this reply should be a sticker instead of text.

    Only for short casual replies, only when the bank has stickers,
    about 1 in 8 times. ``rng`` is injectable so tests are
    deterministic — pass random.Random(seed).
    """
    if not is_casual or bank_empty:
        return False
    return rng.random() < STICKER_CHANCE


class StickerBank:
    """Sticker file_ids the bot has seen, in Redis or a JSON file.

    Never raises on bad storage: a missing or corrupt file (or
    Redis value) just means an empty bank. ``add`` / ``pick`` /
    ``is_empty`` are async in both modes so the bot has one uniform
    call — the JSON path simply does its sync work inside.
    """

    def __init__(self, path: str | None = None,
                 redis_client=None) -> None:
        self._redis = redis_client
        self.path = path or os.environ.get(
            "STICKER_PATH",
            os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "stickers.json"))
        self._ids: list[str] = []
        if self._redis is None:
            self._load()

    @property
    def backend(self) -> str:
        """'redis' or 'json file' — what this bank is saving to."""
        return "redis" if self._redis is not None else "json file"

    def _load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                self._ids = [i for i in data if isinstance(i, str)][:MAX_STICKERS]
        except FileNotFoundError:
            self._ids = []
        except (OSError, ValueError) as exc:
            logger.warning("Sticker file %s unreadable (%s); starting empty",
                           self.path, exc)
            self._ids = []

    def _save(self) -> None:
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._ids, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError as exc:
            logger.warning("Could not save sticker file %s (%s)",
                           self.path, exc)

    def _load_list(self, raw) -> list[str]:
        """Parse a stored sticker list; [] when missing/corrupt."""
        if raw is None:
            return []
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            return []
        if not isinstance(data, list):
            return []
        return [i for i in data if isinstance(i, str)][:MAX_STICKERS]

    def _add_to(self, ids: list[str], file_id: str) -> list[str]:
        """Add a file_id to a list; duplicates ignored, cap kept."""
        if file_id in ids:
            return ids
        return (ids + [file_id])[-MAX_STICKERS:]

    async def _read_ids(self) -> list[str]:
        """Current bank contents, from Redis or the file cache."""
        if self._redis is not None:
            try:
                ids = self._load_list(await self._redis.get(STICKERS_KEY))
            except Exception as exc:
                logger.warning("Redis GET %s failed (%s); "
                               "treating bank as empty", STICKERS_KEY, exc)
                ids = []
            self._ids = ids
            return ids
        return list(self._ids)

    async def _write_ids(self, ids: list[str]) -> None:
        """Persist the bank; updates the local cache too."""
        self._ids = ids
        if self._redis is not None:
            try:
                await self._redis.set(STICKERS_KEY, json.dumps(
                    ids, ensure_ascii=False))
            except Exception as exc:
                logger.warning("Redis SET %s failed (%s)",
                               STICKERS_KEY, exc)
        else:
            self._save()

    async def add(self, file_id: str) -> bool:
        """Save a sticker file_id; True if it was new.

        Duplicates are ignored; when the bank is full the oldest
        sticker drops so the bank stays at MAX_STICKERS.
        """
        if not file_id or not isinstance(file_id, str):
            return False
        ids = await self._read_ids()
        if file_id in ids:
            return False
        await self._write_ids(self._add_to(ids, file_id))
        return True

    async def pick(self, rng: random.Random = random) -> str | None:
        """A random sticker file_id, or None when the bank is empty."""
        ids = await self._read_ids()
        if not ids:
            return None
        return rng.choice(ids)

    async def is_empty(self) -> bool:
        """True when the bank has no stickers (reads live)."""
        return not await self._read_ids()

    def __len__(self) -> int:
        """Bank size — exact in JSON-file mode.

        In Redis mode this is the size as of the last read (add /
        pick / is_empty refresh it); use ``await is_empty()`` for a
        live check.
        """
        return len(self._ids)
