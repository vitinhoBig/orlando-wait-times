"""Ride requirements: what a catalogue file must contain and what may be shown from it."""
from datetime import date
from pathlib import Path

import pytest
import yaml

from src.requirements import (
    CONFLICT_NOTICE,
    CatalogueError,
    effective,
    find_problems,
    load_catalogue,
)

ROOT = Path(__file__).resolve().parent.parent
CATALOGUE = ROOT / "data_curated" / "requirements" / "seaworld_orlando.yaml"
PARK_ID = "27d64dee-d85e-48dc-ad6d-8077445cd946"
TODAY = date(2027, 1, 10)
RIDE_ID = "11111111-1111-1111-1111-111111111111"

SEAWORLD_RIDE_IDS = {
    "edf2f6f8-2929-46a0-8cbe-008e2068e604",  # Abby's Flower Tower
    "2d362520-d4e5-4c7c-9aa0-757bacc2a780",  # Cookie Drop
    "82608ab8-4d17-42d7-85b9-509d79f48da2",  # Elmo's Choo Choo Train
    "e3b5dbf4-9424-4831-bb56-d46db73c55b3",  # Expedition Odyssey Fire & Ice
    "0f9aa0e7-5149-45a1-8b3f-f697c1e7ec56",  # Flamingo Paddle Boats
    "aeebb24f-5032-4695-a821-6d62ed18fcb8",  # Ice Breaker
    "ee569e12-ecc2-4186-b0dd-460070c9e40c",  # Infinity Falls
    "0c03077c-fba3-4718-a8a3-ba23dc21e984",  # Journey to Atlantis
    "471452db-4120-45a0-97dc-17b6fab23009",  # Kraken
    "ac87a612-ca6b-4478-84e3-c3ac12bf34ca",  # Mako
    "2590c5e5-0b2a-491b-9cec-ab4586f270c2",  # Manta
    "95cbadb6-3bdc-4e08-abce-dba9856676dc",  # Penguin Trek
    "b22de3c6-6c1c-467f-8ae7-b4f1ae3dcd5f",  # Pipeline
    "90dafba8-171d-40eb-a1c6-9ad3db46a08b",  # Sky Tower
    "d68f5257-e0fc-4dad-860d-bea80d2c595f",  # Slimey's Slider
    "b305abf2-ff2a-4f43-9f8f-a6640c35a999",  # Sunny Day Carousel
    "5937e6c0-3018-4341-8af4-9bf71129c362",  # Super Grover's Box Car Derby
}


def ride(**changes):
    record = {
        "entity_id": RIDE_ID,
        "name": "Test Coaster",
        "min_height_in": 42,
        "companion_below_in": 51,
        "max_height_in": None,
        "pregnancy": "not_allowed",
        "high_blood_pressure": "not_allowed",
        "heart_condition": "not_allowed",
        "back_neck_condition": "not_allowed",
        "motion_sickness": "no_restriction_stated",
        "other_listed": {"strobe_effects": "not_allowed"},
        "handheld_infants": "no_restriction_stated",
        "loose_items": "unknown",
        "hats": "unknown",
        "glasses": "unknown",
        "backpacks": "unknown",
        "footwear": "unknown",
        "may_get_wet": "unknown",
        "sources": [
            {
                "type": "guide",
                "page": "24",
                "states": {"min_height_in": 42, "companion_below_in": 51},
            },
            {
                "type": "ride_page",
                "url": "https://example.test/ride",
                "states": {"companion_below_in": 48},
            },
        ],
        "conflicts": [
            {
                "field": "companion_below_in",
                "values": [
                    {"source": "guide", "value": 51},
                    {"source": "ride_page", "value": 48},
                ],
            }
        ],
        "verified_on": date(2027, 1, 5),
    }
    record.update(changes)
    return record


def catalogue(*rides, **changes):
    data = {
        "park_id": PARK_ID,
        "documents": {
            "guide": {"url": "https://example.test/guide.pdf", "version": "July 2026"},
            "park_policies": {"url": "https://example.test/policies"},
        },
        "web_read_on": date(2026, 12, 30),
        "park_rules": {
            "loose_items": {
                "value": "must_be_secured",
                "source": "park_policies",
                "where": "Guest Behavior",
                "verified_on": date(2027, 1, 5),
            },
            "motion_sickness": {
                "value": "not_allowed",
                "source": "guide",
                "where": "p. 11",
                "verified_on": date(2027, 1, 5),
            },
            "other_listed": {
                "value": {"recent_surgery": "not_allowed"},
                "source": "guide",
                "where": "p. 11",
                "verified_on": date(2027, 1, 5),
            },
        },
        "park_notes": [],
        "rides": list(rides) or [ride()],
    }
    data.update(changes)
    return data


def problems(data):
    return " | ".join(find_problems(data, TODAY))


