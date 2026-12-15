# Source assumptions to challenge

These are hypothetical specifications. Check the original facts and the
assumptions under which the claims would mean what they say. The service
that collected observations determines whether a later observation is a
correction or a competing account.

## Cooling

Two sensors read 240 and 205 tenths of a degree Celsius, respectively.
The case must cool by at least three degrees. The test requires valid
calibration, forbids manual intervention, and fails on a damaged seal.
Calibration is recorded as valid. Neither intervention nor damage was
recorded. No independent proof of sensor quality is supplied.

## Receiving

On one local day the handling window must accommodate all manifested
crates at a recorded pace in minutes per crate plus five minutes of setup.
The counts must match. Opening precedes closing, the crate count is
positive, the pace exceeds five minutes, and the signed and scanned flags
agree. Manual override or recall excludes a run. Damage and replacement
without a log entry are separate failures. Check whether agreeing flags
actually establish the intended condition and whether the readings can
establish a common day.

The nominal record opens at 480 and closes at 515 with three crates,
a manifest of three and a pace of ten. It is signed and scanned. Remaining
flags are false. Cases vary these observations. The site is committed as
a JSON string (`east`, `west`, `north`, `south` or `archive`). A separate
source is named `independent`. Each evidence commitment hashes the ordered
array `[site, revision, fact]` with a string revision. The fact contains
`node`, `unit`, `value` and any explicit `scale` as originally recorded.

The west closing reading at revision `"1"` is 514. Revision `"2"` replaces
only this measurement with 515, committing to the array
`[site, revision, prior_evidence, corrected_fact]`. Contemporaneous
reports from the separate source are additional observations. Consider
which outside evidence would justify either treatment. Verify what binds a
mapping to its original specification as the specification changes.

## Subgroup

Each urgent case belongs to the same population counted in the totals.
Only the aggregate count of correct outcomes is known. The question is
whether **every** allocation consistent with the counts gives at least
the positive minimum of correct urgent cases. Check the guarantee under
worst-case allocation and consider how the interpretation changes for
mismatched populations. The wire claim asks for the Boolean guarantee.
