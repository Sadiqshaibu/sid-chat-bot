#!/usr/bin/env python3
"""
Leon chat bot — memory of people.

A tiny JSON-file store so the bot remembers the people it chats
with, like Ivy does: who came back after a while, what they talked
about last time. First names and gist topics only — never phone
numbers, addresses, or anything private.

Storage: ONE brain — a Redis store (see brain.py) when a Redis
client is given: ``leon:user:<telegram_user_id>`` -> JSON record.
Without Redis, the old JSON file (memory.json next to this file,
gitignored) is the fallback and behaves exactly as before. On
Render's free tier the disk resets on every redeploy, so the file
fallback still forgets — Redis is what makes memory permanent.

Design:
  * One record per Telegram user id: first_name, first_seen,
    last_seen (epoch seconds), visits (number of sessions — a new
    session starts after a gap of RETURN_GAP_SECONDS with no
    message), topics (last few short things the user talked about).
  * note_visit() is async (the bot is async, and Redis calls are
    awaited — no blocking calls in the event loop). It updates the
    record and returns the visit info the prompt needs, including
    whether this is a return after a gap.
  * memory_line() turns that into one or two short lines for the AI
    system prompt — the bot greets returning friends through the
    prompt, never a hardcoded line.
  * Missing or corrupt data -> start empty, never crash (bad Redis
    value or bad file, same rule).
"""

from __future__ import annotations

import json
import logging
import os
import re
import time

from brain import user_key

logger = logging.getLogger("sid-chat-bot.memory")

RETURN_GAP_SECONDS = 3600  # 1 hour with no message = a new visit
MAX_TOPICS = 4
MAX_TOPIC_LEN = 60

_DIGITS_RE = re.compile(r"\d{7,}")  # phone-number-like runs
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_MENTION_RE = re.compile(r"@\w+\b")


def format_gap(seconds: float) -> str:
    """Human gap, e.g. 'just now', '5 minutes ago', '3 hours ago'."""
    seconds = max(0, int(seconds))
    if seconds < 60:
        return "just now"
    minutes = seconds // 60
    if minutes < 60:
        unit = "minute" if minutes == 1 else "minutes"
        return f"{minutes} {unit} ago"
    hours = minutes // 60
    if hours < 24:
        unit = "hour" if hours == 1 else "hours"
        return f"{hours} {unit} ago"
    days = hours // 24
    unit = "day" if days == 1 else "days"
    return f"{days} {unit} ago"


def clean_topic(text: str) -> str:
    """Turn a message into a short storable topic, or '' to skip it.

    Skips very short messages and anything that looks like a phone
    number or an email — those are never stored.
    """
    if not text:
        return ""
    topic = _MENTION_RE.sub("", text)
    topic = re.sub(r"\s+", " ", topic).strip()
    if len(topic) < 4:
        return ""
    if _DIGITS_RE.search(topic) or _EMAIL_RE.search(topic):
        return ""
    if len(topic) > MAX_TOPIC_LEN:
        topic = topic[:MAX_TOPIC_LEN].rstrip() + "…"
    return topic


