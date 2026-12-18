"""agentline: durable multi-agent pipeline engine."""

from agentline.app import App, Flow, Submitted
from agentline.context import Advice, AdviceRequest, StepContext
from agentline.errors import BudgetExceeded, NeedsReview, PermanentError, StaleLease
from agentline.ledger import SqliteLedger
from agentline.results import Route, Wait
from agentline.states import ExecStatus, RunStatus
from agentline.worker import Worker


def _installed_version() -> str:
    """The version pyproject.toml gave the installed package (one place to change it)."""
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("agentline")
    except PackageNotFoundError:
        return "0+unknown"


__version__ = _installed_version()

__all__ = [
    "Advice",
    "AdviceRequest",
    "App",
    "BudgetExceeded",
    "ExecStatus",
    "Flow",
    "NeedsReview",
    "PermanentError",
    "Route",
    "RunStatus",
    "SqliteLedger",
    "StaleLease",
    "StepContext",
    "Submitted",
    "Wait",
    "Worker",
]
