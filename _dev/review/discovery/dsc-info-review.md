# Independent information and preference review

**Initial signoff withheld for DSC-034, 036 and 037.** The supplied discovery plan places DSC-031 in B39. B40 covers DSC-032 through 037. I inspected the adjacent scope decision, registrations, store, session execution and owner dispatch, in addition to the B40 modules and acceptance tests. I performed no network activity, external calls, repository edits, study executions or large test runs.

## Reproduce

From /workspace/libRSI run `PYTHONPATH=. .venv/bin/python -B /tmp/dsc-info-review.py`. The script uses small repository test fixtures, synchronous in-process callbacks, a simulated clock and temporary SQLite directories. It prints observations without relying on test failure. The script and initial output appear below for exact reproduction against the reviewed code. A fixed version can terminate earlier by correctly rejecting invalid data.

| File | SHA-256 |
| --- | --- |
| /tmp/dsc-info-review.py | `aa49214eb59930fec7c895da1ae92f46020512b7f5ed7ec5895722f51a29a4e9` |
| /tmp/dsc-info-review.out | `944dca2138532a5cfe0ae0da6798d828b51ddc2818991b8cfe7a7182eacc5ae4` |
| acquisition.py | `4a95cafcf1d38edceae5310202fc5e2d207f55fb0dadaab714c6ac0b6c25ac99` |
| source_value.py | `24b33b2ea9efc245858eabe010f64e37a1f0cd914ecd423b60ccae38846f3c4a` |
| information.py | `3e8a12f96d797bbc1595df475b1aaa67d89284e76ee490fe36b7f26961e76735` |
| preferences.py | `bf270771f61285d7c28b26bb7b4dbad287d03a74cb21238f390b6364631d0fa6` |

## Material findings

1. **DSC-034, 037. A cancelled request can still qualify a source.** A delayed answer settles with a reusable reference after cancellation. Controller execution is correctly suppressed, yet `Inquiry.usable` returns true and `evaluate_source` accepts it. The same approval gap occurs after the earlier session expiry and when revocation was active at settlement and later clears. Only the inquiry deadline is checked for later use. Settle the inclusive charge once, preserve an unusable disposition without the reference, and recheck effective rights and the earlier of both expiration times. A change in rights between calls must not permit duplicate billing or resurrect a declined reference.
2. **DSC-037. A single family can masquerade as ten independent units.** `fresh` is a raw Cohort. The ordinary Cohorts constructor rejects ten distinct case IDs carrying one shared ancestor and separate groups. The source evaluation accepts this same panel, reports ten independent units and calls the effect supported. Apply normal within-panel ancestry, payload and entity checks before inferring support. The current function also accepts future outcome timestamps, even 1000 at now=2. It checks lower bounds against the development cutoff, without any declared upper bound on availability of the observations. Align wall-clock and dataset times explicitly if they are different domains.
3. **DSC-036. A genuine tied preference becomes an inconsistent answer.** Compare two rate outcomes measured over ten cases with left correctness counts (1, 2) and right counts (3, 0). Equal weights produce a tie under the actual Goal rule. The preference implementation sums rounded floats, attributes a left vote to equal weights and refuses a tie. Reuse the exact normalized utility and tolerance used by the decision authority. Preserve the original feasible cohort and never use new weights as retroactive approval.
4. **DSC-034, 037. The detached receipt check only partially binds evidence.** Editing the copied receipt's settled_at extends retention under the original invoice, and changing request.fields.document still validates. The durable Sessions store verifies checksums and the caller cannot edit these fields through the public service. The gap concerns detached `evaluate_source` evidence. Bind effective expiration, settlement, exact grant, action and allowed fields in a persisted verification record. Require the trusted original where possible. A locally recomputable hash alone cannot prove an untrusted issuer.

## Additional issues and interpretation

* A disputed answer leaves the durable receipt byte-for-byte identical to the original outstanding request. The hold is preserved, which is correct. Preserve a redacted dispute marker and any provisional cost separately from the authoritative final invoice, and keep the unresolved request unusable.
* Replaying a preference response verbatim twice doubles the stated price from 2 to 4. This is a review-side tally, separate from actual session debits. Distinguish retransmission from a second paid judgment using idempotence or explicit respondent and response identifiers. Intentional conflicts must remain ambiguous.
* No additional concrete defect was found for DSC-031, 032, 033 or 035 during this review. Scope decisions are tied to the authorized checkpoint, ledger, goal, evaluator and proposed plan. The service restricts answer and scope-review operations to the owner. Gap and sampling outputs are descriptive development guidance and rely on host-provided coverage, economic priors and completeness of ancestry. Deterministic selection logs alone cannot estimate unbiased population outcomes. Curated stress exclusion depends on supplied lineage.
* Source and preference utilities require host participation. Source labels, credentials, consent, availability, the separation of answer keys and the originality of submitted observations remain trusted host attestations. A repeated call to the standalone evaluator cannot prove a panel was consumed once. A structurally valid receipt also does not imply control of a provider or permission for live outreach.

