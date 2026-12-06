"""Inference-Optimizer command line."""
import subprocess
import sys
from optimizer.cli import main

if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
