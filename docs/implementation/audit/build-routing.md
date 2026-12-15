# Local candidate with grouped routing and per-family field collection

The [commit](https://github.com/estill01/libRSI/tree/deea5f98106de96dcb836ead30ddfb41552be548)
identifies this development build. The version remains `0.3.0`. Compare
digests with the [receipt](evidence/build-deea5f9.json). The older
[ranking](build-current.md) and [installation](build.md) checks refer to
different builds. This review includes no publication or certification.

File | SHA-256
--- | ---
`librsi-0.3.0-py3-none-any.whl` | `6ce55aade7979386535f82f5b2a0872455751c04a1666979737c8e9b56ea4260`
`librsi-0.3.0.tar.gz` | `21f3fc319972b9103e5d693fe3d258935205cd533ed4bd26b67cdf6f296bf64a`
Uncompressed Git tar | `a39ac7785a66de9c7f613c29eee6af03a836b356da38a0e04683d206e541c183`
Receipt | `ea4b65a6569d594989fc14a3c161e5933dd6fa72b90320b98d73b478dc1e8612`

Two fresh extractions of the archive produced identical direct wheels.
The original source archives varied in metadata. Every one of their
919 file payloads matched, including eight generated files. Normalization
preserved the payload and file modes. The two normalized source archives
were byte-identical. Both yielded the same wheel when rebuilt. The 371
package files matched the corresponding files in Git. A separate repeat
of the two builds with [the public script](rebuild.sh) reproduced both
distribution digests.

## Local replay

Follow the [build environment instructions](build.md#repeat-locally)
on Linux with Python 3.12.14, a local uv cache and a full trusted checkout.
The script selects `SOURCE_DATE_EPOCH=1797324352` from the commit.

~~~sh
candidate=$(mktemp -d)/export
sh docs/implementation/audit/rebuild.sh "$candidate" deea5f9
python -IB docs/implementation/audit/candidate.py --build deea5f9 --dist "$candidate/dist"
~~~

The verifier compares the 911 original distributed inputs, packaging
audit and normalizer with this checkout. Use `--receipt-only` to check
an earlier build independently of later edits. A clean replay checks
the full package inventory including additions and omissions.

For the [conditional experiment](routing/protocol.md) and
[history replay](scheduling/history.py), make the base dependencies and
all three Python interpreters available locally and use a new export.
Set `PYTHON312`, `PYTHON313` or `PYTHON314` to an interpreter path if
automatic lookup cannot find that environment.

~~~sh
sh docs/implementation/audit/routing/run.sh "$candidate"
~~~

The script installs the wheel and checks its members and declared dependencies
in three isolated environments. It writes raw observations under
`$candidate/routing`. Keep those results separate from the frozen record.
