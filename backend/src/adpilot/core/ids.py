"""Identifier helpers. Primary keys are UUIDv7 generated in the application."""

from __future__ import annotations

import uuid

import uuid_utils

# Fail-closed sentinel set as tenant context when none is bound. Never a valid org id.
NIL_UUID = uuid.UUID(int=0)


def new_id() -> uuid.UUID:
    return uuid.UUID(bytes=uuid_utils.uuid7().bytes)
