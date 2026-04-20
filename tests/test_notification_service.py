from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from conftest import load_service_module


class NotificationServiceTestCase(unittest.TestCase):
    def test_notification_service_create_and_filter(self):
        main_module = load_service_module("notification-service", "app.main")

        with TestClient(main_module.app) as client:
            response = client.post(
                "/notifications",
                json={
                    "user_id": 7,
                    "channel": "email",
                    "recipient": "demo@example.com",
                    "subject": "Order created",
                    "message": "Your order was created.",
                    "metadata": {"order_id": "ord-1"},
                },
            )

            self.assertEqual(response.status_code, 201)
            notification = response.json()
            self.assertEqual(notification["recipient"], "demo@example.com")
            self.assertEqual(notification["status"], "sent")

            list_response = client.get("/notifications", params={"user_id": 7})

            self.assertEqual(list_response.status_code, 200)
            payload = list_response.json()
            self.assertEqual(len(payload["notifications"]), 1)
            self.assertEqual(
                payload["notifications"][0]["notification_id"],
                notification["notification_id"],
            )
