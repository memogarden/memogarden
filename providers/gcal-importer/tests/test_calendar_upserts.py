"""Calendar-entity upserts (Calendar slice, 2026-12-04).

Each selected calendarList entry mirrors to a Core Calendar entity
BEFORE that calendar's events — the container/scoping surface for the
stream (ConversationLog chat-entity analogue), so even a first seed's
events inherit the calendar's decision at the runtime ladder. Zero scope
code in the provider (SG-7): the payload carries identity + display
context + etag; labels belong to the runtime ladder.
"""

from tests.conftest import FakeCalendarClient, make_event

from gcal_importer.provider import GoogleCalendarProvider


def _provider(tmp_state, calendars):
    p = GoogleCalendarProvider(
        config={"sync_state_path": tmp_state, "page_budget": 10, "batch_limit": 100},
        account={"subject": "me@gmail.com", "platform": "google",
                 "credential_ref": "google:me@gmail.com", "config": {}},
    )
    p._client = FakeCalendarClient(calendars=calendars)
    p._stored = {}
    p._etag_map = lambda: dict(p._stored)
    p._fixed_now = "2026-12-04T12:00:00+00:00"
    return p


class TestCalendarUpserts:
    def test_calendar_upsert_precedes_events(self, provider, tmp_state):
        provider._client.calendar_entries = [
            {"id": "cal-a@group.calendar.google.com", "summary": "Family",
             "accessRole": "owner", "timeZone": "Asia/Singapore",
             "description": "family stuff", "etag": "CE1"},
        ]
        provider._client.pages["cal-a@group.calendar.google.com"] = [
            {"items": [
                make_event("e1", {"dateTime": "2026-12-20T09:00:00Z"}, etag="E1"),
            ], "nextSyncToken": "T1"},
        ]
        yields = list(provider.sync())
        assert yields[0]["type"] == "Calendar"
        assert yields[1]["type"] == "Event"  # calendars precede their events

    def test_calendar_upsert_payload_shape(self, provider, tmp_state):
        entry = {
            "id": "cal-a@group.calendar.google.com",
            "summary": "Family",
            "accessRole": "owner",
            "timeZone": "Asia/Singapore",
            "description": "family stuff",
            "etag": "CE1",
        }
        provider._client.calendar_entries = [entry]
        yields = [y for y in list(provider.sync()) if y["type"] == "Calendar"]
        assert len(yields) == 1
        cal = yields[0]
        assert cal["op"] == "upsert_entity"
        assert cal["key"] == {
            "source": "google_calendar",
            "account": "me@gmail.com",
            "calendar_id": "cal-a@group.calendar.google.com",
        }
        assert cal["data"] == {
            "source": "google_calendar",
            "account": "me@gmail.com",
            "calendar_id": "cal-a@group.calendar.google.com",
            "title": "Family",
            "description": "family stuff",
            "timezone": "Asia/Singapore",
            "access_role": "owner",
            "etag": "CE1",
        }
        assert cal["metadata"] == {
            "provider": "gcal-importer",
            "stream": "calendar_entity",
        }
        assert "scopes" not in cal["data"]  # SG-7: zero scope code here

    def test_owner_default_selects_upserts(self, provider, tmp_state):
        """Default selection (accessRole == owner) mirrors only selected
        calendars — reader/subscribed calendars get no entity."""
        provider._client.calendar_entries = [
            {"id": "mine@gmail.com", "summary": "Personal",
             "accessRole": "owner", "etag": "C1"},
            {"id": "holidays@group.calendar.google.com",
             "summary": "Holidays in Singapore", "accessRole": "reader"},
        ]
        cals = [y for y in list(provider.sync()) if y["type"] == "Calendar"]
        assert [c["data"]["calendar_id"] for c in cals] == ["mine@gmail.com"]

    def test_allowlist_selects_upserts(self, tmp_state):
        p = GoogleCalendarProvider(
            config={"sync_state_path": tmp_state, "page_budget": 10,
                    "batch_limit": 100,
                    "calendar_ids": ["shared@group.calendar.google.com"]},
            account={"subject": "me@gmail.com", "platform": "google",
                     "credential_ref": "google:me@gmail.com", "config": {}},
        )
        p._client = FakeCalendarClient(calendars=[
            {"id": "mine@gmail.com", "summary": "Personal",
             "accessRole": "owner", "etag": "C1"},
            {"id": "shared@group.calendar.google.com", "summary": "Shared",
             "accessRole": "writer", "etag": "C2"},
        ])
        p._stored = {}
        p._etag_map = lambda: dict(p._stored)
        cals = [y for y in list(p.sync()) if y["type"] == "Calendar"]
        assert [c["data"]["calendar_id"] for c in cals] == [
            "shared@group.calendar.google.com"]

    def test_untagged_entry_omits_etag(self, provider, tmp_state):
        """etag is omitted when absent (provenance identity — keeping the
        stored value beats churning it, RFC-014 §3.2)."""
        provider._client.calendar_entries = [
            {"id": "mine@gmail.com", "summary": "Personal",
             "accessRole": "owner"},  # no etag
        ]
        cal = next(y for y in list(provider.sync()) if y["type"] == "Calendar")
        assert "etag" not in cal["data"]

    def test_missing_id_skipped(self, provider, tmp_state):
        provider._client.calendar_entries = [
            {"summary": "no id here", "accessRole": "owner"},
            {"id": "mine@gmail.com", "summary": "Personal",
             "accessRole": "owner"},
        ]
        cals = [y for y in list(provider.sync()) if y["type"] == "Calendar"]
        assert [c["data"]["calendar_id"] for c in cals] == ["mine@gmail.com"]
