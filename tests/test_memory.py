#!/usr/bin/env python3
"""Offline tests for the Leon chat bot memory (memory.py).

Covers: save/load round-trip, returning-user detection by gap,
missing/corrupt file handling, topic rules, the memory line the
prompt gets, and that ask_ai carries the memory line to the model.

Run from the project root, no token or network needed:

    python -m unittest discover -s tests -v
"""

import asyncio
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import memory as user_memory  # noqa: E402
import rafael  # noqa: E402


def _store_in(tmpdir):
    return user_memory.MemoryStore(
        path=os.path.join(tmpdir, "memory.json"))


class TestMemoryStore(unittest.IsolatedAsyncioTestCase):
    async def test_save_load_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store_in(tmp)
            visit = await store.note_visit(
                111, "Sadiq", "Con buy my telegram premium", now=1000.0)
            self.assertEqual(visit["visits"], 1)
            self.assertFalse(visit["is_returning"])
            # A fresh store on the same file sees the same record.
            store2 = _store_in(tmp)
            visit2 = await store2.note_visit(111, "Sadiq", "Hi", now=1010.0)
            self.assertEqual(visit2["visits"], 1)
            self.assertFalse(visit2["is_returning"])
            self.assertIn("Con buy my telegram premium",
                          visit2["previous_topics"])

    async def test_returning_user_detection_by_gap(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store_in(tmp)
            first = await store.note_visit(222, "Ada", "Good morning all",
                                           now=1000.0)
            self.assertFalse(first["is_returning"])
            # 10 minutes later: same session, still visit 1.
            soon = await store.note_visit(222, "Ada", "How far?", now=1600.0)
            self.assertFalse(soon["is_returning"])
            self.assertEqual(soon["visits"], 1)
            # 2 hours after the last message: a new visit.
            back = await store.note_visit(222, "Ada", "Hi",
                                          now=1600.0 + 7200)
            self.assertTrue(back["is_returning"])
            self.assertEqual(back["visits"], 2)
            self.assertEqual(back["gap_seconds"], 7200)

    async def test_missing_file_starts_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store_in(tmp)  # file does not exist yet
            visit = await store.note_visit(333, "Tunde", "Yo", now=1000.0)
            self.assertEqual(visit["visits"], 1)
            self.assertTrue(os.path.exists(os.path.join(tmp, "memory.json")))

    async def test_corrupt_file_starts_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "memory.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write("{this is not json!!!")
            store = user_memory.MemoryStore(path=path)
            visit = await store.note_visit(444, "Sadiq", "Hello", now=1000.0)
            self.assertEqual(visit["visits"], 1)
            # Nothing from the corrupt file carried over.
            self.assertEqual(visit["previous_topics"], [])

    async def test_topics_capped_deduped_and_filtered(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store_in(tmp)
            await store.note_visit(555, "Sadiq", "I love anime", now=1000.0)
            # Same topic twice in a row is stored once.
            await store.note_visit(555, "Sadiq", "I love anime", now=1010.0)
            # A phone-number-looking message is never stored.
            visit = await store.note_visit(
                555, "Sadiq", "call me on 08031234567", now=1020.0)
            self.assertEqual(visit["topics"], ["I love anime"])
            # Topics cap at MAX_TOPICS, oldest drops off.
            for i, topic in enumerate(["one topic", "two topic",
                                       "three topic", "four topic",
                                       "five topic"]):
                await store.note_visit(555, "Sadiq", topic, now=2000.0 + i)
            visit = await store.note_visit(555, "Sadiq", "Hi", now=3000.0)
            self.assertEqual(len(visit["topics"]), user_memory.MAX_TOPICS)
            self.assertNotIn("I love anime", visit["topics"])
            self.assertIn("five topic", visit["topics"])


class TestMemoryLine(unittest.IsolatedAsyncioTestCase):
    async def test_new_user_gets_no_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store_in(tmp)
            visit = await store.note_visit(666, "Sadiq", "Hi", now=1000.0)
            self.assertEqual(store.memory_line(visit), "")

    async def test_returning_user_line_welcomes_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store_in(tmp)
            await store.note_visit(777, "Sadiq",
                                   "Con buy my telegram premium", now=1000.0)
            visit = await store.note_visit(777, "Sadiq", "Hi",
                                           now=1000.0 + 3 * 3600)
            line = store.memory_line(visit)
            self.assertIn("Sadiq", line)
            self.assertIn("visit 2", line)
            self.assertIn("3 hours ago", line)
            self.assertIn("Con buy my telegram premium", line)
            self.assertIn("welcome back", line.lower())

    async def test_same_session_line_is_short_reminder(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store_in(tmp)
            await store.note_visit(888, "Ada", "Good morning all", now=1000.0)
            visit = await store.note_visit(888, "Ada", "How far?",
                                           now=1300.0)
            line = store.memory_line(visit)
            self.assertIn("Ada", line)
            self.assertIn("visit 1", line)
            self.assertNotIn("welcome back", line.lower())

    def test_format_gap(self):
        self.assertEqual(user_memory.format_gap(30), "just now")
        self.assertEqual(user_memory.format_gap(60), "1 minute ago")
        self.assertEqual(user_memory.format_gap(5 * 60), "5 minutes ago")
        self.assertEqual(user_memory.format_gap(3600), "1 hour ago")
        self.assertEqual(user_memory.format_gap(3 * 3600), "3 hours ago")
        self.assertEqual(user_memory.format_gap(2 * 86400), "2 days ago")


class TestMemoryInAskAi(unittest.IsolatedAsyncioTestCase):
    async def test_memory_line_reaches_the_model(self):
        captured = {}

        class FakeResp:
            def raise_for_status(self):
                pass

            def json(self):
                return {"choices": [{"message": {"content": "Yo!"}}]}

        class FakeClient:
            async def post(self, url, headers=None, json=None, timeout=None):
                captured["json"] = json
                return FakeResp()

        line = ("You remember Sadiq: visit 5, last here 3 hours ago. "
                "Last time they talked about Telegram premium.")
        text = await rafael.ask_ai(
            FakeClient(),
            {"api_key": "x", "base_url": "https://example.test",
             "model": "test-model"},
            [], "Sadiq: Hi", memory_line=line)
        self.assertEqual(text, "Yo!")
        messages = captured["json"]["messages"]
        # Memory line goes in as a second system message.
        self.assertEqual(messages[0]["role"], "system")
        self.assertEqual(messages[1], {"role": "system", "content": line})
        self.assertEqual(messages[-1],
                         {"role": "user", "content": "Sadiq: Hi"})

    async def test_no_memory_line_means_one_system_message(self):
        captured = {}

        class FakeResp:
            def raise_for_status(self):
                pass

            def json(self):
                return {"choices": [{"message": {"content": "Yo!"}}]}

        class FakeClient:
            async def post(self, url, headers=None, json=None, timeout=None):
                captured["json"] = json
                return FakeResp()

        await rafael.ask_ai(
            FakeClient(),
            {"api_key": "x", "base_url": "https://example.test",
             "model": "test-model"},
            [], "Sadiq: Hi")
        systems = [m for m in captured["json"]["messages"]
                   if m["role"] == "system"]
        self.assertEqual(len(systems), 1)


if __name__ == "__main__":
    unittest.main()
