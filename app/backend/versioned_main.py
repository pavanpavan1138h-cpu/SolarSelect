"""Versioned-model API entry point (Phase 9 Person 3).

Launch: python -m uvicorn app.backend.versioned_main:app
Serves the production version recorded in model_registry/production.json (override the
directory with LIFECYCLE_DIR). ``app.backend.main`` and its frozen/registry modes are unchanged.
"""
from src.model_lifecycle.serving import create_versioned_app

app = create_versioned_app()
