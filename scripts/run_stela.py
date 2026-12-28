"""Convenience launcher for STELA."""

import sys

from stela.main import cli_main

if __name__ == "__main__":
    raise SystemExit(cli_main(sys.argv[1:]))
