# Phase 2: Catalogue, PR 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** A validated, unverified requirements file for SeaWorld Orlando's 17 rides, and the code that decides what may be shown from it.

**Architecture:** One YAML file holds park-wide rules and one record per ride. `src/requirements.py` validates it and combines ride values with park rules. Nothing is served yet (phase 3).

**Tech Stack:** Python 3.13, PyYAML, pytest.

**Spec:** `docs/superpowers/specs/2026-12-30-phase-2-catalogue-design.md`

## Global Constraints

- Never invent, infer or copy a requirement. A value no official page states is `unknown`.
- Every `verified_on` and every app `seen_on` stays empty in this PR.
- Sources disagree: store the higher minimum or companion height, or the lower maximum, list every
  value in `conflicts`, and show `Official sources disagree, check with the park`.
- Source types: `guide`, `park_policies`, `ride_page`, `official_app`, `posted_sign`.
  The last two carry the ride and the date seen.
- Heights in inches, as printed. Summaries in our own words.

## Review Focus

1. An unverified record must never show a value.
2. A ride with no record (SEAQuest) reads as `unknown`, not as an error.
3. A hand edit that stores a looser height than a listed source must fail validation.
4. A verified record with an app or sign value nobody dated must fail validation.
5. A misspelled field must fail validation, not be ignored.

## Task 1: Validation and combine logic

**Files:** create `src/requirements.py`, `tests/test_requirements.py`.

**Produces:**
- `CONFLICT_NOTICE: str`, `CatalogueError(Exception)`
- `find_problems(data: dict, today: date) -> list[str]`
- `load_catalogue(path, today: date | None = None) -> dict`, raises `CatalogueError`
- `effective(catalogue: dict, entity_id: str) -> dict[str, dict]`, field to
  `{"value", "scope": "ride" | "park" | None, "notice"}`; `other_listed` is condition to the same.

- [ ] Write the tests, one or more per Review Focus line; run them; expect import failure.
- [ ] Implement; run them; expect pass.
- [ ] Commit.

## Task 2: Data file

**Files:** create `data_curated/requirements/seaworld_orlando.yaml`; extend the tests.

- [ ] Test: the file loads with no problems and holds exactly the 17 ride ids, none of them in
  `config/not_rides.yaml`. Expect failure: no file.
- [ ] Write the 17 records from the design doc's tables and the app values. Run; expect pass.
- [ ] Commit.

## Task 3: Docs

**Files:** modify `docs/product-spec.md`, `docs/decisions.md`, the design doc.

- [ ] Update the record, the data sources table and the design doc; add decision 004.
- [ ] Run the whole suite, commit, push, open the PR, wait for `test`, squash merge.
