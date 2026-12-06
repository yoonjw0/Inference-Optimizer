"""Legacy CLI entry point. Use inference_optimizer.py for new commands."""
from runpy import run_module

from optimizer.cli import add_backend, ask, main, parser, run_sweep

__all__ = ["add_backend", "ask", "main", "parser", "run_sweep"]

if __name__ == "__main__":
    run_module("inference_optimizer", run_name="__main__")
