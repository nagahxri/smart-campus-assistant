"""Wakes up long-poll requests (GET /rooms/{id}/board?wait=...) when data changes.

Anything that can change a room's status (bookings, check-in, ghost release,
presence readings) calls `notify()`. Waiting requests then re-check their room
straight away instead of on their next poll, so the room board updates live.
"""

import threading


class ChangeNotifier:
    def __init__(self) -> None:
        self._condition = threading.Condition()
        self._sequence = 0

    @property
    def sequence(self) -> int:
        """Increases on every change. Read it BEFORE checking data, then wait on it."""
        with self._condition:
            return self._sequence

    def notify(self) -> None:
        with self._condition:
            self._sequence += 1
            self._condition.notify_all()

    def wait(self, seen_sequence: int, timeout: float) -> bool:
        """Block until something changed after `seen_sequence` or `timeout` seconds
        passed. True if something changed."""
        with self._condition:
            return self._condition.wait_for(lambda: self._sequence != seen_sequence, timeout)
