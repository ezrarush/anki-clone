"""Spaced-repetition scheduling adapted from ScheduleFlashcardUseCase.kt."""

from copy import deepcopy
from datetime import datetime, time, timedelta, timezone
import random

NEW_CARDS_DISTRIBUTE = 0
NEW_CARDS_LAST = 1
NEW_CARDS_FIRST = 2
STARTING_FACTOR = 2500

NEW_STEPS_MINUTES = (1, 10)
NEW_GRADUATING_INTERVALS = (1, 4)
LAPSE_STEPS_MINUTES = (10,)
LAPSE_MIN_INTERVAL = 1
LAPSE_INTERVAL_MULTIPLIER = 0.0
REVIEW_HARD_FACTOR = 1.2
REVIEW_EASY_FACTOR = 1.3
MAX_INTERVAL_DAYS = 36500
COLLAPSE_TIME_SECONDS = 20 * 60
QUEUE_LIMIT = 50
REPORT_LIMIT = 1000


def _utc_datetime(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc)


def _day_cutoff(now):
    tomorrow = _utc_datetime(now).date() + timedelta(days=1)
    return int(datetime.combine(tomorrow, time.min, timezone.utc).timestamp())


def day_index(created_at, now):
    created_date = _utc_datetime(created_at).date()
    today = _utc_datetime(now).date()
    return (today - created_date).days


def new_card_schedule(now):
    return {
        "queue": 0,
        "type": 0,
        "due": now,
        "ivl": 0,
        "factor": STARTING_FACTOR,
        "left_count": 0,
        "reps": 0,
        "lapses": 0,
        "crt": now,
        "created_at": now,
    }


def _left_today(delays, steps_left, now, cutoff):
    available_steps = max(0, steps_left)
    trimmed_delays = delays[-available_steps:] if available_steps else []
    current_time = now
    completed_steps = 0
    for index, delay_minutes in enumerate(trimmed_delays):
        current_time += delay_minutes * 60
        if current_time > cutoff:
            break
        completed_steps = index
    return completed_steps + 1


def _starting_left(card, now):
    delays = LAPSE_STEPS_MINUTES if card["type"] in (2, 3) else NEW_STEPS_MINUTES
    step_count = len(delays)
    today_steps = _left_today(delays, step_count, now, _day_cutoff(now))
    return step_count + today_steps * 1000


def _delay_for_grade(delays, left):
    if not delays:
        return 0
    step = left % 1000
    index = len(delays) - step
    if 0 <= index < len(delays):
        return delays[index] * 60
    return delays[-1] * 60


def _delay_for_repeating_grade(delays, left):
    first = _delay_for_grade(delays, left)
    second = _delay_for_grade(delays, left - 1)
    return (first + max(first, second)) // 2


