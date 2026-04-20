from __future__ import annotations

import asyncio
import unittest

import httpx
from fastapi.testclient import TestClient

from conftest import load_service_module


class OrderServiceTestCase(unittest.TestCase):
    def test_create_order_sends_notification(self):
        main_module = load_service_module("order-service", "app.main")

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/register":
                return httpx.Response(201, json={"message": "ok", "service": {}})
            if request.url.path == "/heartbeat":
                return httpx.Response(200, json={"message": "ok", "service": {}})
            if request.url.path == f"/lookup/{main_module.USER_SERVICE_NAME}":
                return httpx.Response(
                    200,
                    json={
                        "strategy": "round_robin",
                        "service_name": main_module.USER_SERVICE_NAME,
                        "instance": {
                            "service_name": main_module.USER_SERVICE_NAME,
                            "instance_id": "user-instance-1",
                            "host": "user-service",
                            "port": 8001,
                        },
                    },
                )
            if request.url.path == f"/lookup/{main_module.NOTIFICATION_SERVICE_NAME}":
                return httpx.Response(
                    200,
                    json={
                        "strategy": "round_robin",
                        "service_name": main_module.NOTIFICATION_SERVICE_NAME,
                        "instance": {
                            "service_name": main_module.NOTIFICATION_SERVICE_NAME,
                            "instance_id": "notification-instance-1",
                            "host": "notification-service",
                            "port": 8003,
                        },
                    },
                )
            if request.url.path == "/users/1":
                return httpx.Response(
                    200,
                    json={
                        "id": 1,
                        "name": "Alice Inwonderland",
                        "email": "alice@example.com",
                        "role": "admin",
                    },
                )
            if request.url.path == "/notifications":
                return httpx.Response(
                    201,
                    json={
                        "notification_id": "notification-123",
                        "user_id": 1,
                        "channel": "email",
                        "recipient": "alice@example.com",
                        "subject": "Order created: Keyboard",
                        "message": "Order for 'Keyboard' was created successfully. Quantity: 2.",
                        "status": "sent",
                    },
                )
            raise AssertionError(f"Unexpected request: {request.method} {request.url}")

        mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))

        with TestClient(main_module.app) as client:
            original_client = client.app.state.http_client
            client.app.state.http_client = mock_client
            asyncio.run(original_client.aclose())
            try:
                response = client.post(
                    "/orders",
                    json={"user_id": 1, "item": "Keyboard", "quantity": 2},
                )
            finally:
                asyncio.run(mock_client.aclose())

            self.assertEqual(response.status_code, 201)
            payload = response.json()
            self.assertEqual(payload["user_service_instance_id"], "user-instance-1")
            self.assertEqual(payload["notification_service_instance_id"], "notification-instance-1")
            self.assertEqual(payload["notification_id"], "notification-123")
            self.assertEqual(payload["notification_status"], "sent")
