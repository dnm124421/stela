"""Event-driven bus with debouncing, bounded queues, rule filtering, and correlation IDs."""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Any

from stela.contracts import Event

EventHandler = Callable[[Event], Any]


class EventBus:
    """Bounded, debounced in-process event bus before model escalation."""

    def __init__(self, max_queue: int = 256, default_debounce_s: float = 0.25) -> None:
        self._max_queue = max_queue
        self._default_debounce_s = default_debounce_s
        self._queue: deque[Event] = deque(maxlen=max_queue)
        self._history: deque[Event] = deque(maxlen=500)
        self._handlers: dict[str, list[EventHandler]] = {}
        self._last_seen: dict[str, float] = {}
        self._lock = threading.RLock()

    def subscribe(self, event_kind: str, handler: EventHandler) -> None:
        """Subscribe to a specific event_kind or '*' for all events."""
        with self._lock:
            self._handlers.setdefault(event_kind, []).append(handler)

    def publish(self, event: Event, debounce_s: float | None = None) -> tuple[bool, str]:
        """Publish an event if not suppressed by debouncing; returns (accepted, reason)."""
        window = self._default_debounce_s if debounce_s is None else debounce_s
        now = time.monotonic()
        with self._lock:
            if event.dedupe_key and window > 0:
                prev = self._last_seen.get(event.dedupe_key)
                if prev is not None and (now - prev) < window:
                    return False, "debounced"
                self._last_seen[event.dedupe_key] = now

            if len(self._queue) >= self._max_queue:
                return False, "queue_full"
            self._queue.append(event)
            self._history.append(event)
        return True, "queued"

    def dispatch_pending(self, max_items: int = 32) -> list[dict[str, Any]]:
        """Process up to max_items queued events synchronously through matched handlers."""
        results: list[dict[str, Any]] = []
        processed = 0
        while processed < max_items:
            with self._lock:
                if not self._queue:
                    break
                event = self._queue.popleft()
                handlers = list(self._handlers.get(event.kind, [])) + list(self._handlers.get("*", []))
            processed += 1

            handler_results: list[Any] = []
            errors: list[str] = []
            for fn in handlers:
                try:
                    handler_results.append(fn(event))
                except Exception as exc:
                    errors.append(f"{getattr(fn, '__name__', 'handler')}: {exc}")

            results.append(
                {
                    "event_id": event.event_id,
                    "correlation_id": event.correlation_id,
                    "kind": event.kind,
                    "handled": len(handlers),
                    "outputs": handler_results,
                    "errors": errors,
                }
            )
        return results

    def emit_and_dispatch(self, event: Event, debounce_s: float = 0.0) -> dict[str, Any]:
        accepted, reason = self.publish(event, debounce_s=debounce_s)
        if not accepted:
            return {"accepted": False, "reason": reason, "event_id": event.event_id}
        dispatched = self.dispatch_pending(max_items=8)
        return {"accepted": True, "dispatched": dispatched}

    def recent_events(self, limit: int = 50) -> list[Event]:
        with self._lock:
            return list(self._history)[-limit:]

    @property
    def pending_count(self) -> int:
        with self._lock:
            return len(self._queue)
