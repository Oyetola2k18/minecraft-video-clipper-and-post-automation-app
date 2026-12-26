"""Exceptions shared by the editor, renderer and publisher."""

from __future__ import annotations


class StudioError(Exception):
    """A problem the user can fix or review."""


class Paused(Exception):
    pass
