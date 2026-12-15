# Adoption and recovery across two builds

This is a local comparison of complete builds. The outcome is the time
to reach a verified local configuration under a fixed decision and bill.
The same workload was used to profile the implementation. It is a useful
regression probe with a known answer. The [lifecycle cases](lifecycle.md)
and other [application workloads](application-results.md) address different
questions. This experiment cannot establish the value of recursion, the
contribution of an individual optimization or a population effect.

## Freeze before the paired run

- Compare Linux x86-64 CPython 3.12.14 development installations of
  [2eea04e](evidence/build-2eea04e.json) and
  [b28c087](evidence/build-b28c087.json). Check installed package bytes,
  interpreter and installed dependency versions in every worker. Keep
  computational libraries at one thread. No provider or network work.
- Run four pairs sequentially. The older wheel goes first in pairs one
  and four. The newer wheel goes first in pairs two and three. Each timed
  writer has a new process and empty local directory. Keep both directions
  of cross-reading. Do not run another benchmark concurrently.
- The sensor starts with offset 0. Try 0, 1 and 2 on readings 0 and 1.
  Reference readings are two higher. Minimize absolute error with minimum
  effect 0.5 and require magnitude at most 100. Use 20 and 21 for
  qualification and 30 and 31 for verification. Authorize automatic
  adoption after qualification with a ceiling of 18 evaluations and
  no model or monetary spend. Keep ordinary search and the default seed.
- Start the timer just before `RSI.improve`, after imports, request
  construction and `RSI.open`. Stop at return. Include any lazy imports,
  evaluation, governance and persistence inside that call. Report process
  CPU as primary, elapsed time as secondary, the framework clock and
  Linux process peak resident memory as diagnostics. The memory peak is a
  process high-water mark through return. It includes startup and package
  checks. Report every pair, median by revision, paired fractional
  reductions and their range. Use no significance claim.
- Retain callback traces separately from internal accounting. Require
  equal calls and decisions across builds, verified offset 2, no reused
  verification cases, 12 evaluations, 24 compute units and no other bills
  except elapsed time. Check that the native adoption record matches the
  result, the history has the one committed result and reading 40 yields
  42 after adoption.
- For each writer, launch the other wheel as a separate reader on the
  same path. Repeat the request with unchanged target and scorer identity.
  Reject every extra measurement. Require the exact original result digest
  including its clocks, native receipt, recorded bill, history and served
  output. The explicit post-run serving check is separate from experiments.
- Stop on incomplete pairs or any discrepancy. Describe any failed
  collection and amendments before repeating. Do not discard slow runs.
  Keep affected artifacts private when paths are present. The public
  outputs include typed measurements and digests only.

The two builds also have separate targeted installed checks. Repeating a
test under another wheel establishes a second observation of that test.
It does not increase the number of distinct criteria or test functions.
