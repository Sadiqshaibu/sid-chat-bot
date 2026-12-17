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
- **Tired mode:** if the same user gets more than **3 AI replies in
  60 seconds**, the bot says *"I'm a bit tired right now, try again
  in a minute 😅"* and skips the AI call (same idea as the Ivy bot).
- **It never claims to be human.** If asked, it says it is an AI
  assistant bot. It never shares private info, and it never gives
  money/crypto/gambling advice.

## Files

| File | Wetin e be |
|---|---|
| `bot.py` | Telegram side (python-telegram-bot v20+, async). |
| `rafael.py` | The brain: Rafael's personality, AI call, rate limit, trigger rules. Testable offline. |
| `tests/test_rafael.py` | Offline unit tests for the brain (no token, no network). |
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
   `AI_MODEL=llama-3.3-70b-versatile`.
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
   - `AI_MODEL` — `llama-3.3-70b-versatile` (same — default is in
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
  very busy, the bot's own cooldown (3 replies per user per minute)
  keeps usage small.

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
4. Spam it 4 times fast from one account → the 4th reply must be a
   "tired" line, not an AI answer.
5. Ask it "are you human?" → it must say it is an AI bot.
6. Ask it for a coin tip → it must refuse money advice, short and
   polite.
