# SID-UPDATE Chat Bot — Rafael for Telegram 💬

A separate Telegram bot that chats inside a group **like Rafael**:
sharp, playful Naija guy, short and to the point, light pidgin for
gist, clean English for serious matter. It feels like Rafael is the
one chatting in the group.

This is a **separate bot** from the SID Airdrop bot
([@SidAirdropBot](https://t.me/SidAirdropBot)). That bot still handles
points/tasks/withdrawals. This one only chats.

## How it behaves

- **In a group**, it answers when:
  - someone mentions it (`@YourBotUsername`), or
  - someone **replies** to one of its messages, or
  - someone addresses it by name ("Rafael...") — most times, not
    every time, so it is not chatty.
  - Every other group message: it stays quiet. No noise.
- **In a DM**, `/start` gives a short intro and it answers messages.
- **Replies are short** — usually 1–3 sentences.
- **It remembers people.** First name, how many times they have
  visited, when they were last here, and the last few things they
  talked about — so when someone comes back after a while, Leon
  greets them like a returning friend ("Welcome back Sadiq! Still
  dey sell that telegram premium? 😂") and can tease them about the
  last gist. First names and gist topics only — never phone numbers,
  addresses, or anything private.
- **Six intelligences.** Leon's prompt teaches it to use critical
  thinking (check claims, call out false info and scams), emotional
  intelligence (read and match the person's mood), language
  intelligence (pidgin, slang, typos, mixed English/pidgin),
  spatial intelligence (places, directions, distances), social
  intelligence (read the room, welcome newcomers, calm small
  arguments), and decision-making (weigh options out loud, then
  recommend the best one).
- **It has a will of its own.** Leon is not a yes-man: he disagrees
  when someone is wrong (with the reason), says no to silly or wrong
  requests, and says what he actually thinks — blunt is fine, cruel
  is not. If someone repeats the same message over and over or spams
  greetings, he calls it out like a real person ("Omo, you don greet
  me five times now — wetin you want sef?") instead of answering it
  again the same way.
- **Few emojis.** Most replies have no emoji at all; at most one,
  and only when it really adds something. Never an emoji in every
  reply.
- **Stickers, sometimes.** Stickers the community sends are saved
  into a bank, and about 1 in 8 short casual replies go out as a
  sticker instead of text — never sticker + text together, never for
  questions or serious messages. To seed the bank, send Leon some
  stickers in DM (or in the group — any sticker he sees gets saved).
- **No rate limit:** replies are unlimited, per Sadiq's choice
  (2026-12-17). The "tired" lines still exist in the code but are
  not enforced.
- **It never claims to be human.** If asked, it says it is an AI
  assistant bot. It never shares private info, and it never gives
  money/crypto/gambling advice.

## Files

| File | Wetin e be |
|---|---|
| `bot.py` | Telegram side (python-telegram-bot v20+, async). |
| `rafael.py` | The brain: Rafael's personality, AI call, rate limit, trigger rules, repeat tracker. Testable offline. |
| `brain.py` | The ONE brain: Redis key names + client factory (`REDIS_URL`). Testable offline. |
| `memory.py` | Memory of people: visits, last seen, recent topics — Redis when given, JSON file fallback. Testable offline. |
| `stickers.py` | Sticker bank: file_ids the community sent, 1-in-8 sticker replies, casual-reply guard — Redis when given, JSON file fallback. Testable offline. |
| `memory.json` | The memory itself (JSON fallback only) — created at runtime, gitignored, never commit it. |
| `stickers.json` | The sticker bank itself (JSON fallback only) — created at runtime, gitignored, never commit it. |
| `tests/test_rafael.py` | Offline unit tests for the brain (no token, no network). |
| `tests/test_stickers.py` | Offline unit tests for the sticker bank and sticker decision. |
| `tests/test_memory.py` | Offline unit tests for the memory store. |
| `tests/test_brain.py` | Offline unit tests for the Redis brain (fake in-memory Redis). |
| `requirements.txt` | Python packages for local run. |
| `deploy/run_all.py` | Launcher for Render: tiny health server + bot subprocess. |
| `deploy/requirements-deploy.txt` | Packages for Render. |
| `deploy/render.yaml` | Render Blueprint (copy to repo root — see Step 3). |
| `.env.example` | Placeholder settings — copy to `.env`, never commit real keys. |
| `.gitignore` | Keeps `.env` and local files out of git. |

## Step 1 — Create the bot on BotFather

1. Open Telegram → search **@BotFather** → send `/newbot`.
2. Give it a name, e.g. **SID Chat** (or any name you like).
3. Give it a username, e.g. **SidChatBot** (must end in `bot`).
4. BotFather gives you a **token** — long text like
   `123456789:AAE...`. Copy it. **Never post it in a chat or on
   GitHub.**
5. Still in BotFather, send `/setprivacy` → pick your bot → choose
   **Disable** — so the bot can see group messages. (If privacy
   stays on, it only sees mentions/replies, and the name-trigger
   will not work.)

## Step 2 — Get the AI key (the brain)

The bot needs an OpenAI-compatible chat API key. Two free-friendly
options — pick one:

**Option A — Groq (default, recommended).** Free tier, fast.
1. Go to **https://console.groq.com** → sign up free.
2. **API Keys** → **Create API Key** → copy it.
3. Defaults already point here:
   `AI_API_BASE_URL=https://api.groq.com/openai/v1`,
   `AI_MODEL=openai/gpt-oss-120b`.
   (Groq free tier has rate limits — plenty for a small group. If a
   model name stops working, check
   https://console.groq.com/docs/models and update `AI_MODEL`.)

**Option B — OpenRouter (free models).** Also free for `:free` models.
1. Go to **https://openrouter.ai** → sign up → **Keys** → create one.
2. Set `AI_API_BASE_URL=https://openrouter.ai/api/v1` and
   `AI_MODEL=meta-llama/llama-3.3-70b-instruct:free`
   (or any other `:free` model from https://openrouter.ai/models).

The key only ever lives in your local `.env` and in Render's
dashboard — nowhere else.

## Step 3 — Put it on GitHub + Render (free)

Same pattern as the SID Airdrop bot — one Render free web service
runs the bot (long polling) plus a tiny health server so Render can
see it is alive.

1. **GitHub:** create a repo, e.g. **sid-chat-bot** (Public), and
   upload everything in this folder — **except** `.env`
   (`.gitignore` already blocks it).
   **One extra step:** copy `deploy/render.yaml` to the **root** of
   the repo too (Render looks for it there for Blueprint deploys).
2. **Render:** render.com → sign up (GitHub login is easiest) →
   **New → Web Service** (or **New → Blueprint** and pick the repo —
   settings fill themselves).
   - **Name:** sid-chat-bot
   - **Runtime:** Python
   - **Build Command:** `pip install -r deploy/requirements-deploy.txt`
   - **Start Command:** `python deploy/run_all.py`
   - **Plan:** Free
3. **Environment Variables** (Render dashboard → Environment → Add):
   - `BOT_TOKEN` — the token from BotFather
   - `AI_API_KEY` — the Groq (or OpenRouter) key
   - `AI_API_BASE_URL` — `https://api.groq.com/openai/v1` (already
     in render.yaml as a default; change only if you use OpenRouter)
   - `AI_MODEL` — `openai/gpt-oss-120b` (same — default is in
     render.yaml)
4. Tap **Deploy**. When it shows **Live** 🟢, copy the address
   (like `https://sid-chat-bot.onrender.com`).

## Step 4 — Add it to the group

1. Open your Telegram group → group info → **Add members** → search
   your bot's username → add it.
2. Make it **admin** (group info → Administrators → add the bot).
   Admin is what lets it read messages and reply. Without admin,
   Telegram privacy may block it from seeing ordinary messages.
3. Test it: send `@YourBotUsername how far?` in the group — it
   should answer in Rafael's voice. Then try replying to its message.

## Free-tier behaviour (important)

- Render free services **sleep after ~15 minutes** with no traffic.
  The first message after sleep can take 30–60 seconds to wake the
  service, then the bot answers. That is normal.
- Keep it awake the same way as the airdrop bot: a small
  **keep-alive ping to `https://<your-service>.onrender.com/health`
  every ~10 minutes** (Rafael runs one from his side). The bot still
  needs the ping because polling alone does not count as web traffic.
- Groq's free tier also has its own rate limits. If the group is
  very busy, Groq itself may block a flood of calls — the bot now
  retries once after waiting (Retry-After header, capped at 60s, or
  20s by default) before answering with its "brain jam" line.
- **One brain — Redis, never resets.** ALL of Leon's memory lives
  in one permanent Redis store (a Render Key Value instance), set
  with the `REDIS_URL` env var on the service:
  - People: key `leon:user:<telegram_user_id>` -> JSON record
    (first_name, first_seen, last_seen, visits, topics).
  - Stickers: key `leon:stickers` -> JSON list of sticker file_ids
    (capped at 50, deduped).
  - Redis never wipes on redeploy, so from the moment the brain
    goes live Leon never forgets anybody or any sticker again.
  - Without `REDIS_URL` the bot falls back to the JSON files
    (`memory.json`, `stickers.json`) exactly as before — and those
    still reset on redeploy, because Render's free disk wipes.
  - Honest note: memory saved BEFORE this change lived only on the
    old free disk, so it does not carry over. Leon starts fresh on
    the Redis brain the day it goes live, and from then on nothing
    resets again. (The "Daddy/oga" fact about Sadiq does not need
    moving — it is already permanent in the prompt + boss check.)
  - The bot logs `memory backend: redis` or `memory backend: json
    file` at startup, so you can see which one it is using.

## Run it locally (test only)

```bash
cp .env.example .env   # then fill BOT_TOKEN + AI_API_KEY inside .env
pip install -r requirements.txt
python bot.py          # Ctrl+C to stop. Do NOT run this and Render
                       # at the same time — Telegram allows only one
                       # polling connection, the two go fight.
```

Run the offline tests (no token, no network needed):

```bash
python -m unittest discover -s tests -v
```

## After deploy — checklist ✅

1. DM the bot → `/start` → it must answer with the short intro.
2. In the group, mention it → it answers in Rafael's voice.
3. Reply to its message → it answers again.
4. Spam it 4 times fast from one account → it answers every time
   (no rate limit — unlimited replies, per Sadiq's choice).
5. Ask it "are you human?" → it must say it is an AI bot.
6. Ask it for a coin tip → it must refuse money advice, short and
   polite.
7. Chat with it, wait over an hour, say "Hi" → it should greet you
   like a returning friend and may tease you about the last gist.
8. Say "hi" three times in a row → on the third one it should call
   you out instead of greeting you again.
9. Send it some stickers in DM → about 1 in 8 short casual replies
   after that should come back as a sticker instead of text.
10. With `REDIS_URL` set: chat with it, redeploy the service, then
    chat again → it should still remember you (same visits, same
    last topics). Without `REDIS_URL` the memory resets on redeploy
    — that is the JSON fallback, not a bug.
