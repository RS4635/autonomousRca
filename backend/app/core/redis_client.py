"""Redis connection factory, loaded only when the application starts."""

from typing import Any


def create_redis_client(redis_url: str) -> Any:
    from redis.asyncio import Redis

    return Redis.from_url(redis_url, decode_responses=True, health_check_interval=30)
