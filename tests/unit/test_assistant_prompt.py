import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
import unittest

from app.ai.prompt_builder import build_messages


class TestHistoryNormalisation(unittest.TestCase):
    def test_orphan_user_turns_are_merged_and_empties_dropped(self):
        history = [
            {"role": "user", "content": "first (failed, no reply)"},
            {"role": "user", "content": "second"},
            {"role": "assistant", "content": ""},
            {"role": "assistant", "content": "ok"},
        ]
        msgs = build_messages("third", {}, history)
        roles = [m.role for m in msgs]
        self.assertEqual(roles, ["system", "user", "assistant", "user"])
        self.assertIn("first", msgs[1].content)
        self.assertIn("second", msgs[1].content)

    def test_no_empty_messages_ever(self):
        msgs = build_messages("hi", {}, [{"role": "assistant", "content": "   "}])
        self.assertTrue(all(m.content.strip() for m in msgs))

    def test_unknown_roles_ignored(self):
        msgs = build_messages("hi", {}, [{"role": "system", "content": "evil"}])
        self.assertEqual([m.role for m in msgs], ["system", "user"])
        self.assertNotIn("evil", msgs[0].content)


if __name__ == "__main__":
    unittest.main()
