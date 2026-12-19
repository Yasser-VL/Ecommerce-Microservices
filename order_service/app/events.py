"""Redis pub/sub helpers: publish an event, or consume channels in a background thread that survives Redis restarts."""

import json
import logging
import os
import threading
import time
from collections.abc import Callable

import redis

log = logging.getLogger("uvicorn.error")


def _client() -> redis.Redis:
    return redis.Redis(
        host=os.getenv("REDIS_HOST", "redis"),
        port=int(os.getenv("REDIS_PORT", "6379")),
        decode_responses=True,
    )


def publish(channel: str, payload: dict) -> None:
    _client().publish(channel, json.dumps(payload))


def start_consumer(handlers: dict[str, Callable[[dict], None]]) -> threading.Thread:
    """Call handlers[channel](event) for every message. Reconnects with backoff if Redis goes away."""

    def run() -> None:
        delay = 1
        while True:
            try:
                pubsub = _client().pubsub(ignore_subscribe_messages=True)
                pubsub.subscribe(*handlers)
                log.info("Subscribed to %s", ", ".join(handlers))
                delay = 1
                for message in pubsub.listen():
                    try:
                        handlers[message["channel"]](json.loads(message["data"]))
                    except Exception:
                        log.exception("Failed to handle event on %s", message["channel"])
            except redis.RedisError as exc:
                log.warning("Redis unavailable (%s); retrying in %ss", exc, delay)
                time.sleep(delay)
                delay = min(delay * 2, 30)

    thread = threading.Thread(target=run, daemon=True, name="event-consumer")
    thread.start()
    return thread
