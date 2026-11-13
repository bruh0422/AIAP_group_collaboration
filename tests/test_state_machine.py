"""
Unit tests for StateMachine module.
"""

import unittest
from src.state_machine import StateMachine, StateMachineError


class TestStateMachine(unittest.TestCase):
    def setUp(self):
        self.sm = StateMachine(initial_state="draft")
        self.sm.add_transition("draft", "submit", "pending")
        self.sm.add_transition("pending", "approve", "approved")
        self.sm.add_transition("pending", "reject", "draft")

    def test_initial_state(self):
        self.assertEqual(self.sm.current_state, "draft")
        self.assertTrue(self.sm.can_trigger("submit"))
        self.assertFalse(self.sm.can_trigger("approve"))

    def test_valid_transitions(self):
        next_state = self.sm.trigger("submit")
        self.assertEqual(next_state, "pending")
        self.assertEqual(self.sm.current_state, "pending")

        next_state = self.sm.trigger("approve")
        self.assertEqual(next_state, "approved")
        self.assertEqual(self.sm.current_state, "approved")

    def test_invalid_transition_raises_error(self):
        with self.assertRaises(StateMachineError):
            self.sm.trigger("approve")

    def test_callbacks_executed(self):
        actions = []

        def on_submit(ctx):
            actions.append(ctx.get("user", "anon"))

        self.sm.add_transition("draft", "submit_with_user", "pending", callback=on_submit)
        self.sm.trigger("submit_with_user", context={"user": "alice"})
        self.assertEqual(actions, ["alice"])
        self.assertEqual(self.sm.last_context, {"user": "alice"})

    def test_trigger_with_none_context(self):
        self.sm.trigger("submit", context=None)
        self.assertEqual(self.sm.current_state, "pending")
        self.assertIsNone(self.sm.last_context)

    def test_reset(self):
        self.sm.trigger("submit")
        self.assertEqual(self.sm.current_state, "pending")
        self.sm.reset()
        self.assertEqual(self.sm.current_state, "draft")
        self.assertEqual(len(self.sm.history), 0)


if __name__ == "__main__":
    unittest.main()
