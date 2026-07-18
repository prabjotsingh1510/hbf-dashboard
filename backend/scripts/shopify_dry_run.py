#!/usr/bin/env python3
"""
Wrapper script for Shopify Dry Run.
Allows running `python scripts/shopify_dry_run.py`.
"""

import sys
from pathlib import Path

# Add backend directory to Python path if not already there
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.integrations.shopify.dry_run import main  # noqa: E402 - must follow the sys.path bootstrap above

if __name__ == "__main__":
    sys.exit(main())
