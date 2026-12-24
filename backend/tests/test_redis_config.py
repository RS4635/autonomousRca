"""Redis configuration checks that do not require a running Redis server."""

import unittest

from app.core.redis_client import create_redis_client


class RedisConfigTests(unittest.TestCase):
    def test_client_uses_configured_redis_url(self) -> None:
        client = create_redis_client("redis://cache.internal:6380/3")
        connection = client.connection_pool.connection_kwargs
        self.assertEqual(connection["host"], "cache.internal")
        self.assertEqual(connection["port"], 6380)
        self.assertEqual(connection["db"], 3)
        self.assertTrue(client.connection_pool.connection_kwargs["decode_responses"])


if __name__ == "__main__":
    unittest.main()
