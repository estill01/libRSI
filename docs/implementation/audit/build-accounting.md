# Host costs on an installed wheel

The [source revision](https://github.com/estill01/libRSI/tree/3239f2614018182f8032aa145992b4bcbf6b7982)
is `3239f2614018182f8032aa145992b4bcbf6b7982`. Use the hashes to distinguish
development distributions that share version `0.3.0`. The [earlier
measurements](routing/serving-results.md) belong to [another wheel](build-followup.md).

Artifact | SHA-256
--- | ---
`librsi-0.3.0-py3-none-any.whl` | `5c9d203b412a2465bbc8e87ef4e33f8396884fc00ff3aa7b4c1e0dd9fcc5cd7a`
`librsi-0.3.0.tar.gz` | `833a728518fd299536bfff243ec0464ebd50fb48e349fabd16dee98ba2b5eea5`
Git tar | `aedd414bf0fcf81f329ececf9028fdcb399fd0232fd5f9997917b6b8c81d299b`
[Build receipt](evidence/build-3239f26.json) | `e7590a247703041c880039ab0fcbcbcb26503fbe154fd5b7973c987564860683`
[Installed tests](evidence/installed-3239f26.json) | `26edfd5a2175b5ab63b4159eae8556b66a8bdc3c62e27dca0ec8ca878637b31a`
[Application replays](evidence/price-3239f26.json) | `b2fa5a0f753071de13b6314d78e57a4140213529b0163ecba239682c6a097601`

## What changed

The [accounting interface](../../tuning-followup.md) can now reconcile
the full cost of investigating a proposed improvement with measurements
retained by the host. In the stockroom example planning, closing the
run and independent verification cost enough to change one decision
against the incumbent. That comparison alone would have been misleading.
Two simpler direct methods were already preferable to the recommendation.

Each base installation on CPython 3.12.14, 3.13.5 and 3.14.10 on Linux
x86-64 replayed the **same three** saved verification panels. All nine
outputs matched across readers for their respective inputs. There were
no new calls to the application, new independent samples or deployments.

Source Python | Full cost in seconds | Lower net against scanning before → after (s) | First order clearing this cost | Overall
---|---:|---:|---:|---
3.12 | 6.618 | +0.656 → −0.301 | 52,380 | Hold
3.13 | 6.657 | +2.534 → +1.621 | 40,208 | Hold
3.14 | 5.419 | +1.749 → +0.901 | 42,875 | Hold

These are conservative projections for 50,000 ordinary orders. The
[consumer](routing/price_consumer.py) kept each original six-comparison
interval, price per second and horizon. It subtracted the measured data
preparation time from the later clock because the plan charged it in
advance. The original study was already in the bill. All six comparisons
per receipt matched a separate reconstruction to within 10⁻¹² seconds
on each endpoint and on the point estimate. The repayment counts differ
from the [joint analysis](routing/serving-results.md) which additionally
adjusted for testing three interpreters. Both analyses withheld advice
under the stronger controls and changed mix. The replays isolate the cost
effect. They cannot validate the original machine's clock.

To inspect these numbers, Python 3.12+ and the repository are sufficient.
The [reader](routing/review_prices.py) checks the pinned record, checks
the original controls and timing, and reports results per source.
It also verifies the installed scheduling consumer's original hold.

~~~sh
python -ISB docs/implementation/audit/routing/review_prices.py
~~~

## Reproduce the build and focused checks

Follow the [offline prerequisites](build.md#repeat-locally) in a trusted
checkout containing this review. The [builder](rebuild.sh) uses two clean
extractions and `SOURCE_DATE_EPOCH=1797329406`. The four wheels from
source and normalized source distributions were identical. Both source
distributions had the same 926 file contents and normalized hash. A fresh
repeat reproduced both files. The inventory includes 918 source files
plus the two build checks, with 377 installed package members. The MIT
license and metadata checks passed.

~~~sh
audit=docs/implementation/audit
candidate=$(mktemp -d)/export
sh "$audit/rebuild.sh" "$candidate" 3239f26
python -IB "$audit/candidate.py" --build 3239f26 --dist "$candidate/dist"
(
    cd "$candidate/src"
    export UV_PROJECT_ENVIRONMENT="$candidate/dev"
    uv sync --offline --frozen --no-install-project --no-build --extra dev --python 3.12.14
    uv pip install --offline --python "$candidate/dev/bin/python" --no-deps "$candidate"/dist/*.whl
    uv pip check --python "$candidate/dev/bin/python"
)
"$candidate/dev/bin/python" -IB "$audit/wheel_checks.py" "$candidate" \
    "$audit/price-selection.json" "$candidate/installed.json"
~~~

The [selection](price-selection.json) fixes 13 cases from ten functions
before the build. All passed outside the checkout. The record identifies
382 inputs, 124 distributions and 236 loaded package modules. See
[observations](observations.md) for the other selections. Earlier passes
belong to the builds that ran them. A candidate check fails on changed
inputs. Use `--receipt-only` for historical builds.

## Run the same consumer on three interpreters

Have all three interpreters installed locally or set the `PYTHON312`,
`PYTHON313` and `PYTHON314` paths for the base installer. Use the new
export from above. Both install steps require a populated local uv cache.

~~~sh
sh "$audit/install-bases.sh" "$candidate"
for tag in 312 313 314; do
    "$candidate/routing/venv$tag/bin/python" -IB \
        "$candidate/src/$audit/routing/price_consumer.py" "$candidate" \
        > "$candidate/routing/price_$tag.json"
done
~~~

Each installation had 100 distributions. The checker compared the wheel,
installed files and Git export, and confirmed all 236 imported modules
came from that installation. The saved JSON groups the three outputs of
each type (`check`, `pair`, `price`) by interpreter tag. Smoke-test timing
can vary. Compare the `accounts` maps and original report digests.
These are selected compatibility observations on a single Linux machine.
The complete regression, coverage, CI and production gates remain open.
