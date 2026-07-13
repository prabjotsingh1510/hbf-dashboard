"""Report *builders* — one builder per report section, assembling rendered fragments.

Folder structure only in this milestone. Builders will call the business-logic layer (never the
database directly) so the weekly report and the dashboard always share one calculation path.
"""
