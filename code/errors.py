"""Exceptions shared by retrieval, generation and evaluation; imports nothing from the app.

Kept in a neutral module so retrieval.py never has to import rag.py (no cycle).
"""


class IntegrityError(ValueError):
    """Source, snapshot, chunk or index integrity failed: never degrade, fail closed.

    Subclasses ValueError so every existing handler keeps its old behavior.
    """


class HeldOutGuardError(PermissionError):
    """A research run was refused before any API call or artifact write."""


class BudgetExceeded(RuntimeError):
    """A per-query cap of a research policy was reached before sending a request.

    Never evidence that the corpus lacks the answer; reported as its own outcome.
    """
