# Verify a frozen qualification snapshot

Use the [verifier](verify_release.py) at the **exact reviewed revision** from
a trusted checkout. The verifier and the digest it contains are the trust
anchor. Establish the revision independently before running its code. Someone
able to replace both the verifier and the records could issue a different
snapshot.

## Check a review

From the repository root, use Python 3.12 or newer. No package installation,
test execution, model access or network connection is required.

~~~sh
audit=docs/implementation/audit
python -IB "$audit/verify_release.py"
python -IB "$audit/verify_release.py" --id DSC-090
~~~

Both commands check the whole snapshot. The second adds the criterion,
individual test citations, execution reports, commands, source matches,
linked work and its limitations. Choose a criterion from the
[review index](criteria.md). A failure exits nonzero. Preserve the
diagnostic and compare the named file with the trusted revision. A working
tree under development can legitimately fail this check.

1. The verifier compares the SHA-256 of `qualification.sha256` with its
   embedded pin, checks the inventory's canonical form and verifies every
   listed regular file. This includes requirements, studies, test sources,
   implementation, release records, review data and published views. It
   rejects symlinks in listed paths, including directory components.
2. With Git metadata at the root, it also compares the exact tracked path
   set and checks the working bytes against each stage-zero blob ID. New
   tracked files, removed entries, unresolved merges and unstaged changes
   to the payload fail. Use an ordinary full checkout without content
   filters or line-ending conversions. A Git error fails verification.
3. Only then does it import the audit helpers. It compiles all reviews,
   compares the rendered README, criteria and graph byte for byte, joins
   [execution evidence](execution.py) and checks the [reviewed build
   receipt](candidate.py) against the candidate named in the installed
   records. These operations leave the register, views and evidence intact.

The [assessed development build](release.md) uses 945 checked build inputs.
The verifier compares those hashes to this inventory, requires the same
set of runtime files and rejects changes to the input files of each
candidate selection. Earlier wheels remain valid observations of earlier
software. The two build artifacts have a separate file check. To verify
local copies, set `dist` to the directory containing the wheel and source
archive and run the following command from the root.

~~~sh
python -IB "$audit/candidate.py" --build b28c087 --dist "$dist"
~~~

The result describes the recorded observations at their respective revisions.
Check the distinction between historical and installed cases, absent
citations, changed inputs and the candidate count. An observed passing
test can establish a refusal, a fallback or a loss. A consistent snapshot
does not establish a practical benefit, prove an unobserved execution or
qualify later code. See the [work register](README.md) for remaining work.

## Check an exported tree

Set `revision` to the independently trusted full commit ID for this review.
Use a fresh directory and a trusted, complete Git export.

~~~sh
set -eu
work=$(mktemp -d)
git archive --format=tar "$revision" > "$work/review.tar"
mkdir "$work/review"
tar -xf "$work/review.tar" -C "$work/review"
python -IB "$work/review/docs/implementation/audit/verify_release.py" --id DSC-090
~~~

Without a root `.git` entry the command runs without Git and reports
`checked_git_index: false`. It can still verify every listed file. It cannot
detect extra tracked paths in that mode. Untracked files, filesystem modes,
ownership and modification times are outside the digest in either mode.
Use a clean, stationary tree with no untrusted additions or cached Python
code. The check assumes files do not change while it runs.

## Prepare a new snapshot deliberately

Only the release reviewer should propose a new inventory. Finish the review,
inspect the candidate evidence, refresh the generated views and stage the
intended files in the checkout's ordinary Git index first. Include new tests,
studies and guides. Examine untracked files separately. The inventory command
reads the local index and checks its payload against the working tree.
It ignores Git environment overrides and writes only to standard output.

~~~sh
set -eu
audit=docs/implementation/audit
work=$(mktemp -d)
git status --short
git diff --cached --stat
python -IB "$audit/plan.py" --complete --check
python -IB "$audit/verify_release.py" --print-manifest > "$work/qualification.sha256"
sha256sum "$work/qualification.sha256"
~~~

Review the temporary file and changes against the previous inventory.
Every line contains a lowercase 64-digit SHA-256, two spaces, a relative
path and a single LF. Paths use ASCII letters, digits, dots, underscores,
hyphens and forward slashes, in ascending path order. Ambiguous names,
duplicates ignoring case and unsafe components fail. Exactly two paths
are excluded to avoid circular digests, the manifest and its trusted
verifier in this directory.

After review, place the exact bytes at
`docs/implementation/audit/qualification.sha256` and set `PIN` in
`verify_release.py` to the reviewed digest. Include both files in the
release and rerun the normal checks on the frozen tree and its export.
The preparation command cannot update a pin, stage a file, promote a
status or change Git history. Never use it as a repair for a failed check.
