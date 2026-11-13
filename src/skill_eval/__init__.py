"""Eval-driven skill improvement harness."""

__version__ = "0.3.0"


class SkillEvalError(Exception):
    """A condition the harness refuses to continue past, named for the user."""

    resume: str | None = None


def _reason(exc: Exception) -> str:
    """Name the exception type as well as its message.

    Everything a case can do to itself is written down rather than raised, so a bug
    in the harness would otherwise be indistinguishable from a run that misbehaved.
    """
    return str(exc) if isinstance(exc, SkillEvalError) else f"{type(exc).__name__}: {exc}"