def test_a_good_catalogue_has_no_problems():
    assert find_problems(catalogue(), TODAY) == []


# An unverified record never shows a value.


def test_an_unverified_ride_shows_nothing_of_its_own():
    park_rules = catalogue()["park_rules"]
    for rule in park_rules.values():
        rule["verified_on"] = None
    data = catalogue(ride(verified_on=None), park_rules=park_rules)

    shown = effective(data, RIDE_ID)

    other = shown.pop("other_listed")
    assert other == {}
    assert {entry["value"] for entry in shown.values()} == {"unknown"}
    assert {entry["notice"] for entry in shown.values()} == {None}


def test_a_verified_park_rule_still_shows_for_an_unverified_ride():
    shown = effective(catalogue(ride(verified_on=None)), RIDE_ID)

    assert shown["loose_items"] == {"value": "must_be_secured", "scope": "park", "notice": None}
    assert shown["min_height_in"]["value"] == "unknown"


def test_a_ride_without_a_record_reads_as_unknown():
    shown = effective(catalogue(), "99999999-9999-9999-9999-999999999999")

    assert shown["min_height_in"] == {"value": "unknown", "scope": None, "notice": None}
    assert shown["loose_items"]["scope"] == "park"


# Combining ride values with park rules.


def test_a_park_rule_fills_in_where_the_ride_states_nothing():
    shown = effective(catalogue(), RIDE_ID)

    assert shown["motion_sickness"] == {"value": "not_allowed", "scope": "park", "notice": None}
    assert shown["loose_items"] == {"value": "must_be_secured", "scope": "park", "notice": None}
    assert shown["hats"] == {"value": "unknown", "scope": None, "notice": None}


def test_a_ride_value_beats_a_park_rule():
    shown = effective(catalogue(ride(loose_items="not_allowed")), RIDE_ID)

    assert shown["loose_items"] == {"value": "not_allowed", "scope": "ride", "notice": None}


def test_other_conditions_from_the_ride_and_the_park_are_both_listed():
    shown = effective(catalogue(), RIDE_ID)

    assert shown["other_listed"] == {
        "strobe_effects": {"value": "not_allowed", "scope": "ride", "notice": None},
        "recent_surgery": {"value": "not_allowed", "scope": "park", "notice": None},
    }


def test_a_field_with_conflicting_sources_carries_the_notice():
    shown = effective(catalogue(), RIDE_ID)

    assert shown["companion_below_in"] == {
        "value": 51,
        "scope": "ride",
        "notice": CONFLICT_NOTICE,
    }
    assert shown["min_height_in"] == {"value": 42, "scope": "ride", "notice": None}
    assert CONFLICT_NOTICE == "Official sources disagree, check with the park"


# The stored height is the strictest one any listed source states.


@pytest.mark.parametrize(
    "field, stored, values",
    [
        ("min_height_in", 36, (36, 42)),
        ("companion_below_in", 48, (48, 51)),
        ("max_height_in", 78, (77, 78)),
        ("min_height_in", None, (None, 36)),
    ],
)
def test_a_looser_height_than_a_source_states_is_rejected(field, stored, values):
    sources = [
        {"type": "guide", "page": "1", "states": {field: values[0]}},
        {"type": "ride_page", "url": "https://example.test/ride", "states": {field: values[1]}},
    ]
    conflicts = [
        {
            "field": field,
            "values": [
                {"source": "guide", "value": values[0]},
                {"source": "ride_page", "value": values[1]},
            ],
        }
    ]
    heights = {"min_height_in": None, "companion_below_in": None, "max_height_in": None}
    heights[field] = stored
    data = catalogue(ride(sources=sources, conflicts=conflicts, **heights))

    assert f"{field} must be the strictest" in problems(data)


def test_disagreeing_sources_must_be_listed_as_a_conflict():
    assert "companion_below_in: conflicts must list" in problems(catalogue(ride(conflicts=[])))


def test_a_conflict_that_leaves_out_a_value_is_rejected():
    conflicts = [{"field": "companion_below_in", "values": [{"source": "guide", "value": 51}]}]

    assert "companion_below_in: conflicts must list" in problems(
        catalogue(ride(conflicts=conflicts))
    )


def test_a_conflict_where_sources_agree_is_rejected():
    conflicts = ride()["conflicts"] + [
        {"field": "min_height_in", "values": [{"source": "guide", "value": 42}]}
    ]

    assert "min_height_in: conflicts lists a field" in problems(
        catalogue(ride(conflicts=conflicts))
    )


def test_a_height_no_source_states_is_rejected():
    assert "max_height_in: no source states it" in problems(catalogue(ride(max_height_in=78)))


# Sources and dates.


