"""Eval-driven skill improvement harness."""

__version__ = "0.1.0.dev0"


class SkillEvalError(Exception):
    """A condition the harness refuses to continue past, named for the user."""
