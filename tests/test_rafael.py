#!/usr/bin/env python3
"""Offline tests for the SID chat bot brain (rafael.py).

Run from the project root, no token or network needed:

    python -m unittest discover -s tests -v
"""

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import httpx  # noqa: E402
import rafael  # noqa: E402


class TestCooldown(unittest.TestCase):
    def test_three_replies_allowed_then_limited(self):
        cd = rafael.Cooldown(max_replies=3, window=60)
        self.assertTrue(cd.allow(1, now=1000.0))
        self.assertTrue(cd.allow(1, now=1001.0))
        self.assertTrue(cd.allow(1, now=1002.0))
        # 4th reply inside the window -> tired mode, no AI call.
        self.assertFalse(cd.allow(1, now=1003.0))

    def test_window_expiry_resets_limit(self):
        cd = rafael.Cooldown(max_replies=3, window=60)
        for t in (1000.0, 1001.0, 1002.0):
            self.assertTrue(cd.allow(1, now=t))
        self.assertFalse(cd.allow(1, now=1003.0))
        # After the 60s window slides past, the user can talk again.
        self.assertTrue(cd.allow(1, now=1065.0))

    def test_users_are_tracked_separately(self):
        cd = rafael.Cooldown(max_replies=3, window=60)
        for _ in range(3):
            self.assertTrue(cd.allow(1, now=1000.0))
        self.assertFalse(cd.allow(1, now=1001.0))
        # A different user is not affected.
        self.assertTrue(cd.allow(2, now=1001.0))

    def test_tired_line_is_a_real_line(self):
        cd = rafael.Cooldown()
        line = cd.tired_line()
        self.assertIn(line, rafael.TIRED_LINES)
        self.assertIn("minute", line)


class TestTriggers(unittest.TestCase):
    def test_mention_triggers(self):
        self.assertTrue(rafael.mentions_bot("hello @SidChatBot", "SidChatBot"))
        self.assertTrue(rafael.mentions_bot("@SidChatBot how far?", "SidChatBot"))
        self.assertFalse(rafael.mentions_bot("hello everybody", "SidChatBot"))
        # A different username does not trigger.
        self.assertFalse(rafael.mentions_bot("hello @OtherBot", "SidChatBot"))

    def test_strip_mention(self):
        self.assertEqual(
            rafael.strip_mention("@SidChatBot how far?", "SidChatBot"),
            "how far?")
        self.assertEqual(
            rafael.strip_mention("how far @SidChatBot", "SidChatBot"),
            "how far")

    def test_name_address(self):
        self.assertTrue(rafael.addresses_by_name("Rafael, how far?"))
        self.assertTrue(rafael.addresses_by_name("omo rafael don come"))
        self.assertFalse(rafael.addresses_by_name("hello everybody"))

    def test_decide_reply(self):
        rng = random.Random(0)
        # @mention -> always.
        self.assertEqual(
            rafael.decide_reply("hi @SidChatBot", "SidChatBot", False, rng),
            "always")
        # Reply to the bot -> always.
        self.assertEqual(
            rafael.decide_reply("lol", "SidChatBot", True, rng), "always")
        # Ordinary gist -> never.
        self.assertEqual(
            rafael.decide_reply("good morning all", "SidChatBot", False, rng),
            "never")
        # Name mention -> "maybe" or "never", never "always".
        self.assertIn(
            rafael.decide_reply("Rafael abeg", "SidChatBot", False, rng),
            ("maybe", "never"))