## Initial observations

```text
dispute survives restart? False
cancelled cancelled executions 0 receipt settled usable True
source from cancelled session accepted? True
standard cohort check shared ancestor across independent groups or cohorts
source allowed one common ancestor? True independent units 10
expired original False re-dated receipt True
different document same invoice True
future outcomes True
same answer twice at price 2 4.0
weighted authority review
tie => inconsistent weighted revision? False
left => review weighted revision? True
host-expired status expired receipt settled usable later? True
revoked status search_exhausted receipt settled usable later? True
```

## Exact reproducer

```python
"""Local dry tests using the repository's own tiny fixture. No external effects."""

from tempfile import TemporaryDirectory
from pathlib import Path
from dataclasses import replace
from tests.test_dsc_information import _adapter, _inquiry
from tests.test_goal_contracts import ACCURACY, LATENCY
from librsi.discovery.source_value import evaluate_source
from librsi.discovery.preferences import Preference, review
from librsi.sessions import Sessions, Request, Case, Cohort, Cohorts, Goal, Criterion
from librsi.sessions.metrics import assess
from librsi.identity import digest


def main(directory):
    seen = []
    source = _inquiry(operational=True, handler=lambda _: None)
    host = _adapter(source, seen)
    now = [1]
    with Sessions(directory, host, clock=lambda: now[0]) as sessions:
        sessions.start("test", Request())
        (outstanding,) = sessions.store.receipts("test")
        question = outstanding["action_id"]
        args = dict(source="catalog", version="v1", respondent="owner", actual={"dollars": 1})
        sessions.answer("test", question, **args, reference=None, disposition="disputed")
        print("dispute survives restart?", outstanding != sessions.store.receipt("test", question))
        sessions.cancel("test")
        r = sessions.answer("test", question, **args, reference="doc-ref")
        receipt = sessions.store.receipt("test", question)
        print(
            "cancelled",
            r["status"],
            "executions",
            len(seen),
            "receipt",
            receipt["status"],
            "usable",
            source.usable(receipt, 2, operational=True),
        )

    def scores(n):
        return [{"accuracy": int(k < n)} for k in range(10)]

    def trial(receipt, fresh, now=2):
        return evaluate_source(
            host.goal,
            source,
            receipt=receipt,
            now=now,
            previous=host.cohorts,
            fresh=fresh,
            control=scores(6),
            assisted=scores(9),
            direct=scores(7),
            census=True,
            direct_cost=2,
            assisted_cost=2,
            retrieval_per_use=0.02,
            uses=100,
            calibrated=True,
            look=1,
        )

    fresh = Cohort("new", tuple(Case(f"fresh-{i}", i) for i in range(10)))
    print("source from cancelled session accepted?", trial(receipt, fresh)["accepted"])
    with Sessions(directory / "positive", host, clock=lambda: now[0]) as sessions:
        sessions.start("positive", Request())
        (outstanding,) = sessions.store.receipts("positive")
        q = outstanding["action_id"]
        sessions.answer("positive", q, **args, reference="doc-ref")
        receipt = sessions.store.receipt("positive", q)
    correlated = Cohort(
        "one-origin", tuple(replace(c, ancestors=("one-origin",)) for c in fresh.cases)
    )
    try:
        Cohorts(correlated, (), ())
    except ValueError as err:
        print("standard cohort check", str(err))
    info = trial(receipt, correlated)
    print(
        "source allowed one common ancestor?",
        info["accepted"],
        "independent units",
        info["comparison"]["metrics"]["accuracy"]["n"],
    )
    print(
        "expired original",
        trial(receipt, fresh, now=15)["accepted"],
        "re-dated receipt",
        trial(dict(receipt, settled_at=13), fresh, now=15)["accepted"],
    )
    wrong = dict(receipt, request=dict(receipt["request"], fields={"document": "other-v1"}))
    print("different document same invoice", trial(wrong, fresh)["accepted"])
    future = Cohort("future", tuple(replace(c, time=1, outcome_time=1000) for c in fresh.cases))
    print("future outcomes", trial(receipt, future)["accepted"])

    goal = Goal((Criterion(ACCURACY), Criterion(LATENCY)), priorities=("latency", "accuracy"))

    def rows(n, ms):
        return fresh.rows([dict(accuracy=int(i < n), latency=ms) for i in range(10)])

    reports = {
        name: assess(goal, rows(4, 30), r, alpha=0.05, census=True)
        for name, r in [("fast", rows(7, 1)), ("exact", rows(9, 4))]
    }
    first = review(goal, reports, scope="a", price=2)
    p = Preference(first.comparison["id"], "left", 2)
    print(
        "same answer twice at price 2",
        review(goal, reports, scope="a", price=2, responses=[p, p]).cost,
    )


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        main(Path(tmp))


def weighted_tie():
    from tests.test_goal_contracts import SATISFACTION
    from librsi.sessions.metrics import select

    goal = Goal(
        (Criterion(ACCURACY), Criterion(SATISFACTION)), priorities=("accuracy", "satisfaction")
    )
    weighted = Goal(goal.criteria, weights={"accuracy": 1, "satisfaction": 1})
    cases = Cohort("new", tuple(Case(f"fresh-{i}", i) for i in range(10)))

    def scores(a, b):
        return cases.rows([dict(accuracy=int(k < a), satisfaction=int(k < b)) for k in range(10)])

    def measured(g):
        return {
            k: assess(g, scores(0, 0), scores(a, b), alpha=0.05, census=True)
            for k, a, b in [("lhs", 1, 2), ("rhs", 3, 0)]
        }

    rule = dict(scope="a", price=1, hypotheses=[weighted, goal])
    question = review(goal, measured(goal), **rule).comparison
    print("weighted authority", select(weighted, measured(weighted))["status"])
    if question:
        for value in ("tie", "left"):
            r = review(
                goal, measured(goal), responses=[Preference(question["id"], value, 1)], **rule
            )
            print(value, "=>", r.status, "weighted revision?", r.revision == weighted)


if __name__ == "__main__":
    weighted_tie()


def host_expiry(directory):
    seen = []
    now = [1]
    revoked = [False]
    source = _inquiry(operational=True, handler=lambda _: None, revoked=lambda: revoked[0])
    for phase in ("host-expired", "revoked"):
        now[0] = 1
        host = replace(_adapter(source, seen), expires_at=4)
        with Sessions(directory / phase, host, clock=lambda: now[0]) as s:
            s.start("s", Request())
            (outstanding,) = s.store.receipts("s")
            key = outstanding["action_id"]
            if phase == "host-expired":
                now[0] = 5
            else:
                revoked[0] = True
            result = s.answer(
                "s",
                key,
                source="catalog",
                version="v1",
                respondent="owner",
                actual={"dollars": 1},
                reference="doc-ref",
            )
            receipt = s.store.receipt("s", key)
            revoked[0] = False
            print(
                phase,
                "status",
                result["reason"],
                "receipt",
                receipt["status"],
                "usable later?",
                source.usable(receipt, now[0] + 1, operational=True),
            )


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        host_expiry(Path(tmp))
```

