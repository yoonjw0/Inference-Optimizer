"""Backward-compatible entry point. New commands and documentation use inference_optimizer.py."""
from runpy import run_module

if __name__ == "__main__":
    run_module("inference_optimizer", run_name="__main__")
