"""TicketService with seat changes wrapped in DynamoDB transactions.

The business rules stay in ticket_api. This class only decides what has to be atomic.
"""

from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from ticket_api.models import Booking, BookingCreate, utcnow
from ticket_api.service import TicketService

from ticket_api_aws.repository import DynamoRepository


class DynamoTicketService(TicketService):
    def __init__(self, repo: DynamoRepository, clock: Callable[[], datetime] = utcnow) -> None:
        super().__init__(repo, clock)
        self._dynamo = repo

    def book(self, event_id: UUID, data: BookingCreate) -> Booking:
        operation = super().book
        return self._dynamo.transaction(lambda: operation(event_id, data))

    def cancel(self, booking_id: UUID) -> Booking:
        operation = super().cancel
        return self._dynamo.transaction(lambda: operation(booking_id))
