"""``resolve_ts_label`` + ``preview_hash`` label-component pins
(memogarden#31 R1 — the bare-document drain-watermark blind spot).

The five DOM label forms canonicalize to ``YYYY-MM-DDTHH:MM``; a label
that merely drifts in FORM (relative → absolute across midnight) resolves
EQUAL — the original timestamp-exclusion rationale, preserved in
canonical form — while a genuinely new message always advances the label
and flips the watermark hash. Live note (2026-12-16 dumps): the content
text never yields a ts line, so R1 is inert live today — kept because the
canonicalization is correct and future-proof; the recency-rank watermark
(R4) carries the live signal.
"""

import datetime as dt

from whatsapp_importer.parse import resolve_ts_label
from whatsapp_importer.staging import preview_hash

# A fixed local "today" so every resolution is deterministic. D is the
# spec's form-drift example date: "Yesterday"@D ≡ "16/12/2026"@D+1.
D = dt.date(2026, 12, 17)  # a Thursday


def test_time_labels_resolve_to_today_at_24h_time():
    assert resolve_ts_label("12:31", today=D) == "2026-12-17T12:31"
    assert resolve_ts_label("9:05", today=D) == "2026-12-17T09:05"
    # 12h normalization: pm adds 12 unless the hour IS 12; 12 am → 00
    assert resolve_ts_label("1:31 pm", today=D) == "2026-12-17T13:31"
    assert resolve_ts_label("12:31 pm", today=D) == "2026-12-17T12:31"
    assert resolve_ts_label("12:31 am", today=D) == "2026-12-17T00:31"
    assert resolve_ts_label("11:02 PM", today=D) == "2026-12-17T23:02"


def test_today_yesterday_resolve_to_midnight():
    assert resolve_ts_label("Today", today=D) == "2026-12-17T00:00"
    assert resolve_ts_label("Yesterday", today=D) == "2026-12-16T00:00"


def test_weekday_resolves_strictly_before_today():
    # 2026-12-17 is a Thursday: Wednesday = yesterday; Thursday itself =
    # 7 days ago (strictly before — never the same day)
    assert resolve_ts_label("Wednesday", today=D) == "2026-12-16T00:00"
    assert resolve_ts_label("Thursday", today=D) == "2026-12-10T00:00"
    assert resolve_ts_label("Friday", today=D) == "2026-12-11T00:00"


def test_absolute_date_two_and_four_digit_year():
    assert resolve_ts_label("16/12/2026", today=D) == "2026-12-16T00:00"
    assert resolve_ts_label("16/12/26", today=D) == "2026-12-16T00:00"  # 2-digit → 2000+yy


def test_unparsable_labels_resolve_to_none():
    assert resolve_ts_label(None) is None
    assert resolve_ts_label("") is None
    assert resolve_ts_label("not a label") is None
    assert resolve_ts_label("32/13/2026", today=D) is None  # impossible date
    assert resolve_ts_label("13:31 pm", today=D) is None    # impossible wall time


def test_preview_hash_flips_on_preview_or_ts_change():
    assert preview_hash("alpha latest", "12:31") != \
        preview_hash("bravo latest", "12:31")  # preview-only flip
    # THE #31 FIX: a new latest message advances the row label even when a
    # bare-document tile keeps preview extraction byte-stable
    assert preview_hash("alpha latest", "12:31") != \
        preview_hash("alpha latest", "16:45")


def test_preview_hash_form_drift_is_stable():
    # relative/absolute forms of the SAME message resolve to the same
    # 00:00 instant across midnight → hash equal (the original
    # timestamp-exclusion rationale, preserved in canonical form)
    assert preview_hash("alpha latest", "Yesterday", today=D) == \
        preview_hash("alpha latest", "16/12/2026", today=D + dt.timedelta(days=1))
    assert preview_hash("alpha latest", "Today", today=D) == \
        preview_hash("alpha latest", "17/12/2026", today=D + dt.timedelta(days=3))
    assert preview_hash("alpha latest", "Thursday", today=D) == \
        preview_hash("alpha latest", "10/12/2026", today=D)


def test_preview_hash_time_to_relative_transition_differs():
    # documented cost: relative labels render no HH:MM — the resolution
    # drops it, so a time→relative form transition costs one harmless
    # re-drain (dedup absorbs), same class as edit/reaction flips
    assert preview_hash("alpha latest", "12:31", today=D) != \
        preview_hash("alpha latest", "Today", today=D)
    assert preview_hash("alpha latest", "12:31", today=D) != \
        preview_hash("alpha latest", "Yesterday", today=D + dt.timedelta(days=1))


def test_preview_hash_whitespace_and_unparsable_ts():
    assert preview_hash("hello  world", "12:31") == \
        preview_hash("hello\nworld", "12:31")  # normalization unchanged
    # unparsable/absent labels contribute the same empty ts component
    assert preview_hash("hello world") == preview_hash("hello world", None)
    assert preview_hash("hello world") == preview_hash("hello world", "garbage")
    assert preview_hash("", "12:31") == preview_hash(None, "12:31")
