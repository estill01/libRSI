# libRSI review and learning repository

| ID | Objective | Prerequisites |
|---|---|---|
| REV-1 | Trace all 362 implementation records to current source, direct integration and available tests, distinguish implemented from demonstrated and stale evidence | None |
| REV-2 | Review architecture, cross-boundary costs, transfer mechanisms and stop decisions. Identify unsupported claims and the highest leverage improvements | REV-1 |
| REV-3 | Run reproducible focused measurements for realistic workflows. Separate cold and warm costs, provider work, calls, database I/O and budget accounting | REV-1 |
| EX-1 | Versioned evidence and context contracts. Only non-executable, privacy-minimized, checked source exports. Quantity, uncertainty, failure costs, rights and lineage | REV-1 |
| EX-2 | Quantitative suitability: local compatibility, external claims vs independent replications, risk, cost, units and sample limits. Offer abstention under uncertainty. | EX-1 |
| EX-3 | Durable catalog for private and shared applications, public read opt-in, immutable versions, roles, review, withdrawal, audit events, paging, deduplication and replication | EX-1 |
| EX-4 | JSON API with documented contract, health and readiness, local-only defaults, optional public visibility, scoped write access and explicit approvals | EX-2, EX-3 |
| EX-5 | Integrate exchange into the actual learning pipeline. Discover, review, nominate, evaluate in independent local cohorts and incorporate only via explicit host choice. Recheck revisions and withdrawal. | EX-2, EX-3 |
| EX-6 | Focused, accessible repository UI with search and filters, package versions, scorecard, suitability controls, source and repeat outcomes, publish and review flows | EX-4 |
| EX-7 | Operator and user experience: setup, trusted boundaries, identity, backup/restore, terms, onboarding and local/public examples | EX-4, EX-5, EX-6 |
| EX-8 | Prove independent applications can contribute, disagree, reuse and retire lessons. Verify failure and offline behavior. Measure cold/warm costs of package selection | EX-4, EX-5, EX-6 |
| REV-4 | Reconcile new implementation with original evidence, recommendations, reproducible artifact and verification summary | EX-7, EX-8, REV-2, REV-3 |
