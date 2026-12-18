#!/usr/bin/env python3
"""Offline tests for the ONE brain (brain.py + Redis backends).

Covers: the Redis key names, create_client() returning None when
REDIS_URL is unset, and both stores (MemoryStore, StickerBank)
running on a fake in-memory async Redis — round-trips, visits,
topics, sticker dedup/cap, corrupt-value handling. No real Redis
server is needed: the fake is a tiny dict-backed stand-in with the
same async get/set interface (strings, like decode_responses=True).

Run from the project root, no token or network needed:

    python -m unittest discover -s tests -v
"""

import json
import os
import random
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import brain  # noqa: E402
import memory as user_memory  # noqa: E402
import stickers  # noqa: E402


class FakeRedis:
    """Dict-backed stand-in for redis.asyncio.Redis (get/set only)."""

    def __init__(self):
        self.data: dict[str, str] = {}

    async def get(self, key):
        return self.data.get(key)

    async def set(self, key, value):
        self.data[key] = value
        return True

    async def delete(self, key):
        self.data.pop(key, None)
        return 1


class TestBrainKeys(unittest.TestCase):
    def test_user_key(self):
        self.assertEqual(brain.user_key(7086579122),
                         "leon:user:7086579122")
        self.assertEqual(brain.user_key(111), "leon:user:111")

    def test_stickers_key(self):
        self.assertEqual(brain.STICKERS_KEY, "leon:stickers")

    def test_create_client_none_without_url(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("REDIS_URL", None)
            self.assertIsNone(brain.create_client())


class TestMemoryOnRedis(unittest.IsolatedAsyncioTestCase):
    async def test_round_trip_across_store_instances(self):
        fake = FakeRedis()
        store = user_memory.MemoryStore(redis_client=fake)
        self.assertEqual(store.backend, "redis")
        visit = await store.note_visit(
            111, "Sadiq", "Con buy my telegram premium", now=1000.0)
        self.assertEqual(visit["visits"], 1)
        self.assertFalse(visit["is_returning"])
        # The raw Redis value is the same JSON record shape as the file.
        raw = json.loads(fake.data["leon:user:111"])
        self.assertEqual(raw["first_name"], "Sadiq")
        self.assertEqual(raw["topics"], ["Con buy my telegram premium"])
        # A fresh store on the SAME Redis sees the same record.
        store2 = user_memory.MemoryStore(redis_client=fake)
        visit2 = await store2.note_visit(111, "Sadiq", "Hi", now=1010.0)
        self.assertEqual(visit2["visits"], 1)
        self.assertIn("Con buy my telegram premium",
                      visit2["previous_topics"])

    async def test_visits_increment_across_calls(self):
        fake = FakeRedis()
        store = user_memory.MemoryStore(redis_client=fake)
        await store.note_visit(222, "Ada", "Good morning all", now=1000.0)
        soon = await store.note_visit(222, "Ada", "How far?", now=1600.0)
        self.assertEqual(soon["visits"], 1)
        back = await store.note_visit(222, "Ada", "Hi",
                                      now=1600.0 + 7200)
        self.assertTrue(back["is_returning"])
        self.assertEqual(back["visits"], 2)

    async def test_topics_kept_and_capped(self):
        fake = FakeRedis()
        store = user_memory.MemoryStore(redis_client=fake)
        for i, topic in enumerate(["one topic", "two topic",
                                   "three topic", "four topic",
                                   "five topic"]):
            await store.note_visit(333, "Sadiq", topic, now=1000.0 + i)
        visit = await store.note_visit(333, "Sadiq", "Hi", now=2000.0)
        self.assertEqual(len(visit["topics"]), user_memory.MAX_TOPICS)
        self.assertIn("five topic", visit["topics"])
        self.assertNotIn("one topic", visit["topics"])

    async def test_corrupt_redis_value_starts_empty(self):
        fake = FakeRedis()
        fake.data["leon:user:444"] = "{this is not json!!!"
        store = user_memory.MemoryStore(redis_client=fake)
        visit = await store.note_visit(444, "Sadiq", "Hello", now=1000.0)
        self.assertEqual(visit["visits"], 1)
        self.assertEqual(visit["previous_topics"], [])
        # The corrupt value is overwritten with a good record.
        raw = json.loads(fake.data["leon:user:444"])
        self.assertEqual(raw["first_name"], "Sadiq")

    async def test_users_are_separate_keys(self):
        fake = FakeRedis()
        store = user_memory.MemoryStore(redis_client=fake)
        await store.note_visit(555, "Sadiq", "I love anime", now=1000.0)
        await store.note_visit(556, "Ada", "Good morning all", now=1000.0)
        self.assertIn("leon:user:555", fake.data)
        self.assertIn("leon:user:556", fake.data)
        visit = await store.note_visit(555, "Sadiq", "Hi", now=1010.0)
        self.assertIn("I love anime", visit["previous_topics"])
        self.assertNotIn("Good morning all", visit["previous_topics"])


class TestStickersOnRedis(unittest.IsolatedAsyncioTestCase):
    async def test_round_trip_across_bank_instances(self):
        fake = FakeRedis()
        bank = stickers.StickerBank(redis_client=fake)
        self.assertEqual(bank.backend, "redis")
        self.assertTrue(await bank.add("CAACabc123"))
        self.assertTrue(await bank.add("CAACdef456"))
        # The raw Redis value is the same JSON list shape as the file.
        self.assertEqual(json.loads(fake.data["leon:stickers"]),
                         ["CAACabc123", "CAACdef456"])
        # A fresh bank on the SAME Redis sees both stickers.
        bank2 = stickers.StickerBank(redis_client=fake)
        self.assertFalse(await bank2.is_empty())
        self.assertIsNotNone(await bank2.pick(random.Random(0)))

    async def test_dedup(self):
        fake = FakeRedis()
        bank = stickers.StickerBank(redis_client=fake)
        self.assertTrue(await bank.add("CAACabc123"))
        self.assertFalse(await bank.add("CAACabc123"))
        self.assertEqual(json.loads(fake.data["leon:stickers"]),
                         ["CAACabc123"])

    async def test_cap_50_drops_oldest(self):
        fake = FakeRedis()
        bank = stickers.StickerBank(redis_client=fake)
        for i in range(55):
            await bank.add(f"sticker-{i:02d}")
        ids = json.loads(fake.data["leon:stickers"])
        self.assertEqual(len(ids), 50)
        self.assertNotIn("sticker-00", ids)
        self.assertNotIn("sticker-04", ids)
        self.assertIn("sticker-05", ids)
        self.assertIn("sticker-54", ids)

    async def test_corrupt_redis_value_starts_empty(self):
        fake = FakeRedis()
        fake.data["leon:stickers"] = "{not json at all"
        bank = stickers.StickerBank(redis_client=fake)
        self.assertTrue(await bank.is_empty())
        self.assertIsNone(await bank.pick())
        self.assertTrue(await bank.add("CAACabc123"))
        self.assertEqual(json.loads(fake.data["leon:stickers"]),
                         ["CAACabc123"])

    async def test_is_empty(self):
        fake = FakeRedis()
        bank = stickers.StickerBank(redis_client=fake)
        self.assertTrue(await bank.is_empty())
        await bank.add("CAACabc123")
        self.assertFalse(await bank.is_empty())


class TestJsonFallback(unittest.TestCase):
    def test_no_client_means_json_file_backend(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = user_memory.MemoryStore(
                path=os.path.join(tmp, "memory.json"))
            bank = stickers.StickerBank(
                path=os.path.join(tmp, "stickers.json"))
            self.assertEqual(store.backend, "json file")
            self.assertEqual(bank.backend, "json file")


if __name__ == "__main__":
    unittest.main()