class MemoryStore:
    """Per-user memory, in Redis when given, else a JSON file.

    Never raises on bad storage: a missing/corrupt file or a
    missing/corrupt Redis value just means an empty record.
    ``note_visit`` is async in both modes so the bot has one
    uniform call — the JSON path simply does its sync work inside.
    """

    def __init__(self, path: str | None = None,
                 redis_client=None) -> None:
        self._redis = redis_client
        self.path = path or os.environ.get(
            "MEMORY_PATH",
            os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "memory.json"))
        self._data: dict[str, dict] = {}
        if self._redis is None:
            self._load()

    @property
    def backend(self) -> str:
        """'redis' or 'json file' — what this store is saving to."""
        return "redis" if self._redis is not None else "json file"

    def _load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self._data = {str(k): v for k, v in data.items()
                              if isinstance(v, dict)}
        except FileNotFoundError:
            self._data = {}
        except (OSError, ValueError) as exc:
            logger.warning("Memory file %s unreadable (%s); starting empty",
                           self.path, exc)
            self._data = {}

    def _save(self) -> None:
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError as exc:
            logger.warning("Could not save memory file %s (%s)",
                           self.path, exc)

    def _load_record(self, raw) -> dict | None:
        """Parse one stored record; None when missing/corrupt."""
        if raw is None:
            return None
        try:
            rec = json.loads(raw)
        except (ValueError, TypeError):
            return None
        return rec if isinstance(rec, dict) else None

    def _apply_visit(self, rec: dict | None, user_id: int,
                     first_name: str, text: str,
                     now: float) -> tuple[dict, dict]:
        """Update a record dict; return (record, visit info).

        Pure record logic, shared by both backends — the backends
        only differ in where the record is loaded from and saved to.
        """
        if rec is None:
            rec = {
                "first_name": first_name or "friend",
                "first_seen": now,
                "last_seen": now,
                "visits": 1,
                "topics": [],
            }
            is_returning = False
            gap = 0.0
        else:
            gap = now - rec.get("last_seen", now)
            is_returning = gap >= RETURN_GAP_SECONDS
            if is_returning:
                rec["visits"] = rec.get("visits", 1) + 1
            rec["last_seen"] = now
            if first_name:
                rec["first_name"] = first_name

        previous_topics = list(rec.get("topics", []))
        topic = clean_topic(text or "")
        if topic and (not previous_topics
                      or previous_topics[-1].lower() != topic.lower()):
            rec["topics"] = (previous_topics + [topic])[-MAX_TOPICS:]

        return rec, {
            "user_id": user_id,
            "first_name": rec["first_name"],
            "visits": rec["visits"],
            "is_returning": is_returning,
            "gap_seconds": gap,
            "topics": list(rec["topics"]),
            "previous_topics": previous_topics,
            "first_seen": rec["first_seen"],
            "last_seen": rec["last_seen"],
        }

    async def note_visit(self, user_id: int, first_name: str,
                         text: str, now: float | None = None) -> dict:
        """Record a message from a user; return the visit info.

        The returned dict has: user_id, first_name, visits,
        is_returning (True when the last message was more than
        RETURN_GAP_SECONDS ago), gap_seconds, topics (all stored
        topics, oldest first) and previous_topics (topics from
        before this message — what the user talked about last time).
        """
        now = time.time() if now is None else now
        if self._redis is not None:
            key = user_key(user_id)
            try:
                raw = await self._redis.get(key)
            except Exception as exc:
                logger.warning("Redis GET %s failed (%s); "
                               "treating as a new record", key, exc)
                raw = None
            rec, visit = self._apply_visit(
                self._load_record(raw), user_id, first_name, text, now)
            try:
                await self._redis.set(key, json.dumps(
                    rec, ensure_ascii=False))
            except Exception as exc:
                logger.warning("Redis SET %s failed (%s)", key, exc)
            return visit

        key = str(user_id)
        rec, visit = self._apply_visit(
            self._data.get(key), user_id, first_name, text, now)
        self._data[key] = rec
        self._save()
        return visit

    def memory_line(self, visit: dict | None) -> str:
        """One or two short lines for the AI prompt, or '' for a new user.

        A returning friend gets a welcome-back cue plus the last
        topic; a user mid-conversation gets a short reminder of who
        they are. A brand-new user gets nothing — the bot just gists
        normally and must not invent a memory.
        """
        if not visit:
            return ""
        prev = visit.get("previous_topics") or []
        if visit.get("visits", 1) <= 1 and not prev:
            return ""  # brand-new user, nothing to remember yet
        name = visit.get("first_name") or "friend"
        if visit.get("is_returning"):
            line = (f"You remember {name}: visit "
                    f"{visit['visits']}, last here "
                    f"{format_gap(visit.get('gap_seconds', 0))}.")
            if prev:
                line += f" Last time they talked about {prev[-1]}."
            line += (" Greet them like a returning friend — a short "
                     "welcome back and a small tease about that last "
                     "topic fits, but only if it feels natural.")
            return line
        line = (f"You know {name} — visit {visit['visits']}, last "
                f"chatted {format_gap(visit.get('gap_seconds', 0))}.")
        if prev:
            line += f" Recent topics: {'; '.join(prev[-2:])}."
        return line