class TestPersonality(unittest.TestCase):
    def test_system_prompt_covers_the_rules(self):
        prompt = rafael.RAFAEL_SYSTEM_PROMPT
        self.assertIn("pidgin", prompt.lower())
        self.assertIn("never claim to be human", prompt.lower())
        self.assertIn("private information", prompt.lower())
        self.assertIn("money", prompt.lower())
        self.assertIn("1-3 sentences", prompt)

    def test_system_prompt_covers_the_six_intelligences(self):
        prompt = rafael.RAFAEL_SYSTEM_PROMPT.lower()
        self.assertIn("critical thinking", prompt)
        self.assertIn("emotional", prompt)
        self.assertIn("language intelligence", prompt)
        self.assertIn("spatial", prompt)
        self.assertIn("social", prompt)
        self.assertIn("decision", prompt)

    def test_system_prompt_varies_greetings(self):
        # Replies must not loop "how far?" / "wetin dey?" back at
        # every greeting — the prompt must say to vary them.
        prompt = rafael.RAFAEL_SYSTEM_PROMPT.lower()
        self.assertIn("vary your greetings", prompt)
        self.assertIn("loops forever", prompt)

    def test_system_prompt_names_sadiq_as_boss(self):
        # Leon must never forget Sadiq is his boss (oga) and Leon is
        # his boy — and that only the real Sadiq counts. For fun,
        # Leon calls him Daddy.
        prompt = rafael.RAFAEL_SYSTEM_PROMPT
        self.assertIn("@SiDUpdatE_TG", prompt)
        self.assertIn("your boss", prompt.lower())
        self.assertIn("you are his boy", prompt.lower())
        self.assertIn("his word is final", prompt.lower())
        self.assertIn("daddy", prompt.lower())
        # Boss questions get a confident, sassy answer, Ivy-style.
        self.assertIn("who else you think say fit command me",
                      prompt.lower())

    def test_boss_note_only_for_sadiq_id(self):
        self.assertIn("boss", rafael.boss_note(7086579122).lower())
        self.assertEqual(rafael.boss_note(12345), "")
        self.assertEqual(rafael.boss_note(0), "")

    def test_clean_reply_strips_code_fences(self):
        # The exact glitch seen live: stray ``` at the end of a reply.
        self.assertEqual(
            rafael.clean_reply("Omo, you dey here steady! 😎```"),
            "Omo, you dey here steady! 😎")
        self.assertEqual(
            rafael.clean_reply("```Wassup o! 😂```"), "Wassup o! 😂")
        self.assertEqual(
            rafael.clean_reply("Hi! How you dey? 😎"),
            "Hi! How you dey? 😎")

    def test_system_prompt_covers_independent_mind(self):
        # Leon has a will of his own: own mind, disagrees, no yes-man.
        prompt = rafael.RAFAEL_SYSTEM_PROMPT.lower()
        self.assertIn("independent mind", prompt)
        self.assertIn("own mind", prompt)
        self.assertIn("yes-man", prompt)
        self.assertIn("disagree", prompt)
        self.assertIn("call it out", prompt)

    def test_system_prompt_minimizes_emojis(self):
        # The model copies the examples, so the examples must be
        # nearly emoji-free — at most one emoji in the whole prompt.
        prompt = rafael.RAFAEL_SYSTEM_PROMPT
        self.assertIn("most replies have no emoji", prompt.lower())
        self.assertIn("at most one emoji", prompt.lower())
        emojis = [c for c in prompt if ord(c) > 0x2500]
        self.assertLessEqual(len(emojis), 1, f"emojis left: {emojis}")

    def test_env_defaults_point_at_groq_free_tier(self):
        cfg = rafael.ai_config_from_env()
        self.assertEqual(cfg["base_url"], rafael.DEFAULT_API_BASE_URL)
        self.assertEqual(cfg["model"], rafael.DEFAULT_MODEL)
        self.assertIn("groq", cfg["base_url"])

    def test_no_real_secrets_in_repo(self):
        # The example env file must contain placeholders only.
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, ".env.example")) as f:
            example = f.read()
        self.assertIn("PASTE_YOUR_BOT_TOKEN_HERE", example)
        self.assertIn("PASTE_YOUR_AI_API_KEY_HERE", example)


class TestRepeatTracker(unittest.TestCase):
    def test_three_same_in_a_row_calls_it_out(self):
        rt = rafael.RepeatTracker()
        self.assertEqual(rt.note(1, "hi"), "")
        self.assertEqual(rt.note(1, "hi"), "")
        note = rt.note(1, "hi")
        self.assertIn("3 times in a row", note)
        self.assertIn("call it out", note)

    def test_counter_resets_after_call_out(self):
        rt = rafael.RepeatTracker()
        rt.note(1, "hi")
        rt.note(1, "hi")
        rt.note(1, "hi")  # fires, counter resets
        self.assertEqual(rt.note(1, "hi"), "")
        self.assertEqual(rt.note(1, "hi"), "")
        self.assertIn("3 times in a row", rt.note(1, "hi"))

    def test_different_message_breaks_the_run(self):
        rt = rafael.RepeatTracker()
        rt.note(1, "hi")
        rt.note(1, "hi")
        self.assertEqual(rt.note(1, "wassup"), "")
        self.assertEqual(rt.note(1, "hi"), "")
        self.assertEqual(rt.note(1, "hi"), "")

    def test_case_and_space_insensitive(self):
        rt = rafael.RepeatTracker()
        rt.note(1, "Hi")
        rt.note(1, "HI ")
        self.assertIn("3 times in a row", rt.note(1, " hi "))

    def test_users_tracked_separately(self):
        rt = rafael.RepeatTracker()
        rt.note(1, "hi")
        rt.note(1, "hi")
        self.assertEqual(rt.note(2, "hi"), "")
        self.assertEqual(rt.note(2, "hi"), "")
        # User 1's third "hi" still fires.
        self.assertIn("3 times in a row", rt.note(1, "hi"))

    def test_empty_text_never_fires(self):
        rt = rafael.RepeatTracker()
        self.assertEqual(rt.note(1, ""), "")
        self.assertEqual(rt.note(1, "   "), "")


