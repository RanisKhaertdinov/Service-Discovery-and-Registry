# Demo Scenario

## Goal

Show dynamic service registration, service discovery, order creation, and notification delivery in one flow.

## Steps

1. Start the stack:
   ```bash
   docker compose up --build
   ```
2. Verify registry state:
   ```bash
   curl http://localhost:18000/services
   ```
3. Create an order:
   ```bash
   curl -X POST http://localhost:18002/orders \
     -H "Content-Type: application/json" \
     -d "{\"user_id\": 1, \"item\": \"Keyboard\", \"quantity\": 2}"
   ```
4. Copy `notification_id` from the order response and inspect the notification:
   ```bash
   curl http://localhost:18003/notifications
   ```
5. Stop one service and show that the registry eventually removes its instance from `/services`.

## Expected result

- `service-registry` contains active instances for `user-service`, `order-service`, and `notification-service`.
- Order creation returns both `user_service_instance_id` and `notification_service_instance_id`.
- `notification-service` stores a sent notification for the target user.
