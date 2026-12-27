"""DynamoDB implementation of the ticket_api Repository protocol.

Lambda runs many copies of the API at once, so the in-process lock in TicketService cannot
prevent overbooking. Instead every item carries a version number. Inside `transaction()` the
repository remembers the versions it read, holds back all writes and commits them in one
TransactWriteItems call that succeeds only if nothing changed in between. If something did,
the whole operation runs again on fresh data.
"""

import random
import threading
import time
from collections.abc import Callable
from typing import Any, TypeVar
from uuid import UUID

from botocore.exceptions import ClientError
from ticket_api.errors import ConflictError
from ticket_api.models import Booking, Event

T = TypeVar("T")
Key = tuple[str, str]

EVENTS_PARTITION = "EVENT"
RETRYABLE_REASONS = {"ConditionalCheckFailed", "TransactionConflict"}


class BusyError(ConflictError):
    """Too many writers on the same item; the client may retry."""


class _WriteConflict(Exception):
    pass


def _event_key(event_id: UUID) -> Key:
    return EVENTS_PARTITION, str(event_id)


def _booking_key(booking_id: UUID) -> Key:
    return f"BOOKING#{booking_id}", "BOOKING"


class _UnitOfWork:
    def __init__(self) -> None:
        self.versions: dict[Key, int] = {}
        self.writes: dict[Key, str] = {}


class DynamoRepository:
    def __init__(self, table: Any, max_attempts: int = 20) -> None:
        self._table = table
        self._max_attempts = max_attempts
        self._local = threading.local()

    # Repository protocol

    def save_event(self, event: Event) -> None:
        self._save(_event_key(event.id), event.model_dump_json(exclude={"available"}))

    def get_event(self, event_id: UUID) -> Event | None:
        data = self._load(_event_key(event_id))
        return Event.model_validate_json(data) if data else None

    def list_events(self) -> list[Event]:
        query: dict[str, Any] = {
            "KeyConditionExpression": "pk = :pk",
            "ExpressionAttributeValues": {":pk": EVENTS_PARTITION},
            "ConsistentRead": True,
        }
        events: list[Event] = []
        while True:
            page = self._table.query(**query)
            events += [Event.model_validate_json(item["data"]) for item in page["Items"]]
            if "LastEvaluatedKey" not in page:
                return sorted(events, key=lambda e: e.starts_at)
            query["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def save_booking(self, booking: Booking) -> None:
        self._save(_booking_key(booking.id), booking.model_dump_json())

    def get_booking(self, booking_id: UUID) -> Booking | None:
        data = self._load(_booking_key(booking_id))
        return Booking.model_validate_json(data) if data else None

    # Transactions

    def transaction(self, operation: Callable[[], T]) -> T:
        """Run a read-modify-write operation atomically. It may be called more than once.

        Exceptions from the operation propagate and nothing is written.
        """
        for attempt in range(self._max_attempts):
            unit = self._local.unit = _UnitOfWork()
            try:
                result = operation()
                self._commit(unit)
                return result
            except _WriteConflict:
                time.sleep(random.uniform(0, min(0.2, 0.005 * 2**attempt)))
            finally:
                self._local.unit = None
        raise BusyError("The item is being changed by many requests, please retry")

    def _load(self, key: Key) -> str | None:
        response = self._table.get_item(Key={"pk": key[0], "sk": key[1]}, ConsistentRead=True)
        item = response.get("Item")
        if item is None:
            return None
        unit: _UnitOfWork | None = getattr(self._local, "unit", None)
        if unit is not None:
            unit.versions[key] = int(item["version"])
        return item["data"]

    def _save(self, key: Key, data: str) -> None:
        unit: _UnitOfWork | None = getattr(self._local, "unit", None)
        if unit is not None:
            unit.writes[key] = data
            return
        # Outside a transaction only brand-new items are written (create_event).
        self._table.put_item(**self._put(key, data, read_version=None))

    def _put(self, key: Key, data: str, read_version: int | None) -> dict[str, Any]:
        item = {"pk": key[0], "sk": key[1], "data": data, "version": (read_version or 0) + 1}
        if read_version is None:
            return {"Item": item, "ConditionExpression": "attribute_not_exists(pk)"}
        return {
            "Item": item,
            "ConditionExpression": "#v = :v",
            "ExpressionAttributeNames": {"#v": "version"},
            "ExpressionAttributeValues": {":v": read_version},
        }

    def _commit(self, unit: _UnitOfWork) -> None:
        if not unit.writes:
            return
        puts = [
            {"Put": {"TableName": self._table.name, **self._put(k, data, unit.versions.get(k))}}
            for k, data in unit.writes.items()
        ]
        try:
            self._table.meta.client.transact_write_items(TransactItems=puts)
        except ClientError as error:
            if error.response["Error"]["Code"] != "TransactionCanceledException":
                raise
            reasons = {r.get("Code") for r in error.response.get("CancellationReasons", [])}
            if not reasons & RETRYABLE_REASONS:
                raise
            raise _WriteConflict from error
