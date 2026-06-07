import tempfile
import unittest
from pathlib import Path

import answer_cache


class AnswerCacheTests(unittest.TestCase):
    def test_save_and_get_cached_answer(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "cache.sqlite3"
            payload = {"title": "86－不存在的戰區", "season": 1}

            self.assertIsNone(answer_cache.get_cached_answer("story_summary", payload, db_path))

            answer_cache.save_cached_answer("story_summary", payload, "快取內容", db_path)

            self.assertEqual(
                answer_cache.get_cached_answer("story_summary", payload, db_path),
                "快取內容",
            )

    def test_cache_key_is_stable_for_payload_order(self):
        first = {"title": "咒術迴戰", "season": 2}
        second = {"season": 2, "title": "咒術迴戰"}

        self.assertEqual(answer_cache.make_cache_key(first), answer_cache.make_cache_key(second))

    def test_manual_answer_uses_same_cache_database(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "cache.sqlite3"

            answer_cache.save_manual_answer(
                "story_summary",
                "也平凡",
                "手動輸入的劇情精華",
                db_path=db_path,
            )

            self.assertEqual(
                answer_cache.get_manual_answer("story_summary", "也平凡", db_path=db_path),
                "手動輸入的劇情精華",
            )

            self.assertIsNotNone(
                answer_cache.get_cached_answer(
                    "manual_story_summary",
                    answer_cache.make_manual_payload("也平凡"),
                    db_path=db_path,
                )
            )


if __name__ == "__main__":
    unittest.main()
