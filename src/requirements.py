"""Ride requirements: check a park's catalogue file and decide what may be shown from it."""
from datetime import date, datetime, timezone
from pathlib import Path

import yaml

CONFLICT_NOTICE = "Official sources disagree, check with the park"
UNKNOWN = "unknown"
NOT_STATED = "no_restriction_stated"

# How to pick between two sources: a higher minimum is stricter, and so is a lower maximum.
HEIGHT_FIELDS = {"min_height_in": max, "companion_below_in": max, "max_height_in": min}

_HEALTH = ("not_allowed", "advised_against", NOT_STATED, UNKNOWN)
_ITEMS = ("not_allowed", "must_be_secured", NOT_STATED, UNKNOWN)
CHOICES = {
    "pregnancy": _HEALTH,
    "high_blood_pressure": _HEALTH,
    "heart_condition": _HEALTH,
    "back_neck_condition": _HEALTH,
    "motion_sickness": _HEALTH,
    "handheld_infants": ("not_allowed", "bench_only", NOT_STATED, UNKNOWN),
    "loose_items": _ITEMS,
    "hats": _ITEMS,
    "glasses": _ITEMS,
    "backpacks": _ITEMS,
    "footwear": ("required", "not_permitted", NOT_STATED, UNKNOWN),
    "may_get_wet": (True, False, UNKNOWN),
}

OTHER_CONDITIONS = {
    "recent_surgery",
    "strobe_effects",
    "fear_of_heights",
    "enclosed_spaces",
    "severely_impaired_vision",
    "unusual_sensation",
    "drugs_or_alcohol",
}
_STRENGTHS = ("not_allowed", "advised_against")

_RIDE_KEYS = {
    "entity_id", "name", "other_listed", "sources", "conflicts", "verified_on",
    *HEIGHT_FIELDS, *CHOICES,
}
# Where each kind of source is found: a page of a shared document, a web address, or
# something a person saw, which needs the ride and the date.
_SOURCE_TYPES = ("guide", "park_policies", "ride_page", "official_app", "posted_sign")
_SEEN_TYPES = ("official_app", "posted_sign")
_SOURCE_KEYS = {"id", "type", "page", "url", "ride", "seen_on", "states", "note"}


class CatalogueError(Exception):
    """Raised when a catalogue file breaks one of the rules."""


def load_catalogue(path, today=None):
    """The parsed file, or CatalogueError naming everything wrong with it."""
    data = yaml.safe_load(Path(path).read_text())
    found = find_problems(data, today or datetime.now(timezone.utc).date())
    if found:
        raise CatalogueError(f"{path}: " + "; ".join(found))
    return data


def find_problems(data, today):
    found = []
    for field, rule in data["park_rules"].items():
        found += [f"park rule {field}: {text}" for text in _rule_problems(data, field, rule, today)]
    for note in data["park_notes"]:
        found += [f"park note {note.get('id')}: {text}" for text in _note_problems(data, note, today)]
    seen_ids = set()
    for record in data["rides"]:
        name = record.get("name")
        if record.get("entity_id") in seen_ids:
            found.append(f"{name}: ride listed twice")
        seen_ids.add(record.get("entity_id"))
        found += [f"{name}: {text}" for text in _ride_problems(record, today)]
    return found


def _date_problems(value, label, today):
    if value is None:
        return []
    if type(value) is not date:
        return [f"{label} is not a date: {value!r}"]
    return [f"{label} is in the future"] if value > today else []


def _choice_problem(field, value):
    # "1 in (True,)" is true in Python, so the type is compared as well.
    if any(type(value) is type(choice) and value == choice for choice in CHOICES[field]):
        return []
    return [f"{field} cannot be {value!r}"]


def _other_problems(value):
    if not isinstance(value, dict):
        return ["other_listed must map a condition to its strength"]
    return [
        f"other_listed cannot hold {condition}: {strength}"
        for condition, strength in value.items()
        if condition not in OTHER_CONDITIONS or strength not in _STRENGTHS
    ]


def _citation_problems(data, entry, today):
    """A park-wide entry names one of the documents and the place in it."""
    found = []
    if entry.get("source") not in data["documents"]:
        found.append("unknown source")
    if not entry.get("where"):
        found.append("needs where")
    return found + _date_problems(entry.get("verified_on"), "verified_on", today)


def _note_problems(data, note, today):
    missing = [] if note.get("summary") else ["needs summary"]
    return missing + _citation_problems(data, note, today)


def _rule_problems(data, field, rule, today):
    found = []
    if field == "other_listed":
        found += _other_problems(rule.get("value"))
    elif field in CHOICES:
        found += _choice_problem(field, rule.get("value"))
    else:
        found.append("not a field")
    return found + _citation_problems(data, rule, today)


