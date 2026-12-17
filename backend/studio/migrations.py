"""Old saved specs are brought up to the current spec version, one step at a time.

A migration takes a spec dict at version N and returns it at version N+1. Version 1 to 2 (Studio v2,
Week 13) gives a single-page dashboard its one page and an empty list of hierarchies; its tiles keep
no page, which means the first page. Version 2 to 3 (Week 15) adds empty lists of linked tables and relationships. The tests also run the loop with a made-up version 0.
"""

from collections.abc import Callable

from backend.studio.spec import SPEC_VERSION


def _pages(spec: dict) -> dict:
    """Version 1 had one screen of tiles. It becomes the first (and only) page."""
    return {
        **spec,
        "pages": spec.get("pages") or [{"id": "page1", "title": "Page 1"}],
        "hierarchies": spec.get("hierarchies", []),
    }


def _linked_tables(spec: dict) -> dict:
    """Version 2 had one dataset. Version 3 may link lookup tables; it begins with none, so every field of
    a version 2 spec still means what it meant. Links are copied in from the accepted ones when the
    dashboard is saved (backend/studio/links.py)."""
    return {
        **spec,
        "tables": spec.get("tables", []),
        "relationships": spec.get("relationships", []),
    }


MIGRATIONS: dict[int, Callable[[dict], dict]] = {
    1: _pages,
    2: _linked_tables,
}  # from-version -> function


class MigrationError(ValueError):
    pass


def migrate(spec: dict, steps: dict[int, Callable[[dict], dict]] | None = None) -> dict:
    steps = MIGRATIONS if steps is None else steps
    version = spec.get("spec_version", SPEC_VERSION)
    if version > SPEC_VERSION:
        raise MigrationError(
            f"This dashboard was saved as spec version {version}; this Studio reads {SPEC_VERSION}."
        )
    while version < SPEC_VERSION:
        if version not in steps:
            raise MigrationError(f"There is no way to bring spec version {version} up to date.")
        spec = {**steps[version](spec), "spec_version": version + 1}
        version += 1
    return spec