## Follow-up disposition

**Focused signoff granted after correction for the issues above.** The owner changed the acquisition and settlement path. I subsequently implemented the preference and source-evaluation corrections, so review of those two modules after the fixes is a developer recheck. The original independent observations and the frozen workload evidence remain separate.

I reran the same tiny scenarios, with expected failures caught and asserted, using `PYTHONPATH=. .venv/bin/python -B /tmp/dsc-info-recheck.py`. This run also closes and reopens the temporary SQLite store to check dispute persistence. It exited successfully. Script SHA-256 `75f7d4f2e5b542eeca1139551a5c3ee306da155ac5f16b5fd36112c5de506bce`, output SHA-256 `aad1e6496e8c8024cb8ca4e9de8f15ae0fe5aaf5f8e1375f9391cf0349f9d846`.

```text
dispute survives restart? True
cancelled cancelled executions 0 receipt failed usable False
Cancelled source was rejected.
standard cohort check shared ancestor across independent groups or cohorts
Prior source evidence violations all rejected.
same answer twice at price 2 2.0
weighted authority review
tie => review weighted revision? True
left => inconsistent weighted revision? False
host-expired status expired receipt failed usable later? False
revoked status search_exhausted receipt failed usable later? False
```

Focused tests passed for the following nodes. Combined statement and branch coverage for source_value.py and preferences.py reached 100%, comprising 162 statements and 66 branches. Both mypy and Ruff lint passed on the three changed files. No integrated suite was run for this review.

* `tests/test_dsc_information.py::test_dsc_036_preferences`
* `tests/test_dsc_information.py::test_dsc_037_value`
* `tests/test_dsc_information.py::test_dsc_info_preference_votes_match_session_utility`

A host still owns authorization, grant lifecycle, one-use panel claims, known aliases, and the correctness and timing of submitted observations. Pass source and outcome timestamps in the same clock as the evaluation cutoff. An unavailable source with an authoritative, matching bill may support a separately tested fallback. A wrong or unsettled bill cannot. Detached hashes detect mismatches under trusted storage provenance. Distinct preference responses for the same question are preserved, with retransmission defined by an identical question and answer.
