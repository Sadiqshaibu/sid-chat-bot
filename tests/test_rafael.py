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


if __name__ == "__main__":
    unittest.main()