class TestAskAiRetry(unittest.IsolatedAsyncioTestCase):
    """ask_ai retries once on Groq 429s, and only on 429s."""

    def _config(self):
        return {"api_key": "test-key",
                "base_url": "https://example.invalid",
                "model": "test-model"}

    def _ok(self, text="Wassup!"):
        return httpx.Response(
            200, json={"choices": [{"message": {"content": text}}]},
            request=self._request())

    def _error(self, status, headers=None):
        # A real httpx.Response, so raise_for_status() behaves
        # exactly like it does against the live API.
        return httpx.Response(status, headers=headers or {},
                              request=self._request())

    @staticmethod
    def _request():
        # raise_for_status() needs a request attached to the response.
        return httpx.Request("POST", "https://example.invalid/v1")

    async def test_429_then_success_retries_once(self):
        client = _FakeClient([self._error(429), self._ok()])
        sleep = _FakeSleep()
        reply = await rafael.ask_ai(
            client, self._config(), [], "Sadiq: hi", sleep=sleep)
        self.assertEqual(reply, "Wassup!")
        self.assertEqual(client.posts, 2)
        # No Retry-After header -> the 20s default wait.
        self.assertEqual(sleep.waits, [20.0])

    async def test_429_uses_retry_after_header(self):
        client = _FakeClient(
            [self._error(429, {"retry-after": "5"}), self._ok()])
        sleep = _FakeSleep()
        await rafael.ask_ai(
            client, self._config(), [], "Sadiq: hi", sleep=sleep)
        self.assertEqual(sleep.waits, [5.0])

    async def test_429_caps_retry_after_at_60s(self):
        client = _FakeClient(
            [self._error(429, {"retry-after": "120"}), self._ok()])
        sleep = _FakeSleep()
        await rafael.ask_ai(
            client, self._config(), [], "Sadiq: hi", sleep=sleep)
        self.assertEqual(sleep.waits, [60.0])

    async def test_429_twice_raises(self):
        client = _FakeClient([self._error(429), self._error(429)])
        sleep = _FakeSleep()
        with self.assertRaises(httpx.HTTPStatusError):
            await rafael.ask_ai(
                client, self._config(), [], "Sadiq: hi", sleep=sleep)
        self.assertEqual(client.posts, 2)
        self.assertEqual(sleep.waits, [20.0])  # waited once, then gave up

    async def test_500_raises_immediately_without_retry(self):
        client = _FakeClient([self._error(500)])
        sleep = _FakeSleep()
        with self.assertRaises(httpx.HTTPStatusError):
            await rafael.ask_ai(
                client, self._config(), [], "Sadiq: hi", sleep=sleep)
        self.assertEqual(client.posts, 1)
        self.assertEqual(sleep.waits, [])  # never waited, never retried

    async def test_success_first_try_never_waits(self):
        client = _FakeClient([self._ok()])
        sleep = _FakeSleep()
        reply = await rafael.ask_ai(
            client, self._config(), [], "Sadiq: hi", sleep=sleep)
        self.assertEqual(reply, "Wassup!")
        self.assertEqual(client.posts, 1)
        self.assertEqual(sleep.waits, [])


class _FakeClient:
    """Minimal stand-in for httpx.AsyncClient: returns canned responses."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.posts = 0

    async def post(self, *args, **kwargs):
        self.posts += 1
        return self._responses.pop(0)


class _FakeSleep:
    """Records waits instead of actually sleeping."""

    def __init__(self):
        self.waits = []

    async def __call__(self, seconds):
        self.waits.append(seconds)


if __name__ == "__main__":
    unittest.main()
