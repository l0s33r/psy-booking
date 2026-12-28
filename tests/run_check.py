"""Run an isolated release check and identify failures in the CI checks UI."""
import os
import runpy
import sys
import traceback
from pathlib import Path


def main():
    script = Path(sys.argv.pop(1)).resolve()
    sys.argv[0] = str(script)
    try:
        runpy.run_path(str(script), run_name="__main__")
    except Exception as error:
        if os.getenv("GITHUB_ACTIONS") == "true":
            frames = traceback.extract_tb(error.__traceback__)
            frame = next(f for f in reversed(frames) if Path(f.filename) == script)
            # Avoid attaching HTTP bodies or environment values to annotations.
            detail = f"{type(error).__name__} at {frame.line}"
            detail = detail.replace("%", "%25").replace("\n", "%0A").replace("\r", "%0D")
            print(f"::error file=tests/{script.name},line={frame.lineno}::{detail}", flush=True)
        raise


if __name__ == "__main__":
    main()
