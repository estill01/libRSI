# What an exported investigation can establish

[Operator steps](../../observatory.md#check-a-download) · [Implementation](../../../src/librsi/observatory/verification.py) · [Focused checks](../../../tests/test_observe_export.py)

Start from the exact JSON file. Save the fingerprint from a trusted source before sharing or moving the data. Keep text reports for reading. A text report does not preserve every number or event.

## Choose a comparison

| Evidence you have | How to check it | Meaning |
| --- | --- | --- |
| An application or demonstration JSON snapshot | `librsi verify-export FILE` | Recompute each public event hash, check links, state transitions, confirmed totals, pending model use and the outcome at that step. The first link binds private submission information. Internal consistency alone cannot authenticate that link or the plan. |
| A separate fingerprint | Add `--sha256 HEX` | Compare the exact file bytes. Reformatting, even adding a newline, changes this check. Receiving both the file and the fingerprint from an untrusted sender establishes no independent origin. |
| The original supervisor directory | Add `--workspace DIR` | Read the same run through the same event. Compare every field against a freshly checked snapshot. Later events do not change earlier ones. A prefix can agree while the current run has a different outcome. |
| A native investigation, pass or session | Use `--watch DIR` and the same `--labels FILE` if used originally | Reconstruct the projection and match all fields, including the revision. Native views do not export the private event chain. Their revision can change after another commit or even a file move. A trusted fingerprint still lets you check a saved file. |
| The packaged compression example | `librsi verify-export FILE` with the same package | Compare to the packaged recording and its pinned original. Fresh demonstrations belong to the supervisor that ran them. |

The command emits `librsi.observatory-check/v1`. Check the exit status first. An error or a mismatched requested comparison fails the command. Confirm `id`, `through` and `revision` identify the intended decision. A null `matched_source` means the original was not compared. A false `matched_sha256` means no fingerprint was supplied. The number of recomputed public event hashes is zero for native projections. For an agent policy requiring both checks, require the expected source **and** a matched fingerprint.

```python
from pathlib import Path
from librsi.observatory import Observatory, verify_export

def check_application(file: Path, history: Path, trusted_sha256: str) -> dict:
    with Observatory(history, readonly=True) as source:
        return verify_export(file.read_bytes(), source=source, expected_sha256=trusted_sha256)
```

The API accepts bytes, a separately supplied lowercase hexadecimal SHA-256 and an optional `Observatory`, `Native` or Observatory `Service`. It raises `ValueError` when the comparison fails. Choose the local source independently of any file contents. For HTTP readers, the `X-libRSI-Export-SHA256` header on a run, control result or JSON download identifies the exact downloadable JSON for this position. A response requested with `include_count=true` also contains the full event count for navigation. This field is excluded from both the download and its hash. Keep the revision and position in the download URL.

## Verification boundaries

A file comparison cannot establish the honesty of the original measurement. A source comparison cannot show that the workload was representative, that the holdout was independent, or that the approved change remains active. For a host using [paired comparisons](applications/panels.md), run `verify_comparison` on the retained observations. For a watched [learning pass](learning.md), inspect the case boundaries and reviewer authority. For a paid callback compare to the original provider or worker invoice, including abandoned work.

On top of `9f0fa57`, seven exporter cases plus the HTTP boundary and journal retry cases passed. The checker rejected a mismatched digest, changed native revision or captions, inconsistent pending charges, substituted measurements and duplicate keys. A rewritten, rehashed decision passed the internal chain check alone. Separate file and source comparisons each rejected it. A read-only check left an unfinished operation untouched. After writable recovery, both the earlier prefix and the interruption with retained costs matched.

The [browser driver](browser.py) with `--only downloads` saved four real files at 1,360 and 375 pixels, covering a supervised application and a labeled AdaptiveLoop, both full decisions and earlier steps. Each matched the displayed hash, installed CLI and original journal. Both source trees were unchanged. The `controls` check matched the cancelled run after delayed responses and three charged reads.

## A final charge at the observation limit

The supervised journal admits up to 1,500 ordinary events including startup.
It can still record a request to stop and the final result or settlement.
The [boundary check](../../../tests/test_observe_terminal.py) fills a real
journal, saves the cancellation and compares the first 1,500 events, the
next checkpoint and the complete 1,502-event export with the owner.
Only the last one includes the final three tokens. An outstanding model
request still needs reconciliation. The extra positions cannot admit a new
measurement. Recomputing a hash cannot legalize a second closing record.

## Keep the application view with its evidence

An [interactive copy](../../observatory.md#keep-an-investigation-offline)
preserves the current interface for one investigation. Save the JSON
and its SHA-256 separately. If a recipient can use the original local
profile they can build the view with their own installation.

```sh
librsi verify-export saved.json --workspace ./history --viewer review.html
librsi verify-export pass.json --watch ./profile --labels labels.json --viewer pass.html
```

The command requires the exact JSON bytes of the download, including
number spellings. It compares them with the selected source and creates
a new owner-only file. It refuses an existing destination. The
`viewer.sha256` field and the HTTP header on an HTML response cover the
entire HTML file. A newer installed viewer may render the same JSON
differently. To compare decisions across versions, check the JSON itself.

The [renderer](../../../src/librsi/observatory/portable.py) reads one
pinned public projection. It stores each observation once and reconstructs
the header at each position using the same accounting and visibility
rules as the original reader. It admits at most 16 MiB for serialized
events and headers together, then 32 MiB for their escaped container.
Larger histories can still use the existing JSON route within its limits.
The HTML embeds scripts and recorded data. Only open a trusted copy
and check which labels, amounts and observations you can share. The
separate demonstration archive uses the same renderer with a distinct
catalog and its own sources.

The [focused checks](../../../tests/test_observe_portable.py) compare every
included step with its owner, including outstanding and reconciled charges,
a changed revision after cancellation, a failed investigation and named
adaptive measurements. They exercise both delivery paths, limits and
overwrite refusal. The [browser check](browser.py) with `--only portable`
downloads four views from two separate applications, shuts down the server,
blocks browser network access and compares the requested ranges and exact
JSON bytes at 360 and 1,360 pixels. The original history files are unchanged.
