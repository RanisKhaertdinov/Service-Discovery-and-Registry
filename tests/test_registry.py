from __future__ import annotations

import asyncio
import unittest

from conftest import load_service_module


class RegistryStorageTestCase(unittest.TestCase):
    def test_registry_storage_round_robin_and_expiry(self):
        storage_module = load_service_module("service-registry", "app.storage")
        models_module = load_service_module("service-registry", "app.models")

        async def scenario():
            storage = storage_module.RegistryStorage()
            first = models_module.ServiceRegistration(
                service_name="notification-service",
                instance_id="notification-1",
                host="notification-service",
                port=8003,
                ttl_seconds=5,
            )
            second = models_module.ServiceRegistration(
                service_name="notification-service",
                instance_id="notification-2",
                host="notification-service",
                port=8004,
                ttl_seconds=5,
            )

            await storage.register_service(first)
            await storage.register_service(second)

            chosen_first = await storage.choose_instance("notification-service")
            chosen_second = await storage.choose_instance("notification-service")

            self.assertIsNotNone(chosen_first)
            self.assertIsNotNone(chosen_second)
            self.assertEqual(chosen_first.instance_id, "notification-1")
            self.assertEqual(chosen_second.instance_id, "notification-2")

            services = storage._services["notification-service"]
            services["notification-1"].last_heartbeat = storage._utc_now().replace(year=2020)
            services["notification-2"].last_heartbeat = storage._utc_now().replace(year=2020)

            removed = await storage.remove_expired_instances()

            self.assertEqual(len(removed), 2)
            self.assertEqual(await storage.get_service_instances("notification-service"), [])

        asyncio.run(scenario())
