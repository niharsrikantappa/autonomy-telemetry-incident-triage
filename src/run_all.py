#!/usr/bin/env python3
"""Run the full project pipeline: generate data, then analyze it."""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

for script in ["generate_data.py", "analyze.py"]:
    print(f"\n=== {script} ===")
    subprocess.run([sys.executable, str(HERE / script)], check=True, cwd=HERE)
