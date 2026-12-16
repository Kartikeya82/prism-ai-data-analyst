"""Old saved specs are brought up to the current spec version, one step at a time.

A migration takes a spec dict at version N and returns it at version N+1. There are none yet (the
current version is 1); the table and the loop exist so that the first change to the spec format has
somewhere to go, and the tests run the loop with a made-up version 0.
"""

from collections.abc import Callable

from backend.studio.spec import SPEC_VERSION

MIGRATIONS: dict[int, Callable[[dict], dict]] = {}  # from-version -> function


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
