#!/usr/bin/env python3
"""Offline tests for the Leon chat bot stickers (stickers.py).

Covers: sticker bank round-trip, dedup, 50 cap, corrupt/missing
file handling, the 1-in-8 sticker decision (seeded, deterministic),
and the casual-reply guard.

Run from the project root, no token or network needed:

    python -m unittest discover -s tests -v
"""

import json
import os
import random
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import stickers  # noqa: E402


def _bank_in(tmpdir):
    return stickers.StickerBank(path=os.path.join(tmpdir, "stickers.json"))


class TestStickerBank(unittest.IsolatedAsyncioTestCase):
    async def test_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            bank = _bank_in(tmp)
            self.assertTrue(await bank.add("CAACabc123"))
            self.assertTrue(await bank.add("CAACdef456"))
            # A fresh bank on the same file sees both stickers.
            bank2 = _bank_in(tmp)
            self.assertEqual(len(bank2), 2)
            self.assertIsNotNone(await bank2.pick(random.Random(0)))

    async def test_dedup(self):
        with tempfile.TemporaryDirectory() as tmp:
            bank = _bank_in(tmp)
            self.assertTrue(await bank.add("CAACabc123"))
            self.assertFalse(await bank.add("CAACabc123"))
            self.assertEqual(len(bank), 1)

    async def test_cap_50_drops_oldest(self):
        with tempfile.TemporaryDirectory() as tmp:
            bank = _bank_in(tmp)
            for i in range(55):
                await bank.add(f"sticker-{i:02d}")
            self.assertEqual(len(bank), 50)
            # Oldest five dropped, newest kept.
            self.assertNotIn("sticker-00", bank._ids)
            self.assertNotIn("sticker-04", bank._ids)
            self.assertIn("sticker-05", bank._ids)
            self.assertIn("sticker-54", bank._ids)

    async def test_missing_file_starts_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            bank = _bank_in(tmp)
            self.assertEqual(len(bank), 0)
            self.assertIsNone(await bank.pick())
            self.assertTrue(await bank.add("CAACabc123"))
            self.assertEqual(len(bank), 1)

    async def test_corrupt_file_starts_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "stickers.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write("{not json at all")
            bank = stickers.StickerBank(path=path)
            self.assertEqual(len(bank), 0)
            self.assertTrue(await bank.add("CAACabc123"))

    async def test_empty_and_bad_values_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            bank = _bank_in(tmp)
            self.assertFalse(await bank.add(""))
            self.assertFalse(await bank.add(None))
            self.assertEqual(len(bank), 0)


class TestStickerDecision(unittest.TestCase):
    def test_never_when_not_casual(self):
        rng = random.Random(0)
        self.assertFalse(stickers.should_send_sticker(False, False, rng))

    def test_never_when_bank_empty(self):
        rng = random.Random(0)
        self.assertFalse(stickers.should_send_sticker(True, True, rng))

    def test_about_one_in_eight(self):
        # Seeded: 1000 casual replies with stickers in the bank.
        rng = random.Random(1234)
        hits = sum(1 for _ in range(1000)
                   if stickers.should_send_sticker(True, False, rng))
        self.assertGreaterEqual(hits, 80)
        self.assertLessEqual(hits, 180)

    def test_is_casual_reply(self):
        self.assertTrue(stickers.is_casual_reply("hi"))
        self.assertTrue(stickers.is_casual_reply("Wassup"))
        self.assertTrue(stickers.is_casual_reply(
            "I sabi play football pass everybody for here"))
        # Questions are not casual — the bot must answer them.
        self.assertFalse(stickers.is_casual_reply("How far be Keffi to Abuja?"))
        self.assertFalse(stickers.is_casual_reply("Tecno or Infinix, which I go buy?"))
        # Long messages are not casual.
        self.assertFalse(stickers.is_casual_reply(" ".join(["gist"] * 20)))
        # Heavy/sad messages are not casual.
        self.assertFalse(stickers.is_casual_reply(
            "I just lose my mama, I dey cry since morning"))
        self.assertFalse(stickers.is_casual_reply("I just lose my bet"))
        # Empty is not casual.
        self.assertFalse(stickers.is_casual_reply(""))
        self.assertFalse(stickers.is_casual_reply("   "))


if __name__ == "__main__":
    unittest.main()
