# Check the 0d802b8 application and demonstration views

For the later build with persistent journal names and focus, use the
[23b50bb guide and receipt](navigation.md).

[Delivery receipt](delivery.json) · [Installed consumers](../installed.md) ·
[Guide transfer](../retrieval/guides.md) · [Original gallery](README.md)

The viewer in the review bundle comes from
[0d802b8](https://github.com/estill01/libRSI/tree/0d802b822df1c41dab1cf6c2c57f2591589e0d9e).
It labels the reference target separately and shows both gains when
there is another active comparator. Use the receipt to distinguish
the rendering build from the original observations. No new outcome
replaced an earlier one.

| File in the bundle | What to look for | Evidence |
| --- | --- | --- |
| `applications/adaptive.html` | Explicit generation rule, two proposals, 18 saved calls, review and verified strategy. Verification repeated two cases. | [Installed host](../checks/service.json) · 16 steps |
| `applications/application.html` | An attractive result on complete readings followed by four changed payloads. The veto keeps compact JSON active. | [Installed host](../checks/service.json) · 7 steps |
| `applications/guide.html` | The generated formula improves on term counts and loses to the active comparator on both length panels. | [First guide run](../retrieval/guide-results.json) · 16 steps |
| `demonstrations/records/observatory.html` | Separate demonstration catalog, twelve local runs and two archived model studies. | [Original measurements](operational.json) · 243 steps |

For an application, export JSON from the interactive view. Look up the
corresponding entry under `applications` in the repository's delivery
receipt. Compare `sha256` with the full JSON and `viewer.sha256` with the
HTML. From the extracted folder a reader can check the guide copy using

```sh
librsi verify-export applications/guide.json \
  --sha256 a00260740d09e0e780eb86cb4ec77080c30c6644428649de7975a0916c05ce04
python -ISB demonstrations/verify_replay.py demonstrations/records \
  --receipt demonstrations/receipt.json
```

Obtain the delivery receipt independently before trusting files. An
application prefix has its own digest. The original application journals
remain outside the bundle. They were used for source matching, including
the exact captions for the native pass. To repeat the ranking check
of the guide result use [the separate verifier](../retrieval/guides.md#inspect-the-original-outcome).
A successful file check alone says nothing about how a strategy would
perform elsewhere.

## Scope of this build

The updated wheel and normalized source distribution passed separate
MIT audits and installed in two empty environments. The distribution
hashes are in `delivery.json`. Both installations matched the wheel's
479 library files. The package payload digest under
[compare_package](../installed.py) was
`370fc1b1a4665f095da48765376d8473f68d333759bbc96e53a5ec82d28b00e4`.
The 485-input [source fingerprint](../local_review.py) was
`a2a81ba1572e6b3c566c378310bce12f422d5edba581f27ae57824a56940291a`.

Compared with ab52039, the only changed wheel members were
`observatory/static/panels.js`, `observatory/static/app.css` inside
the library and the wheel's RECORD file. The resolved package versions
were unchanged on both installation paths. The installed browser checks
used [the focused driver](../browser.py) with `--only panels`,
`--only comparators` and `--only portable`. The comparison fixture
requires the original Git history. It generated a fresh investigation
and matched its verdict and four projections with the retained first run.
It also exercised a sample with missing uncertainty bounds.

A separate check loaded the three delivered application files with
networking disabled at 360 and 1,360 pixels. It visited all 39 steps
at both widths, verified the full JSON bytes at each width and downloaded
every prefix once across the two widths. Each prefix matched the original
owner via `verify-export`, its own downloaded file hash and the selected source.

The demonstration gallery now embeds the revised assets around exactly
the same 663,991 bytes of study data. Its new receipt differs from
[operational.json](operational.json) only at `offline_replay_sha256`.
The [offline review](../review_gallery.py) reconciled 243 positions,
rejected ten altered copies and inspected both studies and thirteen
downloads with networking disabled. None of this reran a model or
qualified a deployment.
