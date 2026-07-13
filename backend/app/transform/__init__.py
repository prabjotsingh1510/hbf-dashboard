"""Transformation jobs that read the immutable ``raw`` layer and build cleaned ``analytics`` facts.

Raw rows are read-only inputs; transforms never write back to ``raw``. Not implemented in the
backend-foundation milestone.
"""
