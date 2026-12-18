#!/usr/bin/env python3
"""
SID-UPDATE chat bot — Telegram side.

A group AI chat bot that talks like Rafael: sharp, playful Naija guy,
short and to the point, light pidgin for gist, clean English when the
matter serious.

How it answers in a group:
  * Someone mentions it (@username)  -> always answers.
  * Someone replies to one of its messages -> always answers.
  * Someone addresses it by name ("Rafael") -> answers most times.
  * Every other group message -> stays quiet, e no be noise maker.

DMs: /start gives a short intro. In a DM the bot answers any message.

Rate limit: none — unlimited replies, per Sadiq's choice (2026-12-17).
Groq's own free-tier limits still apply: if Groq blocks a flood of
calls, the bot answers with its "brain jam" line instead.

Memory: the bot remembers people (first name, visits, last seen,
recent gist topics) in ONE brain — a Redis store (see brain.py)
when REDIS_URL is set, so memory never resets on redeploy. Without
REDIS_URL it falls back to memory.json on disk, exactly as before
(and that file still wipes on Render's free tier at redeploy).

Independent mind: Leon has his own opinions — he disagrees when
someone is wrong, says no to silly requests, and calls out abnormal
behaviour (e.g. someone spamming "hi" in a loop). A repeat tracker
spots the same message 3 times in a row and tells the brain to call
it out instead of answering it again.

Stickers: stickers the community sends are saved to the same Redis
brain (``leon:stickers``), or to stickers.json when there is no
Redis — and about 1 in 8 short casual replies go out as a sticker
instead of text — never for questions or serious messages.

Config (environment variables, see .env.example):
  BOT_TOKEN        Telegram bot token from @BotFather (required)
  AI_API_KEY       Key for the OpenAI-compatible AI service (required
                   for real replies; without it the bot says so)
  AI_API_BASE_URL  Default: Groq https://api.groq.com/openai/v1
  AI_MODEL         Default: openai/gpt-oss-120b
  REDIS_URL        URL of the Redis brain (Render Key Value).
                   When set, ALL memory (people + stickers) lives in
                   Redis and never resets. When unset, the JSON files
                   are used instead.

Run:  python bot.py
"""

from __future__ import annotations

import os

# --- Proxy sanitization FIRST, before importing httpx/telegram. ---
# Some hosts export a NO_PROXY value with unbracketed IPv6 entries that
# make httpx crash with "Invalid port" errors (this VM does). Pin it to
# plain localhost values; HTTP(S)_PROXY settings are left untouched.
# deploy/run_all.py does the same before launching this file, but the
# guard belongs here too so `python bot.py` works on its own.
os.environ["NO_PROXY"] = "localhost,127.0.0.1"
os.environ["no_proxy"] = "localhost,127.0.0.1"

import logging
import time
from collections import deque

import httpx
from telegram import Update
from telegram.ext import (Application, CommandHandler, ContextTypes,
                          MessageHandler, filters)

import memory as user_memory
import brain
import rafael
import stickers

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("sid-chat-bot")

# Short in-memory chat history per chat, so replies have context.
# (Last 6 messages only — the bot has short memory on purpose.)
HISTORY_PER_CHAT = 6
_history: dict[int, deque] = {}

# One shared HTTP client for AI calls.
_ai_client: httpx.AsyncClient | None = None

# ONE brain: all memory (people + stickers) lives in Redis when
# REDIS_URL is set, and never resets on redeploy. Without it, the
# JSON files are used exactly as before. The client is created once
# at startup; from_url does not connect yet, so this never blocks.
_redis_client = brain.create_client()

# Memory of people (first name, visits, last seen, recent topics).
# Redis brain when REDIS_URL is set, else memory.json on disk.
_memory_store = user_memory.MemoryStore(redis_client=_redis_client)

# Repeat tracker: spots the same message 3 times in a row from one
# user, so the bot calls it out instead of answering it again.
_repeat_tracker = rafael.RepeatTracker()

# Sticker bank: file_ids of stickers the community has sent.
# Same Redis brain when REDIS_URL is set, else stickers.json.
_sticker_bank = stickers.StickerBank(redis_client=_redis_client)


def _history_for(chat_id: int) -> deque:
    return _history.setdefault(chat_id, deque(maxlen=HISTORY_PER_CHAT))


def _remember(chat_id: int, role: str, content: str) -> None:
    _history_for(chat_id).append({"role": role, "content": content})


