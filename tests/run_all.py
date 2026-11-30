"""Run every test file in this folder. Prints one summary line at the end."""
import os
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
total = passed = 0
for f in ("test_hall_outfits.py", "test_string_sets.py", "test_roster.py"):
    r = subprocess.run([sys.executable, os.path.join(here, f)], capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or ["0/0"])[-1]
    print(f"{f}: {last}")
    if r.returncode:
        print(r.stdout[-3000:], r.stderr[-3000:])
    a, b = last.split()[0].split("/")
    passed += int(a)
    total += int(b)
print(f"ALL: {passed}/{total} test functions passed")
sys.exit(0 if passed == total else 1)
