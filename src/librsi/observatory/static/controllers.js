/* Read the host's committed controller. No evaluation or policy ranking here. */
"use strict";
const controllerView = (() => {
  const origins = {
    supplied: "Supplied by host",
    preparation: "Prepared before search",
    proposal: "Registered proposal hook",
    search: "Native search",
  };
  const bases = {
    assumed: "Host assumption",
    development: "Development evidence",
    matched_development: "Matched development probes",
    information: "Information estimate",
  };
  const direction = (d) =>
    obj({ maximize: "Higher is better", minimize: "Lower is better" }, d, "Direction unknown");
  const stage = (k) =>
    obj(
      {
        search: "Development",
        audit: "Closing audit",
        adoption: "Adoption check",
        acquisition: "Information request",
        preparation: "Candidate preparation",
      },
      k,
      cap(k),
    );
  const recommendation = (d) =>
    d.recommendation_round != null ? "Round " + d.recommendation_round : "None recorded";
  const gate = (v) => (v == null ? "No recorded check" : cap(v));
  const audit = (d) =>
    !d.audit_for_recommendation
      ? "No linked audit"
      : d.audit_supported
        ? "Target supported"
        : "Target unsupported";
  function selection(d, e, simulated = false) {
    const { num, signed, open, state, card, line, rows } = trace;
    const s = d.selected;
    if (!s) return "";
    const cost = (v) =>
      Number.isFinite(v) ? money(v) + (simulated ? " simulated" : " quoted") : "No quote recorded";
    const action = (option, selected) =>
      line(
        cap(option.kind),
        "Expected gain " + signed(option.expected_gain) + " · " + cost(option.quoted_dollars),
        selected
          ? tag(s.pending ? "Pending" : s.diagnostic ? "Diagnostic" : "Selected", "violet")
          : tag("Alternative"),
      );
    const menu = [action(s, true), ...(d.alternatives || []).map((a) => action(a, false))];
    let reason = "No menu recorded for this choice.";
    if (d.eligible_count != null)
      reason =
        "Showing " +
        menu.length +
        " of " +
        num(d.eligible_count) +
        " options eligible at selection. Permission can change.";
    const tip = s.pending
      ? "A selection can still be awaiting work."
      : s.diagnostic
        ? "A probe informs the next choice. It cannot qualify a change."
        : "Independent checks decide whether the change qualifies.";
    return card(
      "Choice at round " + s.round,
      "target",
      `<p>${esc(reason)} ${esc(tip)}</p>${rows(menu)}
        <div class="line">${dl(
          [
            ["Source", obj(origins, s.origin, "Not recorded")],
            ["Change level", state(s.level, "Not recorded")],
            ["Prediction based on", obj(bases, s.basis, "Not recorded")],
            ["Ordering advice", state(s.advice, "None recorded")],
          ],
          "compact",
        )}</div>
        <small>Predictions and quotes refer to the selection. Check actual results and charges separately.</small>`,
      open(e, "Evidence"),
    );
  }
  function roundDetail(x, label, flags, badge, r, audits) {
    const { num, signed, meters, state, open } = trace;
    const linked = x.receipt_steps;
    const links = [
      ["acquisition", "Inquiry"],
      ["baseline", "Baseline arm"],
      ["challenger", "Challenger arm"],
      ["search", linked.baseline ? "Joined result" : "Development"],
      ["confirmation", "Confirmation"],
      ["verification", "Verification"],
    ]
      .map(([key, name]) => (linked[key] ? open(r.events[linked[key] - 1], name) : ""))
      .join("");
    const closing = audits.map((a) => open(r.events[a.step - 1], "Closing audit")).join("");
    const m = x.development;
    const compare = m
      ? num(m.baseline) + " → " + num(m.candidate) + " · " + direction(m.direction)
      : x.learning_withheld
        ? "Withheld from learning"
        : "No public comparison";
    const inputs = [
      x.origin ? obj(origins, x.origin, "Unknown origin") : "",
      x.level ? cap(x.level) : "",
      x.eligible_count != null ? trace.count(x.eligible_count, "eligible method") : "",
    ]
      .filter(Boolean)
      .join(" · ");
    return `<details class="roundItem" data-round="${x.round}">
      <summary><span class="between"><b>${esc(label)}</b>${badge}</span>
        <small>${esc(flags)}</small>
        <span class="roundAction">${ico("layers")}Inspect choice &amp; charges</span></summary>
      <div class="stack tight">
      ${dl(
        [
          ["Choice", inputs || null],
          ["Prediction based on", x.basis ? obj(bases, x.basis, "Unknown") : null],
          ["Expected gain", x.expected_gain != null ? signed(x.expected_gain) : null],
          ["Development", compare],
          [
            "Target at both gates",
            x.diagnostic
              ? "Probe only"
              : !x.confirmation || !x.verification
                ? "Incomplete"
                : state(x.target_met),
          ],
          ["Quoted", x.quoted_dollars != null ? money(x.quoted_dollars) : null],
          ["Linked charges", meters(x.charges, "No settled meters")],
        ],
        "compact",
      )}
      <div class="actions">${links}${closing}</div>
      ${linked.baseline ? "<small>Two arms ran separately. The join carries no extra charge. Use the concurrent peak for memory.</small>" : ""}
      ${closing ? "<small>The closing audit has its own receipt. It is excluded from this round’s charges.</small>" : ""}
      </div>
     </details>`;
  }
  function history(d, e, r = null) {
    const { card, line, rows, signed, open, num } = trace;
    const all =
      r && e.round_history?.schema === "librsi.session-rounds/v1" ? e.round_history : null;
    const records = all?.rows ?? d.history ?? [];
    const audits = new Map();
    for (const a of all?.audits || []) {
      if (!audits.has(a.round)) audits.set(a.round, []);
      audits.get(a.round).push(a);
    }
    if (!records.length)
      return card(
        "Experiment history",
        "chart",
        "<p>No completed rounds in this checkpoint. Review the recorded action receipts for any work already dispatched.</p>",
        open(e),
      );
    return card(
      "What the controller learned",
      "chart",
      `<p>The primary development gain guides search. A positive gain favors the candidate. Separate confirmation and verification gates protect the decision.</p>
      ${trace.table(
        "round",
        records,
        (x) => {
          const flags = [
            x.learning_withheld
              ? "Comparison withheld from learning"
              : "Development gain " + signed(x.development_gain),
            x.development_feasible === false ? "Failed feasibility" : "",
            x.advice ? "Advice from " + cap(x.advice) : "",
            x.diagnostic ? "Development only" : "Confirmation · " + gate(x.confirmation),
            x.diagnostic ? "" : "Verification · " + gate(x.verification),
          ];
          const badge = x.diagnostic
            ? tag("Probe")
            : x.round === d.recommendation_round
              ? tag("Recommended", "green")
              : x.qualified
                ? tag("Qualified", "violet")
                : tag("Unqualified", "orange");
          const label = "Round " + num(x.round) + " · " + cap(x.kind);
          const note = flags.filter(Boolean).join(" · ");
          return all
            ? roundDetail(x, label, note, badge, r, audits.get(x.round) || [])
            : line(label, note, badge);
        },
        rows,
        records.find((x) => x.round === d.recommendation_round),
      )}
      ${all ? "<small>Linked charges are included in the account. Preparation, closing audits and work outside completed rounds are separate. Protected scores stay private.</small>" : ""}
      <small>${records.length === d.rounds ? (records.length > 8 ? "All completed rounds available by range." : "All completed rounds shown.") : "Showing " + num(records.length) + " of " + num(d.rounds) + " rounds including any recommendation."} Recorded advice can affect order. The journal alone cannot establish whether it helped or whether memory was updated.</small>`,
      open(e, "Record"),
    );
  }
  function evidence(d, e) {
    const { card, num, signed, open } = trace;
    const x = d.development;
    const note = x
      ? `<div class="traceSplitMetrics">
      ${trace.fact("Baseline", num(x.baseline))}${trace.fact("Candidate", num(x.candidate))}
      ${trace.fact("Gain", signed(x.gain), direction(x.direction))}</div>
      <small>${esc(trace.state(x.feasible))} · Feasible on development. Raw cases and protected measurements remain with the host.</small>`
      : "<p>No primary development comparison is available. A missing score cannot establish an effect.</p>";
    return card("Last development comparison", "baseline", note, open(e, "Inspect"));
  }
  function gates(d, e) {
    const { card, open, state } = trace;
    const winner = d.history?.find((x) => x.round === d.recommendation_round);
    const reminder =
      d.application === "rolled_back"
        ? "The applied change was withdrawn."
        : d.audit_for_recommendation && !d.audit_supported
          ? "The closing check does not support the recommended change."
          : "Recommendation, application and current use require separate evidence.";
    return card(
      "Independent checks",
      "shield",
      dl(
        [
          ["Recommendation", recommendation(d)],
          ["Confirmation", gate(winner?.confirmation)],
          ["Verification", gate(winner?.verification)],
          ["Target reached", winner ? state(d.target_met) : "No recommendation"],
          ["Closing audit", audit(d)],
          ["Publication", state(d.publication)],
          ["Application", state(d.application)],
          ["Follow-up checks", state(d.monitoring_checks)],
          d.monitoring_checks && ["Latest target", state(d.latest_monitor_met)],
          ["Saved active", state(d.saved_active)],
        ],
        "compact",
      ) + `<small>${esc(reminder)} Always confirm current state with the host.</small>`,
      open(e, "Source"),
    );
  }
  function next(d) {
    const { card, num, signed, state, meters, rows, line } = trace;
    const forecast = d.forecast,
      review = d.scope;
    const extra = d.estimates || [];
    if (!forecast && !review && !extra.length) return "";
    const reasoning =
      forecast?.reason === "no_spend"
        ? "The controller considered no further spend."
        : forecast?.reason === "sparse"
          ? "Too little comparable evidence to forecast."
          : "This outlook concerns further work.";
    return card(
      "Should search continue?",
      "findings",
      `<p>${esc(reasoning)} These figures describe the saved decision. No new work is authorized here.</p>
      ${dl(
        [
          ["Stop or pause reason", state(d.reason)],
          ["Forecast", state(forecast?.status, "Not recorded")],
          forecast?.reason && ["Basis", cap(forecast.reason)],
          forecast?.gain != null && ["Further gain", signed(forecast.gain)],
          (forecast?.lower != null || forecast?.upper != null) && [
            "Gain interval",
            num(forecast.lower) + " to " + num(forecast.upper),
          ],
          forecast?.probability != null && ["Probability", num(forecast.probability)],
          review && ["Scope review", state(review.level) + " · " + state(review.status)],
          review?.quoted && ["Proposed cost", meters(review.quoted)],
          review?.closing_reserve && ["Reserved to close", meters(review.closing_reserve)],
        ],
        "compact",
      )}
      ${
        extra.length
          ? `<details><summary>Estimates · ${num(extra.length)} of ${num(d.estimated_options)}</summary>
        ${rows(extra.map((x, i) => line("Option " + (i + 1) + " · " + (x.funded ? "Funded" : "Unfunded"), "Cost " + money(x.cost) + " · Gain " + signed(x.expected_gain) + " · Net " + signed(x.net) + " · Benefit " + num(x.benefit) + " · Probability " + num(x.probability))))}
        <small>These options can differ from the earlier eligible set.</small></details>`
          : ""
      }`,
    );
  }
  function bill(d, e) {
    const { card, line, rows, meters, num } = trace;
    const invoice = d.invoice;
    const parts = Object.entries(invoice.by_stage);
    return card(
      "How the work was charged",
      "coin",
      `
      ${dl(
        [
          ["Settled usage", meters(invoice.spent, "No meters recorded")],
          d.first_hit_round != null && [
            "At first target hit · round " + num(d.first_hit_round),
            meters(d.first_hit_usage),
          ],
          ["Outstanding actions", num(invoice.pending)],
          ["Failed actions", num(invoice.failed)],
          ["Still reserved", meters(e.evidence.reserved)],
          ["Available at checkpoint", meters(e.evidence.available)],
        ],
        "compact",
      )}
      ${parts.length ? `<h3>Included in usage</h3>${rows(parts.map(([k, v]) => line(stage(k), meters(v))))}` : ""}
      <small>First-hit and stage usage are included. Memory is a peak. Dollar amounts use the host’s accounting rules. Confirm any invoice with the host.</small>`,
      invoice.complete ? tag("Settled", "green") : tag("Incomplete", "orange"),
    );
  }
  function receipts(r) {
    const { open, card, item, meters, rows } = trace;
    const list = r.events.filter((e) => e.evidence?.maximum);
    return card(
      "Action receipts",
      "activity",
      `<p>Latest saved receipt per action in reservation order. An unsettled dispatch can still cost resources.</p>
    ${rows(
      list.map((e) => {
        const x = e.evidence;
        const cost = x.actual == null ? "Awaiting charge" : meters(x.actual, "No meters recorded");
        const hold = x.overrun ? tag("Overrun", "orange") : "";
        return item(e, e.title, cost + " · Maximum " + meters(x.maximum), hold);
      }),
    )}
    ${list.length ? "" : "<small>No action receipts in this view.</small>"}`,
    );
  }
  function research(d, e) {
    const p = d.research_policy;
    if (!p) return "";
    const { card, open, state, rows, line, num, count } = trace;
    const support = p.estimate;
    const finding =
      p.status === "unavailable"
        ? "The pinned revision was unavailable. The default was retained. The record does not establish why the revision was unavailable."
        : p.status === "abstained"
          ? (p.reason === "insufficient_overlap"
              ? "Too little matching history."
              : "No positive evidence for a switch.") + " The default was retained."
          : p.changed == null
            ? "The policy advised this selection. The earlier record has no saved fallback."
            : p.changed
              ? "The policy changed the default choice within the funded menu."
              : "The policy agreed with the default choice.";
    const history = support
      ? `<div class="traceSplitMetrics">${trace.fact("Evidence groups", num(support.support), count(support.families, "family", "families"))}${trace.fact("Past attempts", num(support.attempts), num(support.missing) + " missing · " + num(support.failures) + " failed")}${trace.fact("Policy score", num(support.score), cap(p.reason))}</div>
    <details><summary>How much support was available?</summary>${dl(
      [
        ["Historical estimate", support.estimate],
        ["Uncertainty", support.uncertainty],
        ["Past development cost", support.historical_cost],
      ],
      "compact",
    )}
    <small>Related observations are grouped. Missing feedback and failures can overlap. Historical cost is separate from this session.</small></details>`
      : "";
    return card(
      "Did learning change the choice?",
      "findings",
      `<p>${esc(finding)}</p>` +
        rows([
          line(
            "Unassisted default",
            state(p.fallback_kind, "Not recorded"),
            `<b>${money(p.fallback_quoted_dollars)}</b>`,
          ),
          line(
            "Selected · " + state(p.stage, "stage unknown"),
            state(d.selected?.kind),
            `<b>${money(d.selected?.quoted_dollars)}</b>`,
          ),
        ]) +
        history +
        "<small>Both amounts are quotes. Check the session invoice for actual charges. The benefit of using this policy needs a separate comparison.</small>",
      open(e, "Policy"),
    );
  }
  function inquiry(d, e) {
    const q = d.inquiry;
    if (!q) return "";
    const { card, open, state, meters, count, num } = trace;
    const note = q.pending
      ? "The request remains open. Its reservation is still at risk."
      : q.status === "accepted"
        ? "The host accepted the reply. The linked trial and any later adoption are separate decisions."
        : q.status === "reconciled"
          ? "The host settled the account without a result."
          : "A closed request can incur a charge even when its reply cannot be used.";
    return card(
      "Information request",
      "guide",
      trace.line(
        "Round " + num(q.round) + " · " + cap(q.kind),
        "Latest of " + count(q.count, "linked request"),
        statusTag(q.status),
      ) +
        `<p>${esc(note)}</p>` +
        dl(
          [
            ["Original grant", cap(q.scope)],
            ["Revocable", state(q.revocable)],
            ["Window elapsed at checkpoint", state(q.window_elapsed)],
            ["Disputes", q.disputes],
            ["Trial status", state(q.trial)],
            ["Reserved maximum", meters(q.maximum)],
            ["Recorded cost", meters(q.actual, "Unknown")],
          ],
          "compact",
        ) +
        "<small>The session account includes this request. The original grant and the saved clock cannot confirm current rights.</small>",
      open(e, "Record"),
    );
  }
  function probes(d, e) {
    const test = d.diagnosis;
    if (!test) return "";
    const { card, open, num, signed, count, rows, line, bar } = trace;
    if (test.status === "requires_distributional_contrast")
      return card(
        "Diagnostic comparison",
        "chart",
        "<p>The host needs a comparison of distributions for this percentile. No per-case gain was inferred.</p>",
        open(e),
      );
    if (!Array.isArray(test.probes)) return "";
    const note =
      test.status === "confounded"
        ? "A control produced an unexpected effect. The comparison cannot distinguish the proposed explanations."
        : test.recommended_round == null
          ? "The probes identified no preferred next test. This leaves other possible approaches unresolved."
          : "The evidence points to the approach from round " +
            num(test.recommended_round) +
            " for further testing. This diagnostic suggestion cannot qualify a replacement.";
    const labels =
      test.failures == null
        ? "<small>Case-level failure counts are unavailable for this objective.</small>"
        : `<p>${num(test.distinct_fixes)} of ${num(test.failures)} initial failures were corrected by at least one eligible probe. ${num(test.unknown_loss)} remain uncovered. No single approach necessarily achieved all these repairs.</p>
       ${bar("Distinct repairs", test.distinct_fixes, test.failures, "win")}`;
    return card(
      "What the probes found",
      "chart",
      `<p>${esc(note)}</p>${labels}
      <small>${count(test.cases, "development case")} · ${count(test.groups, "group")} · ${test.uncertainty === "census" ? "Complete panel" : "Paired intervals"}</small>` +
        rows(
          test.probes.map((x) => {
            const role = x.diagnostic ? "Diagnostic only" : "Development";
            const title = "Round " + num(x.round) + " · " + cap(x.kind);
            const details = [
              role,
              x.feasible ? "Feasible" : "Infeasible",
              x.fixed == null ? "" : num(x.fixed) + " fixed · " + num(x.broken) + " broken",
              money(x.cost_dollars) + " comparison charge",
            ].filter(Boolean);
            return line(
              title,
              details.join(" · "),
              `<div class="stack tight"><b>Gain ${signed(x.gain)}</b><small>[${signed(x.lower)}, ${signed(x.upper)}]</small></div>`,
            );
          }),
        ) +
        `<small>Showing ${num(test.probes.length)} of ${num(test.probe_count)} probes. Development charges cover both arms. The account includes them once.</small>`,
      open(e, "Contrasts"),
    );
  }
  function read(r) {
    const { card, num, fact, state, count, meters, open } = trace;
    const e = r.events.at(-1),
      x = e.evidence || {},
      d = x.decision;
    const actions = receipts(r);
    if (!d) {
      const complete = x.open_actions != null;
      const status = complete
        ? dl(
            [
              ["Open actions", num(x.open_actions)],
              ["Reserved", meters(x.reserved)],
              ["Available", meters(x.available)],
              ["Expired at checkpoint", state(x.expired_at_checkpoint)],
            ],
            "compact",
          )
        : "<p>The host has not disclosed a controller conclusion in these receipts.</p>";
      const explanation = card("Account checkpoint", "shield", status, open(e));
      return {
        main: actions,
        side: explanation,
        measure: explanation,
        cost: actions,
        showFacts: false,
        caution: "An action receipt alone cannot establish qualification or adoption.",
      };
    }
    if (!["session", "discovery"].includes(d.workflow)) return null;
    const sample = d.development,
      choice = d.selected;
    const compare = evidence(d, e),
      check = gates(d, e),
      rounds = history(d, e, r);
    const receipt = bill(d, e);
    const facts =
      fact("Completed rounds", num(d.rounds), num(d.diagnostic_rounds) + " diagnostic") +
      fact("Recommendation", recommendation(d), audit(d)) +
      (sample
        ? fact(
            "Development",
            num(sample.baseline) + " → " + num(sample.candidate),
            direction(sample.direction),
          )
        : fact(
            "Latest selection",
            state(choice?.kind, "None recorded"),
            state(choice?.origin, "No recorded origin"),
          )) +
      (d.invoice.pending
        ? fact("Outstanding", count(d.invoice.pending, "action"), "Host reconciliation needed")
        : fact(
            "Host dollar meter",
            money(d.invoice.spent.dollars),
            count(r.events.filter((y) => y.evidence?.maximum).length, "receipt"),
          ));
    const caution = [
      d.invoice.pending
        ? "Dispatched work is still unsettled. Do not treat the current invoice as final."
        : "",
      d.application === "rolled_back" ? "The host recorded a rollback." : "",
      d.audit_for_recommendation && !d.audit_supported
        ? "The closing audit did not support the earlier recommendation."
        : "",
      d.latest_monitor_met === false ? "The last monitoring check missed the target." : "",
      d.scope?.status === "pending" ? "No dispatch until the host authorizes the new scope." : "",
      d.reason === "preparation_failed"
        ? "Preparation used resources. No score follows from an unsuccessful proposal."
        : "",
    ]
      .filter(Boolean)
      .join(" ");
    const advice = Object.entries(d.advice_counts || {});
    const learning = advice.length
      ? card(
          "Where advice came from",
          "layers",
          dl(
            advice.map(([k, v]) => [cap(k), count(v, "round")]),
            "compact",
          ) +
            "<small>Advice can suggest which trial to run first. A captured lease or policy alone cannot establish a benefit or current authority.</small>",
        )
      : "";
    return {
      facts,
      caution,
      main: selection(d, e) + research(d, e) + probes(d, e) + rounds + next(d),
      side: inquiry(d, e) + check + learning + receipt,
      showFacts: false,
      measure: `<div class="traceSplit"><div class="stack loose">${compare}${probes(d, e)}${rounds}</div><div class="stack loose">${check}${inquiry(d, e)}</div></div>`,
      cost: receipt + actions,
    };
  }
  function detail(e) {
    const d = e.evidence || {};
    if (!d.maximum) return "";
    const { meters } = trace;
    return `<section class="stack tight"><h3>Charge for this action</h3>${dl(
      [
        ["Maximum", meters(d.maximum)],
        ["Recorded floor", meters(d.minimum, "Not specified")],
        ["Actual", d.actual == null ? "Unknown" : meters(d.actual, "No meters recorded")],
        ["Overrun", trace.state(d.overrun)],
      ],
      "compact",
    )}
      <small>Amounts belong to this action only. Use the checkpoint for the whole account.</small></section>`;
  }
  function matches(r) {
    const { card, num, count, open, bar, fact, rows, line } = trace;
    const decisions = r.events.filter(
      (e) =>
        e.kind === "finding" && e.evidence?.mix && e.evidence.decision?.workflow === "discovery",
    );
    if (!decisions.length) return null;
    const method = (d) =>
      obj(
        { aliases: "Supplier index", normalize: "Format cleanup", none: "Stop" },
        d.method,
        "No trial",
      );
    const names = {
      aliases: "Supplier codes",
      format: "Formatting",
      unreadable: "Damaged codes",
      shift: "Changed mix",
    };
    const label = (d) => obj(names, d.mix, cap(d.mix));
    const supported = decisions.filter((e) => e.evidence.audit?.supported).length;
    const checked = decisions.filter((e) => e.evidence.audit).length;
    const decisionStatus = (a) =>
      !a
        ? tag("No trial")
        : a.supported
          ? tag("Passed audit", "green", "check")
          : tag("Missed target", "orange");
    const info = card(
      "How the controller chooses",
      "target",
      `<p>Each line should return its original price to the cent. The host tests two possible causes of missing prices on the same development invoices. A probe with a gain can open a trial. Only one trial fits each batch.</p>
      <div class="actions">${tag("Up to 3 rounds per batch")}${tag("Goal · +30 percentage points", "violet")}</div>
      <p>Discovery ranks the available remedies using the measured gains and budget. The trial still has to work on separate data. The closing check recounts correct prices using the original invoices.</p>`,
    );
    const panels = decisions.map((e) => {
      const d = e.evidence,
        a = d.audit,
        x = d.decision;
      const summary = !a
        ? "No closing cases opened."
        : "Closing gain " +
          fmt((100 * (a.correct - a.baseline)) / a.cases, 2) +
          " percentage points.";
      const title = label(d) + " · " + method(d);
      const why = `<p>${esc(e.detail)}</p>
        <div class="stack tight">
        <h3>Correct prices on development lines</h3>
        ${bar("Exact code", d.baseline_correct, d.cases, "base")}
        ${bar("Supplier preview", d.probes.aliases.correct, d.cases)}
        ${bar("Format cleanup", d.probes.normalize.correct, d.cases)}
        </div>
        ${
          a
            ? `<div class="stack tight line">
        <div class="between"><h3>Fresh closing check</h3>${decisionStatus(a)}</div>
        ${bar("Exact code", a.baseline, a.cases, "base")}
        ${bar(method(d), a.correct, a.cases, a.supported ? "win" : "hold")}
        </div>`
            : ""
        }
        <small>${esc(summary)} ${num(d.evaluations)} lookups in this batch · ${money(d.scenario_usd)} simulated.</small>`;
      const details = `<details class="controllerMore"><summary>Options, estimates and round history</summary>
        <div class="stack loose">${selection(x, e, true)}${history(x, e)}</div>
        </details>`;
      return card(title, "chart", why + details, open(e, "Source"), "matchingBatch");
    });
    const contrasts = card(
      "Which choices held up?",
      "baseline",
      `<p>Compare the lookup method chosen after testing two different remedies. Each closing check uses fresh invoices. Higher counts are better.</p>` +
        rows(
          decisions.map((e) => {
            const d = e.evidence,
              a = d.audit;
            return trace.item(
              e,
              label(d) + " · " + method(d),
              !a
                ? "Both probes failed to improve coverage."
                : num(a.baseline) +
                    " → " +
                    num(a.correct) +
                    " correct out of " +
                    num(a.cases) +
                    " closing lines",
              decisionStatus(a),
            );
          }),
        ) +
        `<small>Open a row for the saved counts and controller choice. Measurements compares development with the closing check.</small>`,
    );
    const bills = card(
      "Cost by batch",
      "coin",
      rows(
        decisions.map((e) => {
          const d = e.evidence;
          const estimate = d.acquisition
            ? money(d.decision.selected.quoted_dollars) + " quoted for the index · "
            : "";
          return line(
            label(d) + " · " + method(d),
            estimate +
              money(d.scenario_usd) +
              " simulated charge · " +
              count(d.evaluations, "lookup"),
            open(e, "Batch"),
          );
        }),
      ) +
        `<small>Each batch runs as a complete local session. Its probe event already includes that session’s charges. The batch costs above cover only visible decisions. The cumulative budget can include further work.</small>`,
    );
    const controls = card(
      "What the host supplied",
      "layers",
      `<div class="stack tight">
      ${sub("Exact code", "Try the incoming code in the catalog. The lookup misses damaged or differently formatted codes.")}
      ${sub("Supplier index", "Translate a supplier alias to a known code. A development preview helps decide whether to obtain the local index.")}
      ${sub("Format cleanup", "Convert a code such as item 005 to ITEM-005 before lookup.")}
      </div><small>Both remedies are available to the host. An evaluation grant permits no deployment.</small>`,
    );
    const series = `<div class="batchGrid">${panels.join("")}</div>`;
    const facts =
      fact(
        "Batch decisions",
        num(decisions.length),
        num(decisions.length - checked) + " without a trial",
      ) +
      fact(
        "Passed closing target",
        num(supported) + " of " + num(checked),
        "Among completed audits",
      ) +
      fact("Price lookups", num(r.usage.evaluations), "All charged comparisons") +
      fact("Simulated cost", money(r.usage.scenario_usd), "No outside payment");
    const caution = decisions.some(
      (e) => e.evidence.decision.target_met && e.evidence.audit && !e.evidence.audit.supported,
    )
      ? "An earlier target was met, then missed on changed inputs. The audit counts below expose the reversal."
      : "";
    return {
      facts,
      caution,
      overview: `<div class="traceSplit"><div class="stack loose">${contrasts}${info}</div><div class="stack loose">${controls}${trace.decisionFacts(r)}</div></div>${series}`,
      measure: series,
      cost: bills,
    };
  }
  return { read, detail, matches };
})();