def _reschedule_learning(card, delays, now, delay=None):
    actual_delay = delay if delay is not None else _delay_for_grade(
        delays, card["left_count"]
    )
    due = now + actual_delay
    cutoff = _day_cutoff(now)
    if due < cutoff:
        max_extra = min(300, int(actual_delay * 0.25))
        if max_extra:
            due += random.randrange(max_extra)
        card["due"] = min(cutoff - 1, due)
        card["queue"] = 1
    else:
        ahead = ((due - cutoff) // 86400) + 1
        card["due"] = day_index(card["crt"], now) + ahead
        card["queue"] = 3


def _lapse_interval(card):
    return max(
        LAPSE_MIN_INTERVAL,
        int(card["ivl"] * LAPSE_INTERVAL_MULTIPLIER),
    )


def _graduate(card, now, early):
    if card["type"] in (2, 3):
        card["due"] = day_index(card["crt"], now) + card["ivl"]
    else:
        card["ivl"] = NEW_GRADUATING_INTERVALS[1 if early else 0]
        card["due"] = day_index(card["crt"], now) + card["ivl"]
        card["factor"] = STARTING_FACTOR
    card["type"] = 2
    card["queue"] = 2


def _move_to_first_step(card, delays, now):
    card["left_count"] = _starting_left(card, now)
    if card["type"] == 3:
        card["ivl"] = _lapse_interval(card)
    _reschedule_learning(card, delays, now)


def _answer_learning(card, ease, now):
    is_lapse = card["type"] in (2, 3)
    delays = LAPSE_STEPS_MINUTES if is_lapse else NEW_STEPS_MINUTES

    if ease == 4:
        _graduate(card, now, early=True)
    elif ease == 3:
        steps_left = (card["left_count"] % 1000) - 1
        if steps_left <= 0:
            _graduate(card, now, early=False)
        else:
            card["left_count"] = steps_left + _left_today(
                delays, steps_left, now, _day_cutoff(now)
            ) * 1000
            _reschedule_learning(card, delays, now)
    elif ease == 2:
        delay = _delay_for_repeating_grade(delays, card["left_count"])
        _reschedule_learning(card, delays, now, delay)
    else:
        _move_to_first_step(card, delays, now)


def _constrained_interval(interval, previous):
    scaled = int(interval)
    return min(MAX_INTERVAL_DAYS, max(scaled, previous + 1, 1))


def _next_review_interval(card, ease, now):
    late_by = max(0, day_index(card["crt"], now) - card["due"])
    interval = card["ivl"]
    hard_interval = _constrained_interval(
        interval * REVIEW_HARD_FACTOR, interval
    )
    if ease == 2:
        return hard_interval

    factor = card["factor"] / 1000.0
    good_interval = _constrained_interval(
        (interval + late_by / 2) * factor, hard_interval
    )
    if ease == 3:
        return good_interval
    return _constrained_interval(
        (interval + late_by) * factor * REVIEW_EASY_FACTOR,
        good_interval,
    )


def answer_card(schedule, ease, now=None):
    if ease not in (1, 2, 3, 4):
        raise ValueError("ease must be an integer from 1 to 4")
    now = int(datetime.now(timezone.utc).timestamp()) if now is None else int(now)
    card = deepcopy(schedule)
    card["reps"] += 1

    if card["queue"] == 0:
        card["queue"] = 1
        card["type"] = 1
        card["left_count"] = _starting_left(card, now)

    if card["queue"] in (1, 3):
        _answer_learning(card, ease, now)
    elif card["queue"] == 2:
        if ease == 1:
            card["lapses"] += 1
            card["factor"] = max(1300, card["factor"] - 200)
            card["type"] = 3
            card["ivl"] = _lapse_interval(card)
            _move_to_first_step(card, LAPSE_STEPS_MINUTES, now)
        else:
            card["ivl"] = _next_review_interval(card, ease, now)
            if ease == 2:
                card["factor"] = max(1300, card["factor"] - 150)
            elif ease == 4:
                card["factor"] = max(1300, card["factor"] + 150)
            card["due"] = day_index(card["crt"], now) + card["ivl"]
    else:
        raise ValueError("card has an invalid queue")
    return card


def select_next_card(cards, now, reps=0, new_spread=NEW_CARDS_DISTRIBUTE):
    current_learning = sorted(
        (card for card in cards if card["queue"] == 1 and card["due"] < now),
        key=lambda card: (card["created_at"], card["due"]),
    )
    if current_learning:
        return current_learning[min(REPORT_LIMIT, len(current_learning)) - 1]

    new_cards = sorted(
        (card for card in cards if card["queue"] == 0),
        key=lambda card: (card["due"], card["created_at"], card["front"]),
    )
    reviews = sorted(
        (
            card for card in cards
            if card["queue"] == 2 and card["due"] <= day_index(card["crt"], now)
        ),
        key=lambda card: (card["due"], card["front"]),
    )
    review_count = len(reviews)
    review_batch = reviews[:QUEUE_LIMIT]

    if new_cards and new_spread != NEW_CARDS_LAST:
        if new_spread == NEW_CARDS_FIRST:
            time_for_new = True
        else:
            modulus = (len(new_cards) + review_count) // len(new_cards)
            if review_count:
                modulus = max(2, modulus)
            time_for_new = modulus > 0 and reps % modulus == 0
        if time_for_new:
            return new_cards[min(QUEUE_LIMIT, len(new_cards)) - 1]

    if review_batch:
        todays_seed = _utc_datetime(now).date().toordinal()
        random.Random(todays_seed).shuffle(review_batch)
        return review_batch[0]

    daily_learning = [
        card for card in cards
        if card["queue"] == 3 and card["due"] <= day_index(card["crt"], now)
    ][:QUEUE_LIMIT]
    if daily_learning:
        todays_seed = _utc_datetime(now).date().toordinal()
        random.Random(todays_seed).shuffle(daily_learning)
        return daily_learning[0]

    if new_cards:
        return new_cards[min(QUEUE_LIMIT, len(new_cards)) - 1]

    learning_ahead = sorted(
        (
            card for card in cards
            if card["queue"] == 1 and card["due"] < now + COLLAPSE_TIME_SECONDS
        ),
        key=lambda card: (card["created_at"], card["due"]),
    )
    learning_ahead = learning_ahead[:REPORT_LIMIT]
    return learning_ahead[-1] if learning_ahead else None


def due_counts(cards, now):
    current_learning = sum(
        card["queue"] == 1 and card["due"] < now for card in cards
    )
    learning_ahead = sum(
        card["queue"] == 1
        and now <= card["due"] < now + COLLAPSE_TIME_SECONDS
        for card in cards
    )
    new_cards = sum(card["queue"] == 0 for card in cards)
    reviews = sum(
        card["queue"] == 2 and card["due"] <= day_index(card["crt"], now)
        for card in cards
    )
    daily_learning = sum(
        card["queue"] == 3 and card["due"] <= day_index(card["crt"], now)
        for card in cards
    )
    return {
        "new": new_cards,
        "learning": current_learning,
        "learning_ahead": learning_ahead,
        "review": reviews,
        "learning_day": daily_learning,
        "remaining": new_cards + current_learning + learning_ahead + reviews + daily_learning,
    }


def schedule_debug_info(card, now):
    queue_names = {
        0: "New",
        1: "Learning",
        2: "Review",
        3: "Learning (day)",
    }
    type_names = {
        0: "New",
        1: "Learning",
        2: "Review",
        3: "Relearning",
    }
    queue = card["queue"]
    if queue == 0:
        due = "Not scheduled (new)"
    elif queue == 1:
        seconds_until_due = card["due"] - now
        due = (
            "Due now"
            if seconds_until_due <= 0
            else f"In {max(1, (seconds_until_due + 59) // 60)} min"
        )
    else:
        days_until_due = card["due"] - day_index(card["crt"], now)
        due = "Due today" if days_until_due <= 0 else f"In {days_until_due} days"

    is_learning = queue in (1, 3)
    return {
        "queue": queue_names[queue],
        "card_type": type_names[card["type"]],
        "due": due,
        "interval_days": card["ivl"],
        "ease_factor": round(card["factor"] / 1000, 2),
        "learning_steps_remaining": card["left_count"] % 1000 if is_learning else None,
        "steps_scheduled_today": card["left_count"] // 1000 if is_learning else None,
        "repetitions": card["reps"],
        "lapses": card["lapses"],
        "created_at": _utc_datetime(card["crt"]).isoformat(),
    }
