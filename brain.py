#!/usr/bin/env python3
"""
Leon chat bot — the ONE brain.

All of Leon's memories live in one permanent place: a Redis store
(Render Key Value). One store, two kinds of memory:

  * People:  ``leon:user:<telegram_user_id>`` -> JSON record
    (first_name, first_seen, last_seen, visits, topics) — the same
    record shape memory.py has always used.
  * Stickers: ``leon:stickers`` -> JSON list of sticker file_ids
    (capped at 50, deduped) — the same shape stickers.py uses.

Redis never resets on redeploy, unlike Render's free disk — so once
the brain is on Redis, Leon never forgets again. The JSON files are
kept as a fallback: when no Redis client is given (REDIS_URL unset),
both stores behave exactly as they did before, on disk.

This module is the only place that knows the key names and how to
build a client. The `redis` package import is lazy (inside
create_client) so unit tests can pass a fake client and never need
the real package installed.
"""

from __future__ import annotations

import os

REDIS_URL_ENV = "REDIS_URL"

USER_KEY_PREFIX = "leon:user:"
STICKERS_KEY = "leon:stickers"


def user_key(user_id: int) -> str:
    """Redis key for one person's memory record."""
    return f"{USER_KEY_PREFIX}{user_id}"


def create_client(url: str | None = None):
    """Build a Redis client from REDIS_URL, or None when unset.

    Returns a ``redis.asyncio.Redis`` with decode_responses=True, so
    GET returns plain strings (JSON straight out). Returns None when
    there is no URL — the caller then falls back to the JSON files.
    Raises if the URL is set but unusable; the caller should let
    that fail loudly at startup, not silently lose memory.
    """
    url = url or os.environ.get(REDIS_URL_ENV, "")
    if not url:
        return None
    import redis.asyncio as aioredis
    return aioredis.from_url(url, decode_responses=True)
