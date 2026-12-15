# Offline checks for a candidate wheel

Use a dedicated directory outside the checkout. Place `check_ranges.py`, its
`pins/` folder and the candidate source tree's `tools/check_install.py` there.
Set `WHEEL` to the candidate wheel and `SHA256` to its independently recorded
SHA-256. Supply CPython 3.12.14, 3.13.5 and 3.14.10 and uv 0.13.9 on Linux
x86-64. If the interpreter names are unavailable on PATH, set the variables
`PYTHON312`, `PYTHON313` and `PYTHON314` to their absolute paths.

For a fresh directory, explicitly allow downloads of hash-pinned PyPI wheels.

```sh
python3.12 -I -B check_ranges.py "$WHEEL" --sha256 "$SHA256" --fetch > receipt.json
```

Use the existing isolated environments offline for later candidates.

```sh
python3.12 -I -B check_ranges.py "$WHEEL" --sha256 "$SHA256" > receipt.json
```

Set `--checker /path/to/tools/check_install.py` to use a different copy of
the installation check. Inspect the exit status before using the receipt.
The helper reinstalls the candidate wheel in five disposable environments
beside itself. It never invokes source builds, upgrades the repository lock
or installs package extras.

All five profiles use 96 shared package pins. Three more pins come from each
profile. The minimum profile exercises every direct lower bound on all three
Python minors. The middle profile uses NumPy 2.5.2, SciPy 1.18.1 and NetworkX
3.6.1. The alternate profile follows a fresh PyPI resolution with NumPy 2.5.5,
SciPy 1.18.1 and NetworkX 3.7. Both run on Python 3.12.14. The profiles
freeze their observed resolutions for reproducibility. They do not prequalify
future versions, other hardware, operating systems or arbitrary mixtures.

The helper checks the complete installed version inventory and runs
`uv pip check`. It reads each installed package member against the candidate
archive, then runs the external checker under Python isolated mode. It
verifies the direct minima against installed distribution metadata and runs
a four-evaluation libRSI quadratic search on a known integer optimum, plus
a NetworkX ordering check. The receipt omits host paths and elapsed times.
