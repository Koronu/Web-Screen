"""Allow ``python -m webscreen`` to run the CLI directly."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
