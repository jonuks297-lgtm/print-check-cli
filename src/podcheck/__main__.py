"""Leidžia paleisti įrankį komanda: python -m podcheck"""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
