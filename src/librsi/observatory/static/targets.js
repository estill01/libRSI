/* A selector chooses how to search. The target has its own outcome and governor. */
"use strict";

const targetView = (() => {
  const count = (n, word) => trace.count(n, word);
  const n = (value) => trace.num(value);
  const show = (value) => (value == null ? "Unmeasured" : n(value));
  const interval = (d) => show(d?.lower) + " to " + show(d?.upper);
  const passed = (ok) =>
    ok == null
      ? tag("No decision")
      : ok
        ? tag("Passed", "green", "check")
        : tag("Failed", "orange");
  function issueText(check) {
    const text = [];
    if (check.violated_metrics)
      text.push(count(check.violated_metrics, "metric") + " with rule violations");
    if (check.failed_metrics)
      text.push(trace.count(check.failed_metrics, "missed threshold", "missed thresholds"));
    if (check.request_mix?.failed_metrics)
      text.push(count(check.request_mix.failed_metrics, "failed frequency check"));
    const first = check.criteria.find((x) => !x.passed || x.weighted?.passed === false);
    const block =
      first &&
      (first.priority === 1 ? "The primary objective" : "Protected objective " + first.priority);
    if (first && !first.passed)
      return (
        block +
        " required a gain of " +
        n(first.threshold) +
        " at the lower bound. The recorded bound was " +
        n(first.lower) +
        "."
      );
    if (first && first.weighted?.passed === false)
      return (
        block +
        " gained " +
        n(first.mean) +
        " per group but scored " +
        n(first.weighted.gain) +
        " per request. The required gain per request was " +
        n(first.weighted.threshold) +
        "."
      );
    if (check.violated_metrics)
      return (
        "The candidate violated a hard rule on " + count(check.violated_metrics, "metric") + "."
      );
    return text.length ? text.join(" · ") + "." : "The panel failed.";
  }
  function criterion(c) {
    const kind = c.priority === 1 ? "Primary objective" : "Protected objective " + c.priority;
    const arrow = c.direction === "min" ? "Lower is better" : "Higher is better";
    const w = c.weighted;
    return `<section class="stack tight criteriaBlock">
        <div class="between"><h3>${kind} · ${arrow}</h3>${passed(c.passed)}</div>
        ${dl(
          [
            ["Group averages", n(c.baseline) + " → " + n(c.candidate)],
            ["Mean gain · bounds", n(c.mean) + " · " + interval(c)],
            ["Required lower bound", n(c.threshold)],
            [
              "Paired groups",
              count(c.wins, "win") +
                " · " +
                count(c.ties, "tie") +
                " · " +
                trace.count(c.losses, "loss", "losses"),
            ],
            ["Interval", cap(c.method) + " · α " + n(c.alpha)],
          ],
          "compact",
        )}
        ${c.exact_lower ? "<small>The decision used the exact lower bound before rounding.</small>" : ""}
        ${
          w
            ? `<div class="between"><h4>Per request</h4>${passed(w.passed)}</div>
        ${dl(
          [
            ["Weighted averages", n(w.baseline) + " → " + n(w.candidate)],
            ["Weighted gain", n(w.gain) + " · minimum " + n(w.threshold)],
          ],
          "compact",
        )}`
            : ""
        }
      </section>`;
  }
  function panel(e) {
    const d = e.evidence;
    return trace.card(
      cap(e.state) + " · " + (d.accepted ? "passed" : "failed"),
      "shield",
      (d.accepted
        ? ""
        : `<p class="attention">${esc(trace.count(d.failed_metrics, "missed threshold", "missed thresholds"))} · ${esc(trace.count(d.violated_metrics, "metric with rule violations", "metrics with rule violations"))}${d.request_mix ? " · " + esc(count(d.request_mix.failed_metrics, "failed frequency check")) : ""}</p>`) +
        `<small>${count(d.groups, "independent group")} · Positive gain favors the candidate.</small>` +
        (d.request_mix
          ? `<p>${count(d.request_mix.requests, "request")} across ${count(d.request_mix.distinct, "distinct case")}. Repeating a case changes the average per request. It adds no independent evidence.</p>`
          : "") +
        d.criteria.map(criterion).join("") +
        (d.omitted
          ? `<small>${count(d.omitted, "more objective")} counted in the full decision.</small>`
          : ""),
      trace.open(e, "Original comparison"),
    );
  }
  function forecast(f) {
    if (!f) return "";
    if (f.source === "transfer")
      return sub(
        "Prior knowledge",
        f.consolidated
          ? "The proposal used a consolidated source."
          : "The proposal drew on a previous discovery.",
      );
    return `<section class="stack"><h3>Forecast before this proposal</h3>
    ${dl(
      [
        ["Earlier observations", n(f.observations)],
        ["Prior weight", n(f.prior_weight)],
        ["Expected reward", n(f.expected_gain)],
        ["Positive reward probability", n(f.success_probability)],
        ["Uncertainty", n(f.uncertainty)],
        ["Information gain", n(f.information_gain)],
        ["Search index", n(f.index)],
        ["Local fitted method ready", trace.state(f.model_ready)],
      ],
      "compact",
    )}
    <small>The portfolio uses earlier rewards, a bounded contribution from history and room to explore. This estimate concerns development reward. A local fit flag alone says nothing about language model usage.</small></section>`;
  }
  function detail(e) {
    const d = e.evidence;
    if (d.forecast) return forecast(d.forecast);
    if (d.criteria) return d.criteria.map(criterion).join("");
    if (d.stage === "selector-level")
      return dl(
        [
          ["Training tasks", d.training],
          ["Candidates", d.candidates],
          ["Held-out tasks", show(d.held_out)],
          ["Child selected", trace.state(d.child_selected)],
          ["Deeper stop", trace.state(d.nested_stop)],
          ["Effect", show(d.gain)],
          ["Lower bound", show(d.lower)],
          ["Upper bound", show(d.upper)],
          ["Selected", trace.state(d.accepted)],
        ],
        "compact",
      );
    if (d.stage === "selector-control") return control(d);
    return "";
  }
  function proposals(trials, d) {
    if (!trials.length) return "";
    const selected = trials.find((e) => e.evidence.candidate_root === d?.candidate_root);
    return trace.card(
      "What the search tried",
      "target",
      `<small>The recorded development reward guides search. Open a proposal to inspect its forecast. Qualification uses a separate comparison.</small>` +
        trace.table(
          "proposals",
          trials,
          (e) => {
            const x = e.evidence,
              f = x.forecast;
            const who = e.captions?.candidate || e.title;
            const reason =
              f?.source === "portfolio"
                ? " · expected " + n(f.expected_gain)
                : f?.source === "transfer"
                  ? " · prior discovery"
                  : "";
            return trace.item(
              e,
              who + " · " + cap(x.strategy),
              "Reward " + n(x.reward) + reason,
              x.candidate_root === d?.candidate_root ? tag("Finalist", "violet") : "",
            );
          },
          trace.rows,
          selected,
        ) +
        (d?.search_stop ? `<small>Search stop · ${esc(cap(d.search_stop))}</small>` : ""),
    );
  }
  function control(c) {
    return trace.line(
      c.name === "unchanged" ? "Leave the target unchanged" : cap(c.name),
      "Gain in development " +
        show(c.development_gain) +
        " · qualification lower bound " +
        show(c.qualification_lower) +
        " · confirmation lower bound " +
        show(c.confirmation_lower),
    );
  }
  function before(e) {
    if (!e) return "";
    const q = e.evidence;
    return trace.card(
      "Before spending",
      "clock",
      `<p>${q.ready ? "The estimate allowed a comparison." : "The host held the comparison."} ${q.comparable === false ? "The current search differs from the assumed future workload." : ""}</p>` +
        dl(
          [
            ["Expected searches", show(q.forecast_searches)],
            ["Funded", show(q.funded_searches)],
            ["Credited", show(q.credited_searches)],
            [
              "Earliest possible repayment",
              q.first_possible == null
                ? "Unknown"
                : trace.count(q.first_possible, "search", "searches"),
            ],
            ["Evaluation allowance", show(q.quote_evaluations)],
            ["Setup cost", show(q.setup_cost)],
          ],
          "compact",
        ) +
        (q.blockers?.length
          ? list(
              q.blockers.map((x) =>
                x.startsWith("quote-not-repaid/")
                  ? "Estimated benefit falls short against " + cap(x.split("/")[1])
                  : cap(x),
              ),
            )
          : "") +
        (q.alternatives?.length
          ? `<details><summary>Estimated net by alternative</summary>${dl(
              q.alternatives.map((c) => [cap(c.name), show(c.funded_net)]),
              "compact",
            )}${q.truncated ? "<small>Abbreviated comparison.</small>" : ""}</details>`
          : ""),
      trace.open(e),
    );
  }
  function selection(e, s, steps) {
    if (!e && !steps.length && !s?.requested) return "";
    let section = "";
    if (s) {
      section +=
        `<div class="stack tight"><h3>${esc(e?.title || "Selector study")}</h3>
        <p>${esc(e?.detail || "The host recorded a comparison of search methods.")}</p></div>` +
        dl(
          [
            ["Source", cap(s.source)],
            s.history_records != null && ["Prior studies", n(s.history_records)],
            ["Search depth", trace.state(s.depth)],
            ["Changed policy", trace.state(s.selected_changed)],
            s.stop_reason !== "unknown" && ["Reason", cap(s.stop_reason)],
            s.usage && ["Within the total", count(s.usage.evaluations, "evaluation")],
          ],
          "compact",
        );
    }
    if (steps.length) section += trace.rows(steps.map((x) => trace.item(x, x.title, x.detail)));
    if (s?.controls?.length)
      section += `<h3>Did the finalist beat simpler alternatives?</h3>
        <small>Positive values favor the finalist. Qualification and confirmation use the lower bounds. A zero means a tie at that value.</small>
        ${trace.rows(s.controls.map(control))}
        ${s.controls_truncated ? "<small>Only the first eight controls and the unchanged target are shown.</small>" : ""}`;
    if (s?.confirmation || s?.qualification)
      section += dl(
        [
          [
            "Qualification vs incumbent",
            s.qualification ? interval(s.qualification) : "Unmeasured",
          ],
          ["Confirmation vs incumbent", s.confirmation ? interval(s.confirmation) : "Unmeasured"],
          ["Minimum gain", show(s.minimum_gain)],
        ],
        "compact",
      );
    return trace.card("How the search method was chosen", "layers", section, trace.open(e));
  }
  function prices(s) {
    if (!s?.requested) return "";
    const f = s.forecast,
      p = s.repayment;
    return trace.card(
      "Was recursion worth the work?",
      "chart",
      dl(
        [
          f && ["Forecast net", show(f.expected_net)],
          ["Study cost", show(s.effort_cost)],
          p && ["Protected lower gain", show(p.gain_lower)],
          p && ["Assumed benefit", show(p.benefit)],
          p && ["Effort", show(p.effort)],
          ["Estimated net after checks", show(p?.net)],
        ],
        "compact",
      ) +
        `<small>${p ? "The estimate assumes future reuse in comparable searches." : "There is no supported repayment estimate from the completed comparisons."} These are utility units. Actual future value is unknown.</small>`,
    );
  }

  function governed(d) {
    if (!d?.learning_journal || !d.native_root) return "";
    return `<p>The host used a separate AdaptiveLoop pass to check the finalists. The parent investigation decides which target configuration to serve.</p>
      ${applicationCopy ? "<p>The companion pass remains in the original workspace.</p>" : `<div class="actions">${go(urlFor(d.learning_journal) + "?result=" + d.native_root, "Inspect matching AdaptiveLoop pass", "arrow", "link")}</div>`}
      <small>Requires the companion journal and an exact result match. Its adapter calls are part of this investigation.</small>`;
  }
  function read(r) {
    const steps = r.events;
    const e = steps.at(-1);
    const data = e.evidence;
    const d = data.decision;
    const plan = steps[0].evidence;
    const summary = steps.find((e) => e.evidence.stage === "selector");
    const s = summary?.evidence || d?.recursion;
    const quote = steps.find((e) => e.evidence.stage === "selector-preflight");
    const visits = steps.filter((e) => e.state === "selector" && e !== summary && e !== quote);
    const trials = steps.filter((e) => e.state === "development");
    const panels = steps.filter((e) => e.evidence.criteria);
    const last = panels.at(-1)?.evidence;
    const primary = last?.criteria[0];
    const confirmed = r.outcome && d;
    const outcome = confirmed ? (d.adopted ? "Adopted" : r.outcome.active) : "Unconfirmed";
    const reasons = [];
    if (data.pending_invoice)
      reasons.push("An evaluation remains unsettled. Check with the host before retrying.");

    if (d?.repeated_cases)
      reasons.push("Verification reused " + count(d.repeated_cases, "case") + ".");
    if (confirmed)
      reasons.push("This record ends at completion. Current serving state requires a fresh check.");
    const facts = [
      primary
        ? trace.fact(
            "Primary objective",
            n(primary.baseline) + " → " + n(primary.candidate),
            cap(panels.at(-1).state) +
              " · " +
              (primary.direction === "min" ? "Lower" : "Higher") +
              " is better",
          )
        : trace.fact(
            "Objectives",
            n(plan.objective_count),
            count(plan.constraint_count, "constraint"),
          ),
      trace.fact("Target", outcome, confirmed ? cap(d.reason) : "No final decision in view"),
      plan.recursive
        ? trace.fact(
            "Selector",
            s?.selected_changed == null
              ? "Unconfirmed"
              : s.selected_changed
                ? "Changed"
                : "Retained",
            s?.usage
              ? count(s.usage.evaluations, "evaluation") + " within total"
              : "Separate method decision",
          )
        : trace.fact(
            "Proposals",
            n(trials.length),
            d?.search_stop ? cap(d.search_stop) : "Visible at this step",
          ),
      trace.fact(
        "Total evaluations",
        n(r.usage?.evaluations),
        d ? count(d.measurements, "saved measurement") : "Use the host ledger",
      ),
    ].join("");
    const authority = trace.card(
      "Who could change the target?",
      "shield",
      `<p>${plan.automatic_if_qualified ? "The host permitted automatic adoption under its policy. A qualified proposal alone does not establish adoption." : "The host reserved the adoption decision. A qualified proposal remains a recommendation."}</p>` +
        dl(
          [
            plan.component && ["Component", cap(plan.component)],
            ["Baseline", trace.short(plan.baseline_root)],
            d?.candidate_root && ["Finalist", trace.short(d.candidate_root)],
            d?.after_root && ["At completion", trace.short(d.after_root)],
            ["Qualification", trace.state(d?.qualification)],
            ["Adoption", trace.state(d?.adopted)],
            d?.rolled_back != null && ["Rollback in pass", trace.state(d.rolled_back)],
            d?.repeated_cases != null && ["Repeated verification cases", n(d.repeated_cases)],
          ],
          "compact",
        ) +
        governed(d),
      trace.open(steps[0]),
    );
    const checks = panels.map(panel).join("");
    const stats = trace.card(
      "Count the work once",
      "clock",
      dl(
        [
          ["Investigation", trace.meters(r.usage)],
          s?.usage && ["Includes selector", trace.meters(s.usage)],
          ["Stored measurement rows", n(d?.measurements)],
        ],
        "compact",
      ) +
        `<p>One evaluation can cover a group of measurements. A deeper level is included in its parent. Never sum the nested levels, measured rows or adapter calls into the total.</p>`,
    );
    const learn = confirmed
      ? trace.card(
          "What was recorded",
          "layers",
          dl(
            [
              ["Experiments", n(d.experiments)],
              ["Rejected proposals", n(data.rejected)],
              ["Discovery references", n(data.discoveries)],
              ["Transfer considered", trace.state(data.transfer_considered)],
              ["Open uncertainties", n(data.uncertainties)],
            ],
            "compact",
          ) +
            `<small>A discovery reference can preserve a prior source or a negative result. It confers no authority to apply it elsewhere.</small>`,
          trace.open(e, "Decision"),
        )
      : "";
    const search = proposals(trials, d);
    const choice = selection(summary, s, visits);
    const caseLabel = s?.controls?.find((x) => x.development_gain === 0 && x.name !== "unchanged");
    const controlTie = caseLabel && s.stop_reason === "direct-control";
    const result = controlTie
      ? "The selector tied " +
        cap(caseLabel.name) +
        " search on development. The host kept the original search policy."
      : last && !last.accepted
        ? issueText(last)
        : null;
    const title =
      confirmed &&
      obj(
        {
          verified: "The host adopted a verified change",
          qualified: "Candidate qualified · recommendation only",
          "validation-rejected": "Validation blocked the candidate",
          rejected: "The candidate failed qualification",
          "unvalidated-alternate": "The alternate lacked validation",
          "impact-hold": "A separate impact check blocked the candidate",
          "no-eligible-proposal": "No proposal was eligible",
        },
        d.reason,
        null,
      );
    return {
      subheading:
        "RSI.improve · " +
        (plan.recursive
          ? "Compare search methods, then test changes to the target."
          : "Search for a change within the host’s limits.") +
        (plan.component ? " Improving " + cap(plan.component) + "." : ""),
      explanation: result,
      headline: title || (data.pending_invoice ? "An evaluation is unsettled" : null),
      facts,
      caution: reasons.filter(Boolean).join(" "),
      main: choice + checks + search + (choice || checks || search ? "" : stats),
      side: authority + prices(s) + before(quote) + learn,
      showFacts: false,
      measure: `<div class="traceSplit"><div class="stack loose">${checks || "<p>No target comparison in view.</p>"}${search}</div><div class="stack loose">${stats}${authority}</div></div>`,
      cost: stats + prices(s) + before(quote),
    };
  }
  return { read, detail };
})();
