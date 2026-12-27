"""Shared tigramite internals used by tigramite_adapter and pcmci_ami_adapter."""

from __future__ import annotations

import importlib
from collections.abc import Iterator
from contextlib import contextmanager

import numpy as np

#: Tigramite link-type strings that denote a directed causal edge.
_DIRECTED_LINKS: frozenset[str] = frozenset({"-->", "o->", "o-o"})


def _check_tigramite_available() -> None:
    """Raise ImportError if tigramite is not installed."""
    try:
        importlib.import_module("tigramite")
    except ImportError as exc:
        raise ImportError(
            "tigramite is required for PCMCI+ causal discovery. "
            "Install with `uv sync --extra causal` or `pip install tigramite`."
        ) from exc


@contextmanager
def seeded_global_rng(random_state: int) -> Iterator[None]:
    """Seed NumPy's global RNG for tigramite, then restore the caller's state.

    tigramite draws from the global legacy RNG, so there is no local generator
    to pass. The swap is process-wide: concurrent threads would share it.
    """
    state = np.random.get_state()  # noqa: NPY002
    np.random.seed(random_state)  # noqa: NPY002
    try:
        yield
    finally:
        np.random.set_state(state)  # noqa: NPY002
