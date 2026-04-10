from __future__ import annotations

import asyncio
import os
from collections import defaultdict
from datetime import datetime, timezone

from .models import ServiceInstance, ServiceRegistration, SelectionStrategy


class RegistryStorage:
    def __init__(self) -> None:
        self._services: dict[str, dict[str, ServiceInstance]] = defaultdict(dict)
        self._rr_counters: dict[str, int] = defaultdict(int)
        self._lock = asyncio.Lock()
        self._eviction_ttl_multiplier = max(float(os.getenv("EVICTION_TTL_MULTIPLIER", "3")), 1.0)
        self._eviction_min_grace_seconds = max(float(os.getenv("EVICTION_MIN_GRACE_SECONDS", "15")), 0.0)

    @staticmethod
    def _utc_now() -> datetime:
        return datetime.now(timezone.utc)

    async def register_service(self, registration: ServiceRegistration) -> ServiceInstance:
        async with self._lock:
            existing = self._services[registration.service_name].get(registration.instance_id)
            registered_at = existing.registered_at if existing else self._utc_now()
            service = ServiceInstance(
                service_name=registration.service_name,
                instance_id=registration.instance_id,
                host=registration.host,
                port=registration.port,
                role=registration.role,
                metadata=registration.metadata,
                ttl_seconds=registration.ttl_seconds,
                registered_at=registered_at,
                last_heartbeat=self._utc_now(),
            )
            self._services[registration.service_name][registration.instance_id] = service
            return service.model_copy(deep=True)

    async def update_heartbeat(self, service_name: str, instance_id: str) -> ServiceInstance | None:
        async with self._lock:
            service = self._services.get(service_name, {}).get(instance_id)
            if service is None:
                return None

            service.last_heartbeat = self._utc_now()
            return service.model_copy(deep=True)

    async def get_service_instances(self, service_name: str, only_alive: bool = True) -> list[ServiceInstance]:
        async with self._lock:
            services = list(self._services.get(service_name, {}).values())
            if only_alive:
                services = [service for service in services if service.is_alive]
            return [service.model_copy(deep=True) for service in services]

    async def get_all_services(self, only_alive: bool = True) -> dict[str, list[ServiceInstance]]:
        async with self._lock:
            result: dict[str, list[ServiceInstance]] = {}
            for service_name, instances in self._services.items():
                copied = [instance.model_copy(deep=True) for instance in instances.values()]
                if only_alive:
                    copied = [instance for instance in copied if instance.is_alive]
                if copied:
                    result[service_name] = copied
            return result

    async def choose_instance(
        self,
        service_name: str,
        strategy: SelectionStrategy = "round_robin",
    ) -> ServiceInstance | None:
        async with self._lock:
            alive_instances = [
                instance for instance in self._services.get(service_name, {}).values() if instance.is_alive
            ]
            if not alive_instances:
                return None

            index = self._rr_counters[service_name] % len(alive_instances)
            self._rr_counters[service_name] += 1
            chosen = alive_instances[index]

            return chosen.model_copy(deep=True)

    async def remove_expired_instances(self) -> list[ServiceInstance]:
        async with self._lock:
            now = self._utc_now()
            removed: list[ServiceInstance] = []
            empty_services: list[str] = []

            for service_name, instances in self._services.items():
                expired_ids = []
                for instance_id, instance in instances.items():
                    age_seconds = (now - instance.last_heartbeat).total_seconds()
                    eviction_threshold = max(
                        instance.ttl_seconds * self._eviction_ttl_multiplier,
                        instance.ttl_seconds + self._eviction_min_grace_seconds,
                    )
                    if age_seconds > eviction_threshold:
                        expired_ids.append(instance_id)

                for instance_id in expired_ids:
                    removed.append(instances.pop(instance_id).model_copy(deep=True))

                if not instances:
                    empty_services.append(service_name)

            for service_name in empty_services:
                self._services.pop(service_name, None)
                self._rr_counters.pop(service_name, None)

            return removed
