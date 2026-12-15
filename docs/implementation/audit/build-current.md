# Ranking candidate at c5d2660

See the [later routing build](build-routing.md) for the next candidate.

This identifies the [reviewed source](https://github.com/estill01/libRSI/tree/c5d26605f8cd8fe6e29583e8fcfc829fe052d2c6)
and the [receipt](evidence/build-c5d2660.json). The version field remains
`0.3.0`. Use the digests to distinguish these development products from
[earlier builds](build.md). No registry release or platform certification
is implied.

File | SHA-256
--- | ---
`librsi-0.3.0-py3-none-any.whl` | `61508691a677fa928ecdcf11b9fb00df838a0f690519bb8c8268ce6bc3f3a49f`
`librsi-0.3.0.tar.gz` | `588c642ef81f23739cf20ee6a939413b4e5cf99e80a29e61bf6c7ababd8bc968`
Uncompressed Git tar | `eda39dd6cefbe8c98d97ed619254a8cc20924e969a78e6de77dfa4cf66bc4597`

Two independent builds of `c5d26605f8cd8fe6e29583e8fcfc829fe052d2c6`
wrote four identical wheels. The two raw source archives differed in metadata.
Both contained the same 911 file payloads, including eight generated files.
Normalization retained the contents and executability of those payloads.
Building from either normalized copy reproduced the direct wheel. The checks
cover 903 distributed files plus the normalizer and packaging audit. All 366
package files in the wheel match the Git archive. A repeat with the public
[build script](rebuild.sh) in another directory reproduced both artifact hashes.

## Local replay

Use the [same offline Linux environment and tools](build.md#repeat-locally),
with a full trusted checkout containing this review and its candidate commit.
The script uses the source commit's timestamp `1797319664`. It leaves all
products in a new directory. Use an empty, private parent directory.

~~~sh
candidate=$(mktemp -d)/export
sh docs/implementation/audit/rebuild.sh "$candidate" c5d2660
python -IB docs/implementation/audit/candidate.py --build c5d2660 --receipt-only --dist "$candidate/dist"
~~~

Omit `--dist` to check the pinned receipt and input bytes alone.
Rebuilding also checks the inventory, detecting changes such as new
package files. The tests and audit tools require the full checkout.
Later edits to shipped files require new measurements. The two older
[focused selections](observations.md) pertain to the previous wheel.
They cannot establish that a changed file passed its earlier checks.
