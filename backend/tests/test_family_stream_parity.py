"""A home-mode caregiver's own phone always ends up paired as a `family`
device (see frontend Setup.tsx's login() flow: it claims a family device for
itself right after logging in), so docs/MOBILE_CONTRACT.md promises `family`
behaves like `caregiver` for stream purposes. Found via a live walkthrough
(register -> setup -> pair -> elder confirms a real reminder -> dashboard)
that every bus.publish(["caregiver"], ...) call site omitted "family" --
dose_update/checkin_update/alert/alert_update/insights_update never reached
a family-role SSE connection, only the periodic clock heartbeat did."""
import asyncio

import pytest

from app.events import EventBus


@pytest.mark.parametrize("event,target_roles", [
    ("dose_update", ["caregiver", "family"]),
    ("checkin_update", ["caregiver", "family"]),
    ("alert", ["caregiver", "family"]),
    ("alert_update", ["caregiver", "family"]),
    ("insights_update", ["caregiver", "family"]),
])
def test_bus_publish_reaches_both_caregiver_and_family(event, target_roles):
    bus = EventBus()
    caregiver_q = bus.subscribe("caregiver")
    family_q = bus.subscribe("family")
    elder_q = bus.subscribe("elder")

    bus.publish(target_roles, event, {"x": 1})

    assert caregiver_q.get_nowait() == {"event": event, "data": {"x": 1}}
    assert family_q.get_nowait() == {"event": event, "data": {"x": 1}}
    assert elder_q.empty()


def test_engine_alert_and_ladder_publishes_include_family():
    # Guard against regressing back to ["caregiver"]-only: import the real
    # modules' source and check the literal publish() call targets, since a
    # unit test with a live engine tick would need a lot of fixture setup
    # just to exercise every branch.
    import inspect

    from app.engine import alerts as alerts_mod, ladder as ladder_mod, tick as tick_mod
    from app.routes import alerts as alerts_route, answers as answers_route

    for mod in (alerts_mod, ladder_mod, tick_mod, alerts_route, answers_route):
        source = inspect.getsource(mod)
        assert 'bus.publish(["caregiver"]' not in source, (
            f'{mod.__name__} publishes to ["caregiver"] without "family" -- '
            "a family-paired caregiver phone (the normal home-mode case) "
            "would miss this update"
        )


def test_publish_both_reaches_family_too():
    bus = EventBus()
    family_q = bus.subscribe("family")
    elder_q = bus.subscribe("elder")
    caregiver_q = bus.subscribe("caregiver")

    bus.publish_both("elder_state", {"paused": False})

    assert family_q.get_nowait()["event"] == "elder_state"
    assert elder_q.get_nowait()["event"] == "elder_state"
    assert caregiver_q.get_nowait()["event"] == "elder_state"
