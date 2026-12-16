/* Both watched AdaptiveLoop passes and the SQLite example use native stage evidence. */
"use strict";

const learningView = (() => {
  const stages = {
    inputs: "Host criteria",
    reflection: "Reflection",
    "hypothesis-generation": "Candidate generation",
    investigation: "Training evidence",
    selection: "Selection",
    training: "Training",
    historical: "Recheck on training cases",
    "forward-shadow": "Shadow",
    governance: "Review and approval",
    application: "Application",
    verification: "Verification",
    effect: "Change record",
  };
  function groups(r) {
    const passes = [];
    let pass;
    for (const e of r.events) {
      const d = e.evidence;
      if (!d) continue;
      if (d.stage === "inputs") {
        pass = {
          inputs: e,
          events: [],
          scores: [],
          checks: [],
          names: new Map(),
          metrics: new Map(),
          selected: new Set(),
        };
        passes.push(pass);
      }
      if (!pass) continue;
      if (d.stage === "training-scores") pass.scores.push(e);
      if (d.threshold != null && d.metric_root && d.candidate_root) pass.checks.push(e);
      if (d.stage === "selection") {
        pass.selection = e;
        pass.selected = new Set(d.selected);
      }
      if (d.stage === "governance") pass.governance = e;
      if (d.stage === "hypothesis-generation") pass.proposal = e;
      if (d.stage === "reflection") pass.reflection = e;
      if (d.stage === "investigation") pass.investigation = e;
      for (const key of ["baseline", "strategy", "candidate", "applied", "after"]) {
        if (e.captions?.[key] && d[key + "_root"])
          pass.names.set(d[key + "_root"], e.captions[key]);
      }
      if (d.metric_root && (e.captions?.metric || e.sample)) {
        const s = e.sample;
        pass.metrics.set(
          d.metric_root,
          e.captions?.metric || s.metric + (s.unit ? " (" + s.unit + ")" : ""),
        );
      }
      if (
        d.stage === "training-scores" &&
        d.strategy_root &&
        e.sample &&
        !pass.names.has(d.strategy_root)
      )
        pass.names.set(d.strategy_root, e.sample.label);
      if (d.decision?.workflow === "learning") pass.end = e;
      if (d.stage || d.schema === "librsi.model-use/v1" || e === pass.end) pass.events.push(e);
    }
    return passes;
  }
  const title = (pass, d) =>
    pass.names.get(d.candidate_root || d.strategy_root) ||
    (d.ordinal === 0 ? "Baseline" : "Candidate " + d.ordinal);
  const metricName = (pass, d) =>
    pass.metrics.get(d.metric_root) ||
    cap(d.role || "Metric") + (d.metric_index ? " " + d.metric_index : "");
  const direction = (d) =>
    d.direction === "decrease"
      ? "Lower is better"
      : d.direction === "increase"
        ? "Higher is better"
        : "Direction unavailable";
  const scope = (d) => obj(stages, d.stage, cap(d.stage));
  const paired = (d) =>
    [
      trace.count(d.wins, "win"),
      trace.count(d.ties, "tie"),
      trace.count(d.losses, "loss", "losses"),
    ].join(" · ");
  const interval = (d) => trace.num(d.effect_lower) + " to " + trace.num(d.effect_upper);
  const method = (d) =>
    d.method === "student-standard-error" ? "Student standard error" : cap(d.method);
  const unknown = "Not recorded";
  function details(e, r) {
    const p = groups(r).find((p) => p.checks.includes(e));
    if (!p) return "";
    const d = e.evidence;
    return `<section class="stack tight">
      <h3>${esc(metricName(p, d))} · ${esc(scope(d))}</h3>
      ${dl(
        [
          ["Requirement", cap(d.role) + " · " + direction(d)],
          ["Compared setting", title(p, d)],
          ["Baseline", trace.num(d.baseline)],
          ["Candidate", trace.num(d.candidate)],
          ["Effect interval", interval(d)],
          ["Minimum effect", trace.num(d.threshold)],
          ["Method", method(d)],
          ["Paired outcomes", paired(d)],
          ["Decision", cap(d.decision)],
        ],
        "compact",
      )}
      <small>A positive effect favors the candidate. The recorded interval and the requirement apply to this metric and panel.</small>
      ${d.method === "student-standard-error" ? "<p>Wins and losses compare the same cases. This method widens the two means separately before taking their difference. A candidate can win every case and still fall short at the lower bound.</p>" : ""}
      </section>`;
  }
  function scores(pass) {
    const { card, num, short } = trace;
    if (!pass.scores.length) return "";
    const rows = [];
    for (const e of pass.scores) {
      const d = e.evidence;
      const selected = pass.selected.has(d.strategy_root);
      const baseline = d.ordinal === 0;
      const name = title(pass, d);
      const view = `<button class="scoreRow" data-act="event" data-v="${e.seq}">
        <span><b>${esc(name)}</b><small>${esc(short(d.strategy_root))}</small></span>
        <span><b>${num(d.mean)}</b><small>${fmt(d.successful)} of ${fmt(d.expected)} scored${d.failed ? " · " + fmt(d.failed) + " failed" : ""}</small></span>
        ${baseline ? tag("Baseline") : selected ? tag("Handoff", "green", "check") : pass.selection ? tag("No handoff") : tag("Proposed", "violet")}
        ${ico("right")}</button>`;
      const match = rows.find((x) => x.metric === d.metric_root);
      if (match) match.html += view;
      else
        rows.push({
          metric: d.metric_root,
          name: metricName(pass, d),
          direction: direction(d),
          html: view,
        });
    }
    const content = rows
      .map(
        (x) =>
          `<div class="stack tight"><div class="between"><h3>${esc(x.name)}</h3><small>${x.direction}</small></div>${x.html}</div>`,
      )
      .join("");
    return card(
      "Training means",
      "chart",
      content +
        `<small>Mean over successful measurements. A proposal can improve one score and still miss another requirement. Open a row for the source and strategy reference.</small>`,
    );
  }
  function investigation(pass) {
    const e = pass.investigation;
    if (!e) return "";
    const { card, open, num, count, rows, line, state } = trace;
    const hypotheses = e.evidence.hypotheses || [];
    const body = rows(
      hypotheses.map((h) => {
        const score = pass.scores.find((x) => x.evidence.ordinal === h.ordinal);
        const label = "Candidate " + num(h.ordinal);
        const notes = [
          score && title(pass, score.evidence) !== label ? title(pass, score.evidence) : "",
          h.observations != null ? count(h.support, "supporting comparison") : "",
          h.counterexamples != null ? count(h.counterexamples, "counterexample") : "",
          h.neutral ? num(h.neutral) + " neutral" : "",
          h.policy_score != null ? "Policy score " + num(h.policy_score) : "",
          h.retired_reason ? "Retirement reason · " + cap(h.retired_reason) : "",
        ];
        return line(
          label,
          notes.filter(Boolean).join(" · "),
          tag(state(h.status, "No verdict"), h.status === "supported" ? "violet" : ""),
        );
      }),
    );
    return card(
      "Which hypotheses reached screening?",
      "findings",
      `<p>A gain on any objective can support a hypothesis. Only supported hypotheses can advance to the joint check of all objectives and guardrails.</p>${body}
      <small>Policy scores summarize recorded evidence. Retirement stops a branch and can reflect a limit on further experiments. Neither support nor retirement authorizes a change.</small>`,
      open(e, "Evidence"),
      "learnSignals",
    );
  }
  function ranking(pass) {
    const e = pass.selection;
    if (!e) return "";
    const d = e.evidence;
    const { card, num, open } = trace;
    const rankings = d.rankings || [];
    const rows = rankings
      .map(({ ordinal, eligible, rank }) => {
        const checks = pass.checks.filter(
          (x) =>
            x.evidence.ordinal === ordinal &&
            x.evidence.stage === "training" &&
            x.evidence.role === "objective",
        );
        const label = checks.length ? title(pass, checks[0].evidence) : "Candidate " + ordinal;
        const bounds = checks
          .map((x) => metricName(pass, x.evidence) + " · " + num(x.evidence.effect_lower))
          .join(" / ");
        const decision = !eligible
          ? tag("Ineligible", "orange")
          : rank === 1
            ? tag("Rank 1", "green")
            : tag("Rank " + rank);
        return `<div class="between rankLine"><span><b>${esc(label)}</b>${label !== "Candidate " + ordinal ? `<small> · Candidate ${esc(ordinal)}</small>` : ""}<small>${esc(bounds || "No objective interval shown")}</small></span>
        <div class="actions">${decision}${d.winner === ordinal ? tag("Nominee", "violet") : ""}</div></div>`;
      })
      .join("");
    return card(
      "How selection worked",
      "target",
      `<p>${esc(e.detail)}</p>${
        rows
          ? `<div class="stack tight"><h3>Lower bounds on improvement</h3>${rows}</div>
      <small>Higher bounds are better. Among eligible candidates, rank 1 means no peer did at least as well on every bound and better on one. Remove those leaders to find the next rank. A nomination gives no permission to apply a change.</small>`
          : ""
      }`,
      open(e, "Screen"),
    );
  }
  function partialHint(d) {
    return (
      trace.num(d.successful) +
      " successful · " +
      trace.num(d.failed) +
      " failed · " +
      trace.num(d.expected) +
      " planned"
    );
  }
  function unassessed(pass) {
    const calls = pass.events.filter((e) => e.evidence.stage === "incomplete-comparison");
    if (!calls.length) return "";
    return trace.card(
      "Saved calls without an assessment",
      "activity",
      trace.rows(
        calls.map((e) =>
          trace.item(e, obj(stages, e.evidence.phase, "Comparison"), partialHint(e.evidence)),
        ),
      ) +
        "<small>These calls are included in the total. No verdict is recorded for this comparison. The host may have done additional work without saving it.</small>",
    );
  }
  function checks(pass, full) {
    const { open, num, card } = trace;
    if (!pass.checks.length) return unassessed(pass);
    const stagesSeen = new Set(pass.checks.map((e) => e.evidence.stage));
    const list = Array.from(stagesSeen)
      .map((stage) => {
        const events = pass.checks.filter((e) => e.evidence.stage === stage);
        const d = events[0].evidence;
        const repeat =
          stage === "verification" && pass.inputs.evidence.verification_mode === "repeat";
        const description = repeat
          ? "Reuses shadow cases"
          : stage === "historical"
            ? "Training cases reused"
            : stage === "forward-shadow"
              ? "Before application"
              : stage === "verification"
                ? "After application"
                : "Development cases";
        return `<section class="criteriaBlock">
        <div class="between"><h3>${esc(scope(d))}</h3>${tag(description, repeat ? "orange" : "")}</div>
        <div class="list">${events
          .map((e) => {
            const c = e.evidence;
            return `<button class="checkRow" data-act="event" data-v="${e.seq}">
             <span><b>${esc(title(pass, c))}</b>
             <small>${esc(metricName(pass, c))} · ${esc(cap(c.role))}</small></span>
             <span class="checkValues"><b>${num(c.baseline)} ${ico("arrow")} ${num(c.candidate)}</b><small>${direction(c)}</small></span>
             ${statusTag(c.decision)}${ico("right")}
             <span class="checkExplanation">Effect ${interval(c)} · Minimum ${num(c.threshold)}${full ? " · " + esc(method(c)) : ""}</span>
             ${full ? `<small class="checkExplanation">${esc(paired(c))} · ${trace.count(c.units, "paired unit")}</small>` : ""}
           </button>`;
          })
          .join("")}</div></section>`;
      })
      .join("");
    return (
      card(
        "Paired comparisons",
        "baseline",
        `<p>Each arrow goes from the baseline to the candidate on the <b>same cases</b>. A positive effect favors the candidate. Open a row to check the method and paired outcomes.</p>` +
          list,
        open(pass.inputs, "Criteria", "target"),
      ) + unassessed(pass)
    );
  }
  const accountScope = new Map([
    ["invocation", "Only charges posted for this invocation are included."],
    ["model-receipt", "Provider charges are included in the pass. Count them once."],
    ["legacy-account", "Historical balance excluded. It can include earlier requests."],
    ["unattributed", "No separate debit could be assigned to this request. Check the host ledger."],
    ["interrupted", "Dispatch intent without a saved reply. Call count and cost are unknown."],
    ["pending", "Dispatch recorded. The runtime is waiting for a result."],
    ["unreported", "No reasoning account supplied."],
  ]);
  function accounts(passes) {
    const charges = passes
      .flatMap((pass) => [pass.reflection, pass.proposal])
      .filter((e) => accountScope.has(e?.evidence?.reasoning_usage_scope));
    if (!charges.length) return "";
    return trace.card(
      "Reasoning account",
      "coin",
      trace.rows(
        charges.map((e) =>
          trace.item(
            e,
            scope(e.evidence),
            intelligenceView.nativeNote(e) || accountScope.get(e.evidence.reasoning_usage_scope),
          ),
        ),
      ) +
        "<small>The ledger shows cumulative charges at each step. For memory, compare the highest observed peak. Missing amounts are unknown.</small>",
    );
  }
  function reasoning(pass) {
    const { open, card } = trace;
    const items = [pass.reflection, pass.proposal].filter(Boolean);
    if (!items.length) return "";
    const elements = items
      .map((e) => {
        const d = e.evidence;
        const role =
          d.stage === "reflection"
            ? "Reviewed earlier attempts"
            : d.uses_reflection
              ? "Proposed after reflection"
              : "Proposed changes";
        const provider =
          intelligenceView.nativeNote(e) ||
          (d.model_evidence ? "Provider receipt recorded" : "No provider receipt");
        const result = e.captions?.result;
        return `<div class="stack tight">
        <div class="between"><h3>${esc(d.action_status === "succeeded" ? role : scope(d))}</h3>${open(e, "Step")}</div>
        <p>${esc(result || e.detail)}</p>
        ${result ? "<small>Operator annotation</small>" : ""}
        <small>${esc(provider)} · ${esc(cap(d.action_status || unknown))}</small></div>`;
      })
      .join("");
    return card(
      pass.reflection ? "How the proposal changed" : "Where the alternatives came from",
      "findings",
      elements,
    );
  }
  function path(r, p) {
    const native = r.mode === "native";
    const events = p.events.filter(
      (e) => e.evidence.stage !== "training-scores" && e.evidence.threshold == null,
    );
    const steps = events
      .map((e) => {
        const d = e.evidence;
        const child = native && d.child?.run_root && trace.link(d.child.journal, "Child history");
        const hint =
          d.stage === "incomplete-comparison"
            ? partialHint(d)
            : d.stage === "governance"
              ? "Reviewer · " + cap(d.independent_review || unknown)
              : d.stage === "selection"
                ? d.selected.length
                  ? "Handoff · " +
                    d.selected.map((x) => p.names.get(x) || trace.short(x)).join(", ")
                  : "No handoff recorded"
                : d.stage === "application"
                  ? p.names.get(d.applied_root) || trace.short(d.applied_root)
                  : d.stage === "investigation"
                    ? fmt(d.supported) + " supported"
                    : d.stage === "inputs"
                      ? fmt(d.training) +
                        " training · " +
                        fmt(d.shadow) +
                        " shadow · " +
                        fmt(d.verification) +
                        " verification"
                      : d.stage === "effect"
                        ? d.rollback_root
                          ? "Rollback recorded"
                          : cap(d.verification || "No verification")
                        : d.schema === "librsi.model-use/v1"
                          ? trace.count(d.attempts.length, "provider attempt")
                          : intelligenceView.nativeNote(e) || e.captions?.result || "";
        return `<div class="traceNode">${trace.item(e, e.title, hint)}${child ? `<div class="traceLink">${child}</div>` : ""}</div>`;
      })
      .join("");
    return trace.card(
      "How the pass unfolded",
      "activity",
      `<small>Recorded stages in logical order. A completed child only establishes its own work. Charges can overlap.</small><div>${steps}</div>`,
    );
  }
  function intro(p, r) {
    const root = p.inputs.evidence;
    const ended = p.end?.evidence.decision;
    const owner = r.mode === "native";
    const previous =
      owner && root.predecessor_input && trace.link(root.predecessor, "Previous pass");
    const caption = p.inputs.captions?.input;
    const summary = [
      root.feedback_count != null ? trace.count(root.feedback_count, "feedback record") : "",
      root.history_count ? trace.count(root.history_count, "prior attempt") : "",
      root.guardrails ? trace.count(root.guardrails, "guardrail") : "",
      root.activation_requested ? "Application requested" : "Evaluation only",
      root.measurement_binding === "stage-v1" ? "Measurement receipts identify the stage" : "",
    ]
      .filter(Boolean)
      .join(" · ");
    return `<div class="between passTitle">
      <div class="stack tight"><h2>${esc(caption || (root.sequence ? "Learning pass " + root.sequence : "Learning pass"))}</h2>
      <small>${esc(summary)}</small></div><div class="actions">${previous || ""}${ended ? statusTag(ended.reason) : ""}</div></div>`;
  }
  function read(r) {
    const passes = groups(r);
    const latest = passes.at(-1);
    if (!latest) return null;
    const { fact, num } = trace;
    const final = latest.end?.evidence.decision;
    const inputs = latest.inputs.evidence;
    const after = latest.checks.findLast(
      (e) =>
        e.evidence.role === "objective" &&
        e.evidence.metric_index === 1 &&
        ["verification", "forward-shadow"].includes(e.evidence.stage),
    );
    const d = after?.evidence;
    const objective = d
      ? fact(
          metricName(latest, d),
          num(d.baseline) + " → " + num(d.candidate),
          scope(d) + " · " + direction(d),
        )
      : fact(
          "Minimum effect",
          num(inputs.min_effect),
          inputs.direction === "decrease" ? "Lower is better" : "Higher is better",
        );
    const cost =
      r.mode === "native"
        ? r.usage.adapter_calls == null
          ? fact("Training records", num(final?.training_measurements), "Saved measurements")
          : fact(
              "Adapter calls",
              num(r.usage.adapter_calls),
              final?.adapter_failures
                ? trace.count(final.adapter_failures, "failure") + " included"
                : "Saved measurements",
            )
        : fact(
            "Workload commits",
            num(r.usage.sqlite_commits),
            fmt(r.usage.evaluations) + " evaluations",
          );
    const prefix = passes.length > 1 ? "Pass " + passes.length + " · " : "";
    const reasons = final
      ? fact(
          prefix + "Reasoning calls",
          num(final.reasoning_calls),
          final.model_receipts || final.intelligence_receipts
            ? trace.count(final.provider_attempts, "provider attempt")
            : latest.events.some((e) => e.evidence.intelligence_incomplete)
              ? "Consultation incomplete"
              : "No provider receipts",
        )
      : fact(
          prefix + "Reasoning steps",
          fmt(latest.events.filter((e) => e.evidence.action_status).length),
          "Visible in this pass",
        );
    const passInfo = fact(
      prefix + "Proposals",
      num(latest.proposal?.evidence.candidate_roots?.length),
      final ? trace.count(final.training_measurements, "training record") : "In this pass",
    );
    const checked = latest.events.some(
      ({ evidence: d }) =>
        d.stage === "verification" ||
        (d.stage === "incomplete-comparison" && d.phase === "verification"),
    );
    const caution = [
      final?.unknown_charges
        ? latest.events.some((e) =>
            ["unattributed", "interrupted", "pending", "legacy-account"].includes(
              e.evidence?.reasoning_usage_scope,
            ),
          )
          ? "A reasoning charge is uncertain. Check the host ledger before retrying."
          : "A provider charge is uncertain. Read Costs & models before retrying."
        : "",
      final?.rolled_back ? "The earlier strategy was restored after application." : "",
      final?.reason === "activation-disabled"
        ? "Verification was not requested."
        : final?.planned_repeated_cases && !checked && !final.verification
          ? "No verification measurements are recorded."
          : inputs.measurement_binding === "legacy"
            ? "Older receipts omit the stage. Matching scores on repeated cases cannot establish separate calls."
            : final?.planned_repeated_cases > final?.repeated_cases
              ? "Of " +
                trace.count(final.planned_repeated_cases, "planned shadow case") +
                ", " +
                num(final.repeated_cases) +
                " had a successful baseline and candidate in both panels."
              : final?.verification && final.repeated_cases
                ? "Verification repeated " +
                  trace.count(final.repeated_cases, "shadow case") +
                  ". This is one panel of evidence."
                : "",
      r.mode === "native" ? "The record cannot establish what is running now." : "",
    ]
      .filter(Boolean)
      .join(" ");
    const overview = passes
      .map(
        (p) => `<section class="stack loose">
      ${intro(p, r)}
      <div class="traceSplit">
        <div class="stack loose">${reasoning(p)}${scores(p)}${investigation(p)}${ranking(p)}${checks(p, false)}
        ${p.end ? trace.card(p.end.title, "shield", `<p>${esc(p.end.detail)}</p>`, trace.open(p.end)) : ""}</div>
        <div class="stack loose">${path(r, p)}
        ${
          p === latest
            ? trace.card(
                "Record of the change",
                "shield",
                dl(
                  [
                    ["Starting strategy", trace.short(inputs.baseline_root)],
                    [
                      "Independent review",
                      p.governance?.evidence.independent_review ??
                        final?.independent_review ??
                        unknown,
                    ],
                    [
                      "Host approval",
                      p.governance?.evidence.approval_root
                        ? "Recorded · " + trace.short(p.governance.evidence.approval_root)
                        : "No record in view",
                    ],
                    [
                      "Applied",
                      p.events.some((e) => e.evidence?.applied_root)
                        ? "Recorded"
                        : "No record in view",
                    ],
                    ["Verification", final?.verification ?? unknown],
                    ["Restoration", final?.rolled_back ? "Recorded" : "No record in view"],
                    ["At pass end", final?.after_root ? trace.short(final.after_root) : unknown],
                  ],
                  "compact",
                ),
              )
            : ""
        }</div>
      </div></section>`,
      )
      .join("");
    const measure = passes
      .map(
        (p) => `<section class="stack loose">${intro(p, r)}
      <div class="traceSplit"><div class="stack loose">${checks(p, true) || "<p>No paired checks at this step.</p>"}</div>${scores(p) || "<p>No training scores at this step.</p>"}</div>
    </section>`,
      )
      .join("");
    return {
      facts: objective + passInfo + reasons + cost,
      caution,
      measure,
      overview,
      cost: accounts(passes) + passes.map(unassessed).join(""),
    };
  }
  return { read, details };
})();
