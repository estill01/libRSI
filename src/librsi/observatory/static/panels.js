/* Public aggregates from record_comparison. A measurement has no deployment authority. */
"use strict";

const panelView = (() => {
  const source = "librsi.sessions.metrics.assess";
  const preferences = {
    weighted: "Weighted utility on normalized objectives",
    priority: "Improve objectives in priority order",
    single: "Improve the primary objective",
    pareto: "Improve at least one objective without losing on any",
  };
  function known(event) {
    const d = event.evidence;
    return (
      event.kind === "experiment" &&
      event.source === source &&
      d?.schema === "librsi.paired-comparison/v1" &&
      d.status === event.disposition &&
      typeof d.panel === "string" &&
      typeof d.assessment === "string" &&
      typeof d.contract === "string" &&
      Array.isArray(d.criteria) &&
      d.criteria.every(
        (c) =>
          c &&
          typeof c.definition === "string" &&
          typeof c.metric === "string" &&
          typeof c.unit === "string" &&
          ["minimize", "maximize"].includes(c.direction),
      ) &&
      d.criteria.filter((c) => c.primary === true).length === 1
    );
  }

  const measured = (v) =>
    v == null
      ? "Unavailable"
      : Number.isFinite(v) && Math.abs(v) >= 0.001
        ? fmt(v, 3)
        : trace.num(v);
  const showRate = (c, v) => c.aggregation === "rate" && Number.isFinite(v);
  const effectText = (c, v) => {
    const rate = showRate(c, v);
    const plus = Number.isFinite(v) && v > 0 ? "+" : "";
    return plus + measured(rate ? v * 100 : v) + (rate ? " pp" : " " + c.unit);
  };
  const range = (c, lo, hi) => {
    if (lo == null && hi == null) return "Bounds unavailable";
    const view = (v) => (v == null ? "Unavailable" : effectText(c, v));
    return "Bounds " + view(lo) + " to " + view(hi);
  };
  const direction = (c) => (c.direction === "minimize" ? "Lower is better" : "Higher is better");
  const statistic = (c) =>
    obj({ mean: "Mean", rate: "Rate", p95: "95th percentile" }, c.aggregation, "Statistic");
  const preference = (d) => {
    const goal = obj(preferences, d.preference, "See measurement policy");
    return d.active && d.preference === "single"
      ? goal + " against both the reference and the active option"
      : goal;
  };
  const verdict = (d, c) => {
    if (c.hard_failed) return tag("Veto", "orange", "stop");
    if (!c.feasible) return tag("Unresolved", "orange");
    if (c.scope === "case") return tag("Passed", "green", "check");
    if (c.target != null) {
      const name = c.kind === "level" ? "Level" : d.active ? "Reference target" : "Target";
      if (c.target_met)
        return d.target_met ? tag(name + " met", "green", "check") : tag(name + " met");
      if (c.target_failed) return tag(name + " missed", "orange");
      return tag(name + " uncertain");
    }
    return c.role === "constraint" ? tag("Passed", "green", "check") : tag("Objective", "violet");
  };
  function rule(d, c) {
    const parts = [];
    if (c.scope === "case") parts.push("Every case");
    if (c.scope === "subgroup") parts.push("Protected subset");
    if (c.target != null) {
      const value = exact(c.target);
      if (c.kind === "level")
        parts.push(
          (c.direction === "minimize" ? "At most " : "At least ") +
            (showRate(c, c.target) && [0, 1].includes(c.target)
              ? String(c.target * 100) + "%"
              : value + " " + c.unit),
        );
      else if (c.kind === "relative")
        parts.push("Minimum relative improvement " + value + " (fraction)");
      else parts.push("Minimum gain " + value + " " + c.unit + " vs reference");
    }
    if (c.tolerance != null)
      parts.push(
        c.tolerance === 0
          ? d.active
            ? "No loss allowed against either comparator"
            : "No loss allowed against the reference"
          : "Maximum regression " + exact(c.tolerance) + " " + c.unit + " against each comparator",
      );
    if (c.unstable_baseline) parts.push("Unstable denominator");
    if (c.scope === "case")
      parts.push(exact(c.failed_cases) + " of " + exact(c.count) + " cases failed");
    return parts.join(" · ");
  }
  function against(d, c) {
    const entries = [[d.reference, c.baseline, "reference"]];
    if (d.active) entries.push([d.active, c.incumbent, "active"]);
    entries.push([d.challenger, c.candidate, "candidate"]);
    const positive = entries.every(([, v]) => Number.isFinite(v) && v >= 0);
    const max = positive ? Math.max(...entries.map(([, v]) => v)) : 0;
    return `<dl class="panelValues">${entries
      .map(
        ([label, value, role]) =>
          `<div class="${role}"><dt>${esc(label)}</dt><dd>${
            max > 0 ? `<progress aria-hidden="true" value="${value}" max="${max}"></progress>` : ""
          }<b>${esc(showRate(c, value) ? measured(value * 100) + "%" : measured(value))}</b></dd></div>`,
      )
      .join("")}</dl>`;
  }

  function gains(d, c) {
    const cell = (role, label, value, lo, hi) =>
      `<div><small>Gain vs ${role}</small><b class="${value < 0 ? "warning" : ""}">${esc(value == null ? "Unavailable" : effectText(c, value))}</b>
        <span>${esc(label)}</span>${d.census ? "" : `<small>${esc(range(c, lo, hi))}</small>`}</div>`;
    if (!d.active)
      return `<p><b>${esc((c.gain == null ? "Unavailable" : effectText(c, c.gain)) + " vs " + d.reference)}</b>${d.census ? "" : " · " + esc(range(c, c.lower, c.upper))}</p>`;
    return `<div class="panelGains">${cell("reference", d.reference, c.gain, c.lower, c.upper)}${cell("active", d.active, c.increment, c.increment_lower, c.increment_upper)}</div>`;
  }
  function breakdown(d, c) {
    const note = [
      c.role === "constraint" ? "Constraint" : c.primary ? "Primary measure" : "Objective",
      c.aggregation === "rate"
        ? "Rate · change in percentage points"
        : statistic(c) + " · " + c.unit,
      direction(c),
      c.priority && "Priority " + exact(c.priority),
      c.weight && "Weight " + exact(c.weight),
    ]
      .filter(Boolean)
      .join(" · ");
    const extra = rule(d, c);
    const sample =
      c.denominator != null
        ? exact(c.numerator) + " / " + exact(c.denominator) + " for the challenger"
        : null;
    return `<section class="stack tight panelMetric">
      <div class="between"><h3>${esc(c.definition)}</h3>${verdict(d, c)}</div>
      <small>${esc(note)}</small>
      ${against(d, c)}
      ${gains(d, c)}
      ${sample ? `<small>${esc(sample)}</small>` : ""}
      ${extra ? `<p class="${c.hard_failed ? "warning" : ""}">${esc(extra)}</p>` : ""}
    </section>`;
  }
  function panel(event) {
    const d = event.evidence;
    const scope =
      cap(d.stage) +
      " · " +
      trace.count(d.cases, "matched case") +
      " · " +
      (d.census ? "Entire declared panel" : "Sample");
    return trace.card(
      d.panel,
      "chart",
      `<div class="between"><small>${esc(scope)}</small>${statusTag(d.status)}</div>
      ${d.active && d.preference === "single" ? `<p class="note">${esc(d.challenger)} must improve the primary measure over both ${esc(d.reference)} and ${esc(d.active)}.${d.criteria.some((c) => c.role === "constraint") ? " All constraints must also pass." : ""}</p>` : ""}
      ${d.criteria.map((c) => breakdown(d, c)).join("")}
      <p class="note">Positive change favors ${esc(d.challenger)}. Each measure has its own scale. ${
        d.census ? "Exact for this panel only." : "Intervals use the allocated error budget."
      }</p>`,
      trace.open(event, "Inspect panel"),
      "comparisonPanel",
    );
  }
  function specialized(e) {
    return [economicsView, intelligenceView, compositionView].find((view) => view.known(e));
  }
  function details(event) {
    if (!known(event)) return specialized(event)?.details(event) || "";
    const d = event.evidence;
    const line = (lo, hi) =>
      [lo, hi].map((v) => (v == null ? "Unavailable" : exact(v))).join(" to ");
    return `<section class="stack panelProof">
      ${dl(
        [
          ["Preference", preference(d)],
          ["Reference", d.reference],
          ["Active comparator", d.active || "Same as reference"],
          ["Challenger", d.challenger],
          ["Scope", d.census ? "All cases in the declared finite set" : "Host-supplied sample"],
          ["Allocated α", exact(d.alpha)],
          ["Contract", d.contract],
          ["Assessment", d.assessment],
        ],
        "compact",
      )}
      ${d.criteria
        .map(
          (
            c,
          ) => `<div class="stack tight line"><div class="between"><h3>${esc(c.definition)}</h3>${verdict(d, c)}</div>
        <small>${esc([statistic(c), c.unit, direction(c), rule(d, c)].filter(Boolean).join(" · "))}</small>
        ${dl(
          [
            ["Count", exact(c.count) + " cases · " + exact(c.n) + " groups"],
            ["Effective sample size", exact(c.effective_n)],
            ["Method", c.method],
            !d.census && ["Interval α", exact(c.alpha)],
            ["Missing values", c.missing === "zero" ? "Fill nulls with zero" : "Reject"],
            Array.isArray(c.bounds) && ["Physical bounds", line(...c.bounds)],
            ["Reference", exact(c.baseline)],
            d.active && ["Active", exact(c.incumbent)],
            ["Challenger", exact(c.candidate)],
            ["Gain vs reference", exact(c.gain)],
            !d.census && ["Reference gain bounds", line(c.lower, c.upper)],
            d.active && ["Gain vs active", exact(c.increment)],
            !d.census &&
              d.active && ["Active gain bounds", line(c.increment_lower, c.increment_upper)],
            c.target != null &&
              c.scope !== "case" && ["Required level at reference estimate", exact(c.threshold)],
            c.target != null &&
              c.scope !== "case" &&
              !d.census && ["Target margin bounds", line(c.contrast_lower, c.contrast_upper)],
            ["Metric", c.metric],
          ],
          "compact",
        )}</div>`,
        )
        .join("")}
      <small>To reproduce this calculation, use verify_comparison with the host’s retained observations, registered goal and approved labels. The export omits individual inputs.</small></section>`;
  }

  function read(r) {
    const events = r.events.filter((e) => known(e) || specialized(e));
    if (!events.length) return null;
    const latest = events.at(-1);
    const d = latest.evidence;
    const special = specialized(latest);
    const note =
      special === economicsView
        ? "Pilot support applies only to the observed horizon"
        : special === intelligenceView
          ? "An external answer alone cannot authorize a change"
          : special === compositionView
            ? "Each review applies only to one requested use"
            : preference(d);
    const pilots = events.filter(economicsView.known);
    const choices = events.filter(intelligenceView.known);
    const primary = !special && d.criteria.find((c) => c.primary);
    const failed = !special && d.criteria.filter((c) => c.hard_failed);
    const render = (e) => specialized(e)?.panel(e, events) ?? panel(e);
    const row = (e) => {
      const item = e.evidence;
      if (compositionView.known(e)) return compositionView.row(e);
      if (intelligenceView.known(e)) return intelligenceView.row(e);
      if (economicsView.known(e))
        return trace.item(
          e,
          item.panel,
          trace.count(item.streams, "history", "histories") +
            " · " +
            trace.count(item.total_jobs, "job"),
          tag(e.disposition, item.supported ? "green" : "orange"),
        );
      return trace.item(
        e,
        item.panel,
        cap(item.stage) + " · " + trace.count(item.cases, "case") + " · " + item.challenger,
        statusTag(item.status),
      );
    };
    const last = r.events.at(-1);
    return {
      facts: special
        ? special.facts(d)
        : trace.fact(
            "Comparisons",
            trace.num(events.filter(known).length + pilots.length),
            "In this history",
          ) +
          trace.fact("Latest check", cap(d.status), cap(d.stage)) +
          trace.fact(
            "Primary gain",
            effectText(primary, d.active ? primary.increment : primary.gain),
            "vs " + (d.active || d.reference),
          ) +
          trace.fact(
            "Vetoes",
            trace.num(failed.length),
            trace.count(d.criteria.length, "criterion", "criteria") + " in latest check",
          ),
      caution: !r.outcome
        ? last.limitation || "A panel result alone grants no authority to change the application."
        : "",
      main: render(latest),
      side: trace.card(
        "Evidence in order",
        "layers",
        trace.table("panel steps", events, row, trace.rows, latest) +
          `<small>${esc(note)}. The host supplies the cases and decides how to act.</small>`,
      ),
      get measure() {
        return (
          trace.table(
            "panels",
            events,
            render,
            (items) => `<div class="pairedPanels">${items.join("")}</div>`,
            latest,
          ) + (measurements(r).length ? chart(r) : "")
        );
      },
      get cost() {
        return (
          (choices.length
            ? trace.table(
                "source choices",
                choices,
                intelligenceView.bills,
                (items) => items.join(""),
                choices.at(-1),
              )
            : "") +
          (pilots.length
            ? trace.table(
                "pilot costs",
                pilots,
                economicsView.bills,
                (items) => items.join(""),
                pilots.at(-1),
              )
            : "") +
          (Object.keys(r.usage).length ? chart(r, true) : "")
        );
      },
    };
  }
  return { read, details };
})();
