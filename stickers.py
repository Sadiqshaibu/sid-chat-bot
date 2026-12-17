#!/usr/bin/env python3
"""
Leon chat bot — sticker bank.

A real person in a group does not only type — sometimes they drop a
sticker instead of a reply. Leon does the same, using stickers the
community itself has sent: whenever a message contains a sticker,
its file_id is saved to the bank, and about 1 in 8 short casual
replies go out as a sticker instead of text (never sticker + text
together, never for serious questions or advice).

Storage: stickers.json next to this file (gitignored — never commit
it). On Render's free tier the disk resets on every redeploy, so the
bank restarts when new code is deployed — same limit as memory.json.
Missing or corrupt file -> start empty, never crash.
"""

from __future__ import annotations

import json
import logging
import os
import random
import re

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
    """Sticker file_ids the bot has seen, persisted as JSON.

    Never raises on bad disk: a missing or corrupt file just means
    an empty bank.
    """

    def __init__(self, path: str | None = None) -> None:
        self.path = path or os.environ.get(
            "STICKER_PATH",
            os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "stickers.json"))
        self._ids: list[str] = []
        self._load()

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

    def add(self, file_id: str) -> bool:
        """Save a sticker file_id; True if it was new.

        Duplicates are ignored; when the bank is full the oldest
        sticker drops so the bank stays at MAX_STICKERS.
        """
        if not file_id or not isinstance(file_id, str):
            return False
        if file_id in self._ids:
            return False
        self._ids.append(file_id)
        self._ids = self._ids[-MAX_STICKERS:]
        self._save()
        return True

    def pick(self, rng: random.Random = random) -> str | None:
        """A random sticker file_id, or None when the bank is empty."""
        if not self._ids:
            return None
        return rng.choice(self._ids)

    def __len__(self) -> int:
        return len(self._ids)
