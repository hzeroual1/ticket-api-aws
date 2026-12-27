from uuid import uuid4

import pytest
from botocore.exceptions import ClientError
from conftest import new_event
from ticket_api.errors import AlreadyCancelledError, SoldOutError
from ticket_api.models import BookingCreate, BookingStatus

from ticket_api_aws.repository import BusyError, DynamoRepository
from ticket_api_aws.service import DynamoTicketService

BUYER = BookingCreate(customer_email="a@example.com", quantity=2)


def interfere_once(repo, action):
    """Run `action` after the next operation has read its data, but before it commits."""
    commit = repo._commit

    def commit_after_action(unit):
        repo._commit = commit
        action()
        commit(unit)

    repo._commit = commit_after_action


def test_event_round_trip(service):
    event = service.create_event(new_event())
    assert service.get_event(event.id) == event


def test_missing_items_return_none(repo):
    assert repo.get_event(uuid4()) is None
    assert repo.get_booking(uuid4()) is None


def test_events_are_listed_soonest_first(service):
    late = service.create_event(new_event(days=60))
    soon = service.create_event(new_event(days=5))
    assert [e.id for e in service.list_events()] == [soon.id, late.id]


def test_list_follows_pagination(service, repo, table, monkeypatch):
    for days in (1, 2, 3):
        service.create_event(new_event(days=days))
    query = table.query
    monkeypatch.setattr(table, "query", lambda **kwargs: query(Limit=1, **kwargs))
    assert len(repo.list_events()) == 3


def test_book_and_cancel(service):
    event = service.create_event(new_event())
    booking = service.book(event.id, BUYER)
    assert service.get_booking(booking.id) == booking
    assert service.get_event(event.id).available == 8

    assert service.cancel(booking.id).status is BookingStatus.CANCELLED
    assert service.get_event(event.id).available == 10
    with pytest.raises(AlreadyCancelledError):
        service.cancel(booking.id)


def test_concurrent_booking_is_retried_on_fresh_data(service, repo, table):
    event = service.create_event(new_event(capacity=10))
    other = DynamoTicketService(DynamoRepository(table))  # a second Lambda instance
    interfere_once(repo, lambda: other.book(event.id, BUYER))

    service.book(event.id, BUYER)

    assert service.get_event(event.id).tickets_sold == 4


def test_concurrent_booking_cannot_oversell(service, repo, table):
    event = service.create_event(new_event(capacity=2))
    other = DynamoTicketService(DynamoRepository(table))
    interfere_once(repo, lambda: other.book(event.id, BUYER))

    with pytest.raises(SoldOutError):
        service.book(event.id, BUYER)

    assert service.get_event(event.id).tickets_sold == 2


def test_concurrent_cancel_releases_seats_only_once(service, repo, table):
    event = service.create_event(new_event())
    booking = service.book(event.id, BUYER)
    other = DynamoTicketService(DynamoRepository(table))
    interfere_once(repo, lambda: other.cancel(booking.id))

    with pytest.raises(AlreadyCancelledError):
        service.cancel(booking.id)

    assert service.get_event(event.id).tickets_sold == 0


def transaction_error(reason):
    return ClientError(
        {
            "Error": {"Code": "TransactionCanceledException", "Message": "cancelled"},
            "CancellationReasons": [{"Code": reason}],
        },
        "TransactWriteItems",
    )


@pytest.mark.parametrize(
    ("reason", "expected"),
    [("TransactionConflict", BusyError), ("ThrottlingError", ClientError)],
)
def test_failed_transaction(table, monkeypatch, reason, expected):
    repo = DynamoRepository(table, max_attempts=2)
    service = DynamoTicketService(repo)
    event = service.create_event(new_event())

    def fail(**kwargs):
        raise transaction_error(reason)

    monkeypatch.setattr(table.meta.client, "transact_write_items", fail)
    with pytest.raises(expected):
        service.book(event.id, BUYER)
    assert service.get_event(event.id).tickets_sold == 0
