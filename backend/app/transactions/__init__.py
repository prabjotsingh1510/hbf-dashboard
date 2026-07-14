"""Transaction layer — owns commit/rollback boundaries so repositories stay commit-free."""

from app.transactions.manager import TransactionManager

__all__ = ["TransactionManager"]
