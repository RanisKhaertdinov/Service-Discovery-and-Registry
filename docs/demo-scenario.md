# Demo Scenario

## Goal

Show dynamic service registration, service discovery, order creation, and notification delivery in one flow.

## Steps

1. Start the system with `docker compose up --build`.
2. Open the Swagger UI for the available services.
3. Check the registry state using the `/services` endpoint.
4. Create an order through the `order-service` Swagger interface.
5. Verify through the `notification-service` Swagger interface that a notification was created.
6. Stop one service container.
7. Wait until heartbeats from the stopped service instance stop.
8. Use the Swagger endpoint `/lookup/{service_name}` to verify that the stopped instance is no longer returned after its TTL expires.
9. Wait for the cleanup task to remove the stale instance from the stored registry state.
10. Check the `/services` endpoint again through Swagger to confirm that the removed instance is no longer present.

## Expected result

- `service-registry` contains active instances for `user-service`, `order-service`, and `notification-service`.
- Order creation returns both `user_service_instance_id` and `notification_service_instance_id`.
- `notification-service` stores a sent notification for the target user.
