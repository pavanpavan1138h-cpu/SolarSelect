"""SolarSelect Phase 9 Person 3: retraining, evaluation, versioning and promotion.

Additive package. It reads (never rewrites) the frozen Phase 5 artifacts, the
processed datasets and the monitoring thresholds, and keeps all of its own state
in a separate lifecycle registry directory (default: ``model_registry/``).
"""
