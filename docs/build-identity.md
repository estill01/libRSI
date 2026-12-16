# Check the installed library

Pin the wheel that the owner reviewed and the expected Python sources in
an independent release record. Several source revisions can have the
same package version. Use a fresh virtual environment, a non-editable
installation and the same interpreter that will serve the application.

```sh
python -IB -m librsi.conformance.build
```

This prints the imported version, file counts and three SHA-256 values.
For each scope, hash each file's bytes with SHA-256. Serialize the map
from relative POSIX path to lowercase hex digest as UTF-8 JSON with sorted
keys, no escaping of non-ASCII characters, no extra spaces and no trailing
newline. Hash those bytes with SHA-256.

| Field | Scope and file names |
| --- | --- |
| `package_sha256` | All regular files under `librsi/`, relative to that directory, excluding interpreter bytecode in `__pycache__`. |
| `python_sha256` | All `.py` files under `librsi/`, including nested directories. |
| `portable_sha256` | Direct `.py` children of `librsi/exchange/portable/`, by basename. |

To check against an approved build, pass the recorded pins. Never read
a proposed pin from the provider response or trust a newly observed
digest simply because it matches a second read of the same file.

```python
from pathlib import Path
from librsi.conformance.build import verify_installation


def require_approved(wheel: Path, approved: dict[str, str]):
    return verify_installation(
        wheel,
        wheel_sha256=approved["wheel_sha256"],
        python_sha256=approved["python_sha256"],
        portable_sha256=approved["portable_sha256"],
    )
```

The wheel digest covers the archive bytes. A second check compares every
file under the wheel's `librsi/` directory to the import location before
checking the source pins. An evaluator match alone can never satisfy this
operation. Changing a browser asset can leave all Python digests intact
while invalidating the payload comparison.

Use a trusted installer and isolated interpreter. The checker runs inside
the environment being examined. It cannot authenticate itself, verify
loaded process memory or guarantee that files stay unchanged. Validate
the dependency lock, interpreter and [reproducible build](reproducible-builds.md)
separately. Retain the previous environment through upgrade and replay
the consumer's historical decisions, current permissions and refusal
cases before approving a new revision.
