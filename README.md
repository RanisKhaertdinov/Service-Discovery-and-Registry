# Service Discovery and Registry Demo

This repository contains a small `FastAPI`-based microservice system that demonstrates:

- dynamic service registration in `service-registry`;
- service discovery through registry lookup;
- order creation in `order-service`;
- notification delivery through `notification-service`;
- full local startup with `docker compose`.

## Services

- `service-registry` stores registered instances, accepts heartbeats, and resolves lookups.
- `user-service` returns mock user data.
- `order-service` creates orders and discovers `user-service` and `notification-service` through the registry.
- `notification-service` accepts and stores notifications.

## Endpoints

### `service-registry`

- `POST /register`
- `POST /heartbeat`
- `GET /services`
- `GET /services/{service_name}`
- `GET /lookup/{service_name}`

### `user-service`

- `GET /health`
- `GET /users/{user_id}`

### `order-service`

- `GET /health`
- `POST /orders`
- `GET /orders/{order_id}`

### `notification-service`

- `GET /health`
- `POST /notifications`
- `GET /notifications`
- `GET /notifications/{notification_id}`

## Quick Start

```bash
docker compose up --build
```

After startup:

- registry: [http://localhost:18000/docs](http://localhost:18000/docs)
- user-service: [http://localhost:18001/docs](http://localhost:18001/docs)
- order-service: [http://localhost:18002/docs](http://localhost:18002/docs)
- notification-service: [http://localhost:18003/docs](http://localhost:18003/docs)

## Example Flow

1. Check registered services:
   ```bash
   curl http://localhost:18000/services
   ```
2. Create an order:
   ```bash
   curl -X POST http://localhost:18002/orders \
     -H "Content-Type: application/json" \
     -d "{\"user_id\": 1, \"item\": \"Keyboard\", \"quantity\": 2}"
   ```
3. Inspect stored notifications:
   ```bash
   curl http://localhost:18003/notifications
   ```

## Tests

```bash
python -m unittest discover -s tests -v
```

## Documentation

- Demo scenario: [docs/demo-scenario.md](/C:/Users/mao72/PycharmProjects/Service-Discovery-and-Registry/docs/demo-scenario.md)
