"""Backward-compatible entry point. New commands and documentation use pitdroid.py."""
from runpy import run_module

if __name__ == "__main__":
    run_module("pitdroid", run_name="__main__")