def _source_id(source):
    return source.get("id") or source.get("type")


def _source_problems(source, record, today):
    kind = source.get("type")
    name = _source_id(source)
    if kind not in _SOURCE_TYPES:
        return [f"{name}: unknown source type"]
    found = [f"{name}: unexpected {key}" for key in sorted(source.keys() - _SOURCE_KEYS)]
    for field, value in (source.get("states") or {}).items():
        if field not in HEIGHT_FIELDS or not (value is None or type(value) is int):
            found.append(f"{name}: states cannot hold {field}: {value!r}")
    if kind == "guide" and not source.get("page"):
        found.append(f"{name}: needs a page")
    if kind == "ride_page" and not source.get("url"):
        found.append(f"{name}: needs a url")
    if kind in _SEEN_TYPES:
        if source.get("ride") != record.get("name"):
            found.append(f"{name}: must name the ride")
        if record.get("verified_on") is not None and source.get("seen_on") is None:
            found.append(f"{name}: verified record needs seen_on")
        found += _date_problems(source.get("seen_on"), "seen_on", today)
    return found


def _height_problems(record):
    conflicts = {entry["field"]: entry["values"] for entry in record.get("conflicts") or []}
    found = [f"{field}: not a height field" for field in conflicts if field not in HEIGHT_FIELDS]
    for field, strictest in HEIGHT_FIELDS.items():
        stored = record.get(field)
        if stored not in (None, UNKNOWN) and type(stored) is not int:
            found.append(f"{field} is not a whole number of inches: {stored!r}")
            continue
        # None in "states" means the source says there is no such limit. A source that says
        # nothing about the field leaves it out.
        stated = [
            (_source_id(source), source["states"][field])
            for source in record.get("sources") or []
            if field in (source.get("states") or {})
        ]
        limits = [value for _, value in stated if type(value) is int]
        if limits and stored != strictest(limits):
            found.append(f"{field} must be the strictest value stated: {strictest(limits)}")
        if not limits and stored not in (None, UNKNOWN):
            found.append(f"{field}: no source states it")
        listed = [(entry["source"], entry["value"]) for entry in conflicts.get(field, [])]
        if len({value for _, value in stated}) > 1:
            if sorted(listed, key=repr) != sorted(stated, key=repr):
                found.append(f"{field}: conflicts must list every source and its value")
        elif field in conflicts:
            found.append(f"{field}: conflicts lists a field the sources agree on")
    return found


def _ride_problems(record, today):
    found = [f"missing {key}" for key in sorted(_RIDE_KEYS - record.keys())]
    found += [f"unexpected {key}" for key in sorted(record.keys() - _RIDE_KEYS)]
    for field in CHOICES:
        if field in record:
            found += _choice_problem(field, record[field])
    found += _other_problems(record.get("other_listed", {}))

    sources = record.get("sources") or []
    if not sources:
        found.append("has no source")
    ids = [_source_id(source) for source in sources]
    found += [f"{name}: source id used twice" for name in sorted(set(ids)) if ids.count(name) > 1]
    for source in sources:
        found += _source_problems(source, record, today)

    found += _height_problems(record)
    return found + _date_problems(record.get("verified_on"), "verified_on", today)


def _shown(value, scope, notice=None):
    return {"value": value, "scope": scope, "notice": notice}


def effective(catalogue, entity_id):
    """What may be shown for one ride. Anything not verified reads as unknown.

    A ride's own value beats a park-wide rule, which fills in where the ride states nothing.
    """
    record = next((r for r in catalogue["rides"] if r["entity_id"] == entity_id), None)
    if record is None or record["verified_on"] is None:
        record = {}
    rules = {
        field: rule
        for field, rule in catalogue["park_rules"].items()
        if rule.get("verified_on") is not None
    }
    conflicted = {entry["field"] for entry in record.get("conflicts", [])}

    shown = {}
    for field in HEIGHT_FIELDS:
        if field in record:
            notice = CONFLICT_NOTICE if field in conflicted else None
            shown[field] = _shown(record[field], "ride", notice)
        else:
            shown[field] = _shown(UNKNOWN, None)
    for field in CHOICES:
        value = record.get(field, UNKNOWN)
        if field in rules and value in (UNKNOWN, NOT_STATED):
            shown[field] = _shown(rules[field]["value"], "park")
        else:
            shown[field] = _shown(value, None if value == UNKNOWN else "ride")

    own = record.get("other_listed", {})
    park_wide = rules.get("other_listed", {}).get("value", {})
    shown["other_listed"] = {
        **{condition: _shown(strength, "park") for condition, strength in park_wide.items()},
        **{condition: _shown(strength, "ride") for condition, strength in own.items()},
    }
    return shown
