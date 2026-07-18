"""System-layer models (schema: ``system``).

Importing this package registers every system model on ``Base.metadata``.

Operational bookkeeping for ingestion and reporting: ``etl_runs``, ``api_sync_logs``,
``report_history``, ``source_sync_state``. Unlike raw/analytics data, these tables are operational
and may be pruned.
"""

from app.db.models.system.api_sync_log import ApiSyncLog
from app.db.models.system.etl_run import EtlRun
from app.db.models.system.report_history import ReportHistory
from app.db.models.system.source_sync_state import SourceSyncState

__all__ = [
    "ApiSyncLog",
    "EtlRun",
    "ReportHistory",
    "SourceSyncState",
]
