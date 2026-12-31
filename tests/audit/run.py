"""Run all extra desktop probes and report every failing group in one pass."""

import subprocess
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
groups = {
    "page": [""],
    "window": [""],
    "lifecycle": ["slowcopy", "ack", "shutdown", "ownership", "handles"],
    "cluster": ["ownership", "shutdown", "retries", "stale"],
}
failed = []
for group, scenarios in groups.items():
    for case in scenarios:
        name = f"{group} {case}".strip()
        print(f"\n--- {name} ---", flush=True)
        cmd = [sys.executable, str(here / f"{group}.py")]
        if case:
            cmd.append(case)
        if subprocess.run(cmd, check=False).returncode:
            failed.append(name)

if failed:
    sys.exit("Failed groups: " + ", ".join(failed))
print("All extra checks passed")
