import unittest
from datetime import datetime, timezone

from anki_clone.scheduler import (
    answer_card,
    day_index,
    due_counts,
    new_card_schedule,
    schedule_debug_info,
    select_next_card,
)


NOW = int(datetime(2025, 1, 21, 12, tzinfo=timezone.utc).timestamp())


def scheduled_card(front, queue, due, created_at=NOW, **overrides):
    card = new_card_schedule(created_at)
    card.update({
        "front": front,
        "queue": queue,
        "due": due,
        **overrides,
    })
    return card


class SchedulerTests(unittest.TestCase):
    def test_new_card_good_uses_learning_steps_then_graduates(self):
        card = new_card_schedule(NOW)

        first_answer = answer_card(card, 3, NOW)
        self.assertEqual(first_answer["queue"], 1)
        self.assertEqual(first_answer["type"], 1)
        self.assertEqual(first_answer["left_count"] % 1000, 1)
        self.assertGreaterEqual(first_answer["due"], NOW + 600)

        graduated = answer_card(first_answer, 3, first_answer["due"] + 1)
        self.assertEqual(graduated["queue"], 2)
        self.assertEqual(graduated["type"], 2)
        self.assertEqual(graduated["ivl"], 1)
        self.assertEqual(graduated["due"], 1)

    def test_new_card_easy_graduates_with_easy_interval(self):
        graduated = answer_card(new_card_schedule(NOW), 4, NOW)

        self.assertEqual(graduated["queue"], 2)
        self.assertEqual(graduated["ivl"], 4)
        self.assertEqual(graduated["due"], 4)

    def test_review_again_reduces_factor_and_enters_relearning(self):
        card = scheduled_card(
            "term", 2, 15, ivl=10, factor=2500, type=2, lapses=0
        )

        relearning = answer_card(card, 1, NOW)

        self.assertEqual(relearning["queue"], 1)
        self.assertEqual(relearning["type"], 3)
        self.assertEqual(relearning["lapses"], 1)
        self.assertEqual(relearning["factor"], 2300)
        self.assertGreaterEqual(relearning["due"], NOW + 600)

    def test_review_hard_applies_hard_factor_and_updates_ease_factor(self):
        created_at = NOW - 20 * 86400
        card = scheduled_card(
            "term", 2, 15, created_at=created_at, ivl=10, factor=2500, type=2
        )

        rescheduled = answer_card(card, 2, NOW)

        self.assertEqual(rescheduled["ivl"], 12)
        self.assertEqual(rescheduled["factor"], 2350)
        self.assertEqual(rescheduled["due"], 32)

    def test_learning_is_prioritized_and_new_cards_are_distributed(self):
        learning = scheduled_card("learning", 1, NOW - 1)
        new = scheduled_card("new", 0, NOW)
        review = scheduled_card(
            "review", 2, day_index(NOW - 20 * 86400, NOW),
            created_at=NOW - 20 * 86400, ivl=10, type=2,
        )

        self.assertEqual(select_next_card([new, review, learning], NOW)["front"], "learning")
        self.assertEqual(select_next_card([new, review], NOW, reps=0)["front"], "new")
        self.assertEqual(select_next_card([new, review], NOW, reps=1)["front"], "review")

    def test_due_counts_include_learning_ahead_without_double_counting(self):
        cards = [
            scheduled_card("learning", 1, NOW - 10),
            scheduled_card("soon", 1, NOW + 60),
            scheduled_card("new", 0, NOW),
        ]

        counts = due_counts(cards, NOW)

        self.assertEqual(counts["learning"], 1)
        self.assertEqual(counts["learning_ahead"], 1)
        self.assertEqual(counts["remaining"], 3)

    def test_invalid_ease_is_rejected(self):
        with self.assertRaises(ValueError):
            answer_card(new_card_schedule(NOW), 5, NOW)

    def test_schedule_debug_reports_current_learning_state(self):
        learning = answer_card(new_card_schedule(NOW), 3, NOW)

        debug = schedule_debug_info(learning, NOW)

        self.assertEqual(debug["queue"], "Learning")
        self.assertEqual(debug["card_type"], "Learning")
        self.assertEqual(debug["learning_steps_remaining"], 1)
        self.assertEqual(debug["repetitions"], 1)
        self.assertTrue(debug["due"].startswith("In "))


if __name__ == "__main__":
    unittest.main()