async def _ai_reply(chat_id: int, user_text: str,
                    memory_line: str = "") -> str:
    """Get Rafael's reply, or a short fallback line if the brain is off."""
    global _ai_client
    config = rafael.ai_config_from_env()
    if not config["api_key"] or config["api_key"].startswith("PASTE_"):
        return rafael.NO_KEY_LINE
    if _ai_client is None:
        _ai_client = httpx.AsyncClient()
    history = list(_history_for(chat_id))
    try:
        text = await rafael.ask_ai(_ai_client, config, history, user_text,
                                   memory_line=memory_line)
    except Exception:
        logger.exception("AI call failed")
        return rafael.AI_ERROR_LINE
    _remember(chat_id, "user", user_text)
    _remember(chat_id, "assistant", text)
    return text


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Short intro, for DMs (/start)."""
    username = context.bot.username or "sidchatbot"
    await update.message.reply_text(
        rafael.START_TEXT.format(username=username))


async def help_cmd(update: Update,
                   context: ContextTypes.DEFAULT_TYPE) -> None:
    username = context.bot.username or "sidchatbot"
    await update.message.reply_text(
        rafael.HELP_TEXT.format(username=username))


async def on_message(update: Update,
                     context: ContextTypes.DEFAULT_TYPE) -> None:
    """Group + DM message handler: decide, rate-limit, answer."""
    msg = update.message
    if msg is None or not msg.text:
        return

    chat = msg.chat
    is_group = chat.type in ("group", "supergroup")
    bot_username = context.bot.username or ""
    text = msg.text.strip()
    user = msg.from_user
    user_id = user.id if user else 0
    first_name = user.first_name if user else "friend"

    # --- Remember this person (every message, answered or not). ---
    # Visits count sessions (a new session after 1h away); the last
    # few topics are kept so the bot can greet a returning friend
    # and tease them about the last gist. First names and topics
    # only — never phone numbers or addresses.
    clean = rafael.strip_mention(text, bot_username)
    if not clean:
        clean = text
    visit = await _memory_store.note_visit(user_id, first_name, clean,
                                           now=time.time())
    memory_line = _memory_store.memory_line(visit)
    # Sadiq is the boss (oga); Leon is his boy. Only the real Sadiq
    # (by user id, not by name) gets the boss note.
    boss = rafael.boss_note(user_id)
    if boss:
        memory_line = f"{memory_line}\n{boss}" if memory_line else boss

    # --- Repeat call-out: same message 3 times in a row? ---
    # Recorded for every message (answered or not), so a "hi" loop
    # in a group is caught even before the bot is mentioned. The
    # note goes to the brain, which calls it out like a real person.
    repeat_note = _repeat_tracker.note(user_id, clean)
    if repeat_note:
        memory_line = f"{memory_line} {repeat_note}".strip()

    # --- Should we answer? ---
    if is_group:
        is_reply_to_bot = bool(
            msg.reply_to_message
            and msg.reply_to_message.from_user
            and msg.reply_to_message.from_user.id == context.bot.id
        )
        decision = rafael.decide_reply(text, bot_username, is_reply_to_bot)
        if decision == "never":
            return  # ordinary gist — stay quiet
    # In a DM, every message gets an answer.

    # --- No rate limit: Sadiq wants unlimited replies. ---
    # (The Cooldown class still exists in rafael.py and is tested, but
    # it is not enforced — the bot answers every trigger.)

    # --- Sticker sometimes: 1 in 8 short casual replies. ---
    # Decided BEFORE the AI call, so a sticker reply costs no Groq
    # call. Never sticker + text together, never for questions or
    # serious messages — only short casual gist. Empty bank = text.
    if stickers.should_send_sticker(stickers.is_casual_reply(clean),
                                    await _sticker_bank.is_empty()):
        file_id = await _sticker_bank.pick()
        if file_id:
            prompt = f"{first_name}: {clean}"
            _remember(chat.id, "user", prompt)
            _remember(chat.id, "assistant", "[sticker]")
            await msg.reply_sticker(sticker=file_id)
            return

    # --- Ask the brain ---
    prompt = f"{first_name}: {clean}"
    reply = await _ai_reply(chat.id, prompt, memory_line=memory_line)
    await msg.reply_text(reply)


async def on_sticker(update: Update,
                     context: ContextTypes.DEFAULT_TYPE) -> None:
    """Save a sticker the community sent into the bank.

    Leon reuses the community's own sticker culture — that is how a
    real person behaves. No reply, just banking the file_id.
    """
    msg = update.message
    if msg is None or msg.sticker is None:
        return
    await _sticker_bank.add(msg.sticker.file_id)


def build_app(token: str) -> Application:
    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND, on_message))
    app.add_handler(MessageHandler(filters.Sticker.ALL, on_sticker))
    return app


def main() -> None:
    token = os.environ.get("BOT_TOKEN", "")
    if not token or token.startswith("PASTE_"):
        raise SystemExit(
            "BOT_TOKEN is missing. Create the bot with @BotFather, put "
            "the token in .env (local) or in Render environment variables, "
            "then start again. See README.md.")
    logger.info("SID chat bot starting… (AI base: %s, model: %s)",
                os.environ.get("AI_API_BASE_URL",
                               rafael.DEFAULT_API_BASE_URL),
                os.environ.get("AI_MODEL", rafael.DEFAULT_MODEL))
    logger.info("memory backend: %s", _memory_store.backend)
    build_app(token).run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
