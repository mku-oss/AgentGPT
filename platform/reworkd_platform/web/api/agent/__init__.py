"""API for checking running agents."""

from importlib import import_module
from typing import Any

__all__ = ["router"]


def __getattr__(name: str) -> Any:
    if name == "router":
        return import_module("reworkd_platform.web.api.agent.views").router
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