@pytest.mark.parametrize("kind", ["official_app", "posted_sign"])
def test_a_verified_record_needs_a_date_for_every_app_or_sign_value(kind):
    seen = {"type": kind, "ride": "Test Coaster", "seen_on": None, "states": {"min_height_in": 42}}
    record = ride(sources=ride()["sources"] + [seen])

    assert f"{kind}: verified record needs seen_on" in problems(catalogue(record))
    assert find_problems(catalogue({**record, "verified_on": None}), TODAY) == []


@pytest.mark.parametrize(
    "source, message",
    [
        ({"type": "guide"}, "needs a page"),
        ({"type": "ride_page"}, "needs a url"),
        ({"type": "official_app", "seen_on": None}, "must name the ride"),
        ({"type": "posted_sign", "ride": "Another Ride", "seen_on": None}, "must name the ride"),
        ({"type": "rumour", "url": "https://example.test"}, "unknown source type"),
    ],
)
def test_a_source_must_say_where_the_value_is(source, message):
    record = ride(sources=ride()["sources"] + [source], verified_on=None)

    assert message in problems(catalogue(record))


@pytest.mark.parametrize(
    "extra, message",
    [
        ({"state": {"min_height_in": 54}}, "unexpected state"),
        ({"states": {"min_height": 54}}, "states cannot hold min_height"),
        ({"states": {"min_height_in": "54"}}, "states cannot hold min_height_in"),
    ],
)
def test_a_typo_inside_a_source_is_rejected_not_ignored(extra, message):
    source = {"type": "ride_page", "id": "second_page", "url": "https://example.test", **extra}

    assert message in problems(catalogue(ride(sources=ride()["sources"] + [source])))


def test_two_sources_with_the_same_name_are_rejected():
    record = ride(sources=ride()["sources"] + [{"type": "guide", "page": "2"}])

    assert "source id used twice" in problems(catalogue(record))


@pytest.mark.parametrize("field", ["verified_on", "seen_on"])
def test_a_date_in_the_future_is_rejected(field):
    record = ride()
    if field == "verified_on":
        record["verified_on"] = date(2027, 1, 11)
    else:
        record["sources"].append(
            {"type": "official_app", "ride": "Test Coaster", "seen_on": date(2027, 1, 11)}
        )

    assert f"{field} is in the future" in problems(catalogue(record))


def test_a_park_rule_needs_a_known_source_and_place():
    rules = {"footwear": {"value": "required", "source": "blog", "verified_on": None}}

    found = problems(catalogue(park_rules=rules))

    assert "park rule footwear: unknown source" in found
    assert "park rule footwear: needs where" in found


def test_a_park_note_needs_a_summary_a_known_source_and_a_place():
    notes = [{"id": "oxygen_tanks", "source": "blog", "verified_on": None}]

    found = problems(catalogue(park_notes=notes))

    assert "park note oxygen_tanks: needs summary" in found
    assert "park note oxygen_tanks: unknown source" in found
    assert "park note oxygen_tanks: needs where" in found


# Shape.


def test_a_misspelled_field_is_rejected():
    record = ride()
    record["motion_sicknes"] = record.pop("motion_sickness")

    found = problems(catalogue(record))

    assert "missing motion_sickness" in found
    assert "unexpected motion_sicknes" in found


@pytest.mark.parametrize(
    "field, value",
    [
        ("pregnancy", "no"),
        ("footwear", "must_be_secured"),
        ("handheld_infants", "allowed"),
        ("may_get_wet", "maybe"),
        ("min_height_in", "42"),
        ("other_listed", {"vertigo": "not_allowed"}),
    ],
)
def test_a_value_outside_the_allowed_ones_is_rejected(field, value):
    assert field in problems(catalogue(ride(**{field: value})))


def test_the_same_ride_twice_is_rejected():
    assert "ride listed twice" in problems(catalogue(ride(), ride()))


def test_loading_a_bad_file_names_every_problem(tmp_path):
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.safe_dump(catalogue(ride(pregnancy="no", footwear="yes"))))

    with pytest.raises(CatalogueError) as error:
        load_catalogue(path, today=TODAY)

    assert "pregnancy" in str(error.value)
    assert "footwear" in str(error.value)


# The SeaWorld file in the repository.


def test_the_seaworld_file_is_valid_and_covers_every_listed_ride():
    data = load_catalogue(CATALOGUE)

    ids = [record["entity_id"] for record in data["rides"]]
    assert data["park_id"] == PARK_ID
    assert sorted(ids) == sorted(SEAWORLD_RIDE_IDS)


def test_the_seaworld_file_has_no_record_for_an_excluded_attraction():
    excluded = yaml.safe_load((ROOT / "config" / "not_rides.yaml").read_text())["parks"][PARK_ID]
    ids = {record["entity_id"] for record in load_catalogue(CATALOGUE)["rides"]}

    assert ids.isdisjoint(entry["id"] for entry in excluded)
