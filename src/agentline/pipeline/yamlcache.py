"""Parsed pipeline YAML, remembered by its exact text.

Parsing takes about 4 ms per pipeline, and the pages that list pipelines, schedules and folders
read every file on each refresh. The key is the whole text, so an entry can't be out of date.
Callers change what they get (`migrate_doc`, the editor's saves), so each one gets its own copy:
the pickled document, loaded again (about 0.1 ms, with positions, comments and quotes).
"""

from __future__ import annotations

import pickle
from functools import lru_cache
from typing import Any

from ruamel.yaml import YAML

MAX_TEXTS = 256  # texts, not pipelines: an edited one counts again until it falls out


class _NotKept(Exception):
    """This document can't be pickled; it is parsed each time."""

    def __init__(self, doc: Any) -> None:
        self.doc = doc


@lru_cache(maxsize=MAX_TEXTS)
def _pickled(text: str, quotes: bool) -> bytes:
    yaml = YAML(typ="rt")
    yaml.preserve_quotes = quotes
    doc = yaml.load(text)
    try:
        return pickle.dumps(doc, pickle.HIGHEST_PROTOCOL)
    except Exception:
        raise _NotKept(doc) from None


def load(text: str, *, quotes: bool = False) -> Any:
    """The round-trip document of `text`, the caller's own. Raises YAMLError."""
    try:
        return pickle.loads(_pickled(text, quotes))
    except _NotKept as e:
        return e.doc
