"""Point-in-time snapshot capture.

Because KPIs are never stored (they are always recomputed from fact tables), this package instead
captures *raw state that is otherwise unrecoverable or expensive to reconstruct*: inventory levels,
campaign state, and a frozen daily-revenue figure. Snapshots are append-only, mirroring the raw
layer's immutability principle.

These are placeholders — no capture logic is implemented in the backend-foundation milestone.
"""
