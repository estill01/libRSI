/* The native reader owns branch identity, evidence replay and policy updates. */
"use strict";
const runtimeView = (() => {
  const branch = (e) => e.evidence?.branch;
  const identity = (e, b) => e?.captions?.hypothesis || "Hypothesis " + trace.num(b.ordinal);
  function figures(b) {
    return Object.entries(b.relationships || {})
      .map(
        ([key, value]) =>
          cap(key) + " × " + trace.num(value) + " · weight " + trace.num(b.weights?.[key]),
      )
      .join(" / ");
  }
  function rules(b) {
    if (!b) return "";
    const { card, num, state } = trace;
    const method =
      b.aggregation === "batch-v2"
        ? "The policy adds the signed weights within each batch before limiting the score to 0–1."
        : "The policy updates the score in recorded order, limiting each result to 0–1.";
    const pick =
      b.mode === "sequential"
        ? "The first active hypothesis gets the next test."
        : "The policy favors fewer designs, then scores closer to 0.5, then original order. Parallel selection can alternate branches.";
    const scales =
      b.support_scale != null
        ? `<p>Per unit of evidence weight, support adds ${num(b.support_scale)}, a counterexample subtracts ${num(b.counterexample_scale)} and a qualification subtracts ${num(b.qualification_scale)}. ${b.null_is_neutral ? "A null observation is neutral." : ""}</p>`
        : "";
    return card(
      "How the policy decides",
      "target",
      `<p>${esc(pick)}</p>${dl(
        [
          ["Ordering", state(b.mode)],
          ["Score rule", b.aggregation],
          ["Support at or above", num(b.supported_threshold)],
          ["Reject at or below", num(b.rejected_threshold)],
          ["Hypothesis limit", num(b.hypothesis_limit)],
          ["Experiment limit", num(b.experiment_limit)],
          ["Redesigns per idea", num(b.redesign_limit)],
        ],
        "compact",
      )}
      ${scales}<small>${esc(method)} Policy scores summarize observations. They have no probability calibration.</small>`,
    );
  }
  function prospects(events) {
    const e = events.find((e) => branch(e)?.proposals);
    if (!e) return "";
    const { rows, line, open, card, num, count } = trace;
    const data = branch(e);
    return card(
      "Competing proposals",
      "findings",
      `<p>Each idea starts at 0.5 before evidence. A proposer can prefer a different idea. The recorded tests supply the evidence.</p>
        ${rows(
          data.proposals.map((p) =>
            line(
              "Hypothesis " + p.ordinal,
              count(p.predictions, "prediction") + " · " + trace.short(p.hypothesis_root),
              tag("Proposal score " + num(p.proposal_score)),
            ),
          ),
        )}
        <small>${data.truncated ? "Only the first " + data.proposals.length + " proposals are listed. " : ""}A reasoning action alone cannot establish model use.</small>`,
      open(e),
    );
  }
  function previous(events) {
    const e = events.find((x) => branch(x)?.branches?.some((h) => h.prior));
    if (!e) return "";
    const entries = branch(e).branches.filter((h) => h.prior);
    const { card, line, rows, num, short, open } = trace;
    return card(
      "Evidence already in memory",
      "layers",
      `<p>These observations were already present when the host first recorded this set of hypotheses. A previously supported hypothesis can skip new tests.</p>
      ${rows(
        entries.map((h) =>
          line(
            "Hypothesis " + num(h.ordinal) + " · Score " + num(h.confidence),
            figures(h.prior) +
              " · " +
              h.prior.evidence_items.map((item) => short(item.root)).join(", ") +
              (h.prior.truncated ? " · More references retained by host" : ""),
            statusTag(h.status),
          ),
        ),
      )}
      <small>These records establish reuse at that point. They cannot establish that the evidence still applies.</small>`,
      open(e, "Record"),
      "tracePrior",
    );
  }
  function measurements(events) {
    const { rows, item, card, num, state } = trace;
    const records = events.filter((e) => {
      const b = branch(e);
      return b?.stage === "measurement" && b.action_status !== "requested";
    });
    const results = records.slice(-32).map((e) => {
      const b = branch(e),
        changed = b.collection === "collected" && b.after != null;
      const text = changed
        ? [
            figures(b),
            b.invalid_observations ? num(b.invalid_observations) + " invalid observations" : "",
            b.retired_reason ? cap(b.retired_reason) : "",
          ]
            .filter(Boolean)
            .join(" · ")
        : b.collection === "unavailable"
          ? "No usable evidence"
          : state(b.action_status) + " · No scored observation";
      return item(
        e,
        identity(e, b) + (changed ? " · " + num(b.before) + " → " + num(b.after) : ""),
        text,
        changed ? statusTag(b.status) : tag("No update", "orange"),
      );
    });
    return card(
      "Evidence and score changes",
      "chart",
      `<p>Each arrow compares a hypothesis’s score immediately before and after one recorded test. A failed operation supplies no counterevidence.</p>${results.length ? rows(results) : "<small>No measurement result is visible at this step.</small>"}${records.length > 32 ? "<small>Showing the last 32 results. See Activity for the full sequence.</small>" : ""}`,
      "",
      "scoreChanges",
    );
  }
  function roster(d, events, last) {
    if (!d) return "";
    const { card, open, num, short, line, rows, count } = trace;
    const action = open(last, "Decision");
    if (!d.branches_known)
      return card(
        "Hypothesis outcomes",
        "shield",
        "<p>No saved list of hypotheses. The record cannot establish individual results or which prior evidence the policy used.</p>",
        action,
      );
    const names = new Map();
    for (const e of events)
      if (e.captions?.hypothesis && branch(e)?.ordinal)
        names.set(branch(e).ordinal, e.captions.hypothesis);
    const results = (d.branches || []).map((b) => {
      const details = [
        count(b.experiments, "design"),
        num(b.gathered) + " gathered",
        num(b.reused) + " reused",
        short(b.hypothesis_root),
      ];
      if (b.retired_reason) details.push(cap(b.retired_reason));
      return line(
        (names.get(b.ordinal) || "Hypothesis " + b.ordinal) + " · Score " + num(b.confidence),
        details.join(" · "),
        statusTag(b.status),
      );
    });
    return card(
      "Hypothesis outcomes",
      "shield",
      `${rows(results)}${d.truncated ? "<small>Only the first " + results.length + " hypotheses are listed. Totals cover the full set.</small>" : ""}
      ${dl(
        [
          ["Stop reason", trace.state(d.reason)],
          ["Result reference", short(d.result_root)],
        ],
        "compact",
      )}`,
      action,
    );
  }
  function detail(e) {
    const x = e.evidence,
      b = x?.branch;
    if (!x) return "";
    const { num, state, meters, short } = trace;
    const header = dl(
      [
        ["Action charges", meters(x.charges, "None recorded")],
        ["Pending actions", num(x.pending)],
        ["Failure", x.failure_class],
      ],
      "compact",
    );
    if (!b) return header;
    const fields = dl(
      [
        ["Action role", state(b.action_role)],
        ["Proposal source", state(b.source)],
        ["Action", state(b.action_status)],
        b.ordinal && ["Hypothesis", identity(e, b)],
        b.iteration && ["Test", b.iteration],
        b.basis && ["Selection rule", cap(b.basis)],
        b.eligible != null && ["Eligible branches", num(b.eligible)],
        b.method && ["Design", cap(b.method)],
        b.collection && ["Evidence", state(b.collection)],
        b.before != null && ["Score before", num(b.before)],
        b.after != null && ["Score after", num(b.after)],
        ["Total weight by type", figures(b)],
        b.status && ["Result", state(b.status)],
        b.retired_reason && ["Retired", cap(b.retired_reason)],
        b.invalid_observations && ["Invalid observations", num(b.invalid_observations)],
      ],
      "compact",
    );
    const observations =
      b.evidence_items?.map((o) => [
        cap(o.relationship),
        "Weight " + num(o.weight) + " · " + short(o.root),
      ]) || [];
    return `<section class="stack"><h3>Action receipt</h3>${fields}${header}
      ${
        observations.length
          ? `<h3>Observation references</h3>${dl(observations, "compact")}
      <small>${b.truncated ? "Only a subset is visible. " : ""}Full digests are in the step record.</small>`
          : ""
      }</section>`;
  }
  function read(r) {
    const { fact, rows, item, card, num, count, meters } = trace;
    const events = r.events,
      last = events.at(-1),
      end = last.evidence || {};
    const d = end.decision?.workflow === "branches" ? end.decision : null;
    const b = branch(events.find((e) => branch(e)) || {});
    const charges = events.filter((e) => Object.keys(e.evidence?.charges || {}).length);
    const activity = card(
      "Runtime account",
      "activity",
      dl(
        [
          ["Actions requested", num(end.actions) + " of " + num(end.action_limit)],
          ["Pending", num(end.pending)],
          ["Retries", num(end.retries) + " of " + num(end.retry_limit)],
          ["Failures", num(end.failures) + " of " + num(end.failure_limit)],
          end.failure_class && ["Failure class", cap(end.failure_class)],
          ["Usage", meters(r.usage, "No public meters")],
          end.unshown_meters > 0 && ["Other host meters", num(end.unshown_meters)],
        ],
        "compact",
      ) +
        "<small>Child actions can appear again in a parent’s totals. Missing costs remain unknown.</small>",
    );
    const cost = card(
      "Individual action charges",
      "coin",
      charges.length
        ? rows(charges.slice(-32).map((e) => item(e, e.title, meters(e.evidence.charges)))) +
            "<small>Latest 32 charged actions at most. The cumulative account includes recorded charges.</small>"
        : "<p>No individual public charges recorded in this view.</p>",
    );
    const transitions = card(
      "How the work proceeded",
      "activity",
      rows(events.slice(-20).map((e) => item(e, e.title, e.detail))) +
        (events.length > 20
          ? "<small>Latest 20 steps. Browse Activity for the remaining records.</small>"
          : ""),
    );
    const details = activity + (b ? rules(b) : "");
    if (!b && !d)
      return {
        main: transitions,
        side: activity,
        showFacts: false,
        cost,
        measure: activity,
        caution:
          "These are committed runtime actions. Completion alone cannot establish whether the application improved.",
      };
    const comparisons = measurements(events);
    const branchCount = d
      ? d.hypotheses
      : branch(events.findLast((e) => branch(e)?.hypotheses != null) || {})?.hypotheses;
    const caution = d?.missing_receipt
      ? "The host has not reconciled every requested action."
      : d && !d.branches_known
        ? "The branch history is incomplete. Some outcomes are unknown."
        : "This is an observation workflow. A supported finding authorizes no application change.";
    const facts =
      fact(
        "Hypotheses",
        num(branchCount),
        b?.source === "host" ? "Supplied by host" : b ? "Reasoning action" : "Origin unknown",
      ) +
      (d
        ? fact(
            "Supported",
            num(d.supported),
            num(d.rejected) + " rejected · " + num(d.retired) + " retired",
          )
        : fact("Pending actions", num(end.pending), count(end.actions, "request"))) +
      (d
        ? fact("New evidence", num(d.gathered), num(d.reused) + " reused")
        : fact("Actions", num(end.actions), count(end.failures, "failure"))) +
      fact(
        "Evidence batches",
        d ? num(d.batches) : num(events.filter((e) => branch(e)?.collection === "collected").length),
        d ? num(d.unavailable) + " unavailable" : "In this view",
      );
    return {
      facts,
      caution,
      main:
        roster(d, events, last) + previous(events) + comparisons + prospects(events) + transitions,
      side: details,
      showFacts: false,
      measure: `<div class="traceSplit"><div class="stack loose">${previous(events)}${comparisons}${prospects(events)}</div>${rules(b)}</div>`,
      cost: activity + cost,
    };
  }
  return { read, detail };
})();
