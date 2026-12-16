/* Display the host's signed-off names, pilot bills and native recommendation.
 * All decisions and hold reasons come from assess_reuse. Never rank rounded values.
 */
"use strict";

const economicsView = (() => {
  const holds = {
    "protected-loss": "Protected loss",
    "insufficient-net-gain": "The lower bound missed the required advantage",
    "cost-risk": "The higher price test failed",
    "outside-bounds": "Observed costs or gains conflict with the planning assumptions",
    ceiling: "The planning limit rules out this horizon",
  };
  const roles = {
    recursive: "Learned search policy",
    original: "Original search without setup",
    reinvest: "Same effort spent on current work",
    equal: "Equal effort",
    capped: "No setup, bounded effort",
    direct: "Direct rule, unused calls allowed",
    unchanged: "No change",
  };
  const amount = (n) => Number.isFinite(n) || n instanceof RecordedQuantity;
  const has = (d, fields) => fields.every((k) => amount(d?.[k]));
  const interval = (e) =>
    has(e, ["lower", "mean", "upper", "n", "alpha", "wins", "ties", "losses"]) &&
    typeof e.method === "string";
  const known = (e) => {
    const d = e.evidence;
    return (
      e.kind === "experiment" &&
      e.source === "librsi.reuse.assess_reuse" &&
      ((d?.schema === "librsi.reuse-comparison/v1" && d.stress_applied === undefined) ||
        (d?.schema === "librsi.reuse-comparison/v2" && typeof d.stress_applied === "boolean")) &&
      typeof d.supported === "boolean" &&
      e.disposition === (d.supported ? "Supported" : "Held") &&
      typeof d.stress_intervals === "boolean" &&
      ["panel", "unit", "valuation", "evidence_root", "price_root"].every(
        (k) => typeof d[k] === "string",
      ) &&
      (d.ceiling_root == null || typeof d.ceiling_root === "string") &&
      has(d, [
        "streams",
        "jobs",
        "total_jobs",
        "minimum_net",
        "price",
        "violations",
        "alpha",
        "comparisons",
        "settings",
      ]) &&
      Array.isArray(d.arms) &&
      d.arms.length >= 4 &&
      d.arms.every(
        (a, i) =>
          typeof a?.name === "string" &&
          typeof a.role === "string" &&
          Object.hasOwn(roles, a.role) &&
          (i < 3
            ? a.role === ["recursive", "original", "reinvest"][i]
            : i === d.arms.length - 1
              ? a.role === "unchanged"
              : ["equal", "capped", "direct"].includes(a.role)) &&
          Array.isArray(a.holds) &&
          (a.same_charges == null || a.same_charges === true) &&
          a.holds.every((h) => typeof h === "string" && Object.hasOwn(holds, h)) &&
          (a.role !== "direct" || amount(a.zero_call_jobs)) &&
          (a.role === "unchanged"
            ? a.bill == null
            : amount(a.violations) &&
              has(a.bill, [
                "gross",
                "net",
                "stress_net",
                "cost",
                "stress_cost",
                "other_cost",
                "evaluations",
                "setup",
              ])) &&
          (i === 0 ||
            (interval(a.estimate) &&
              has(a, ["stress_mean", "upper_if_free"]) &&
              typeof a.price_blocker === "boolean" &&
              (!d.stress_intervals || interval(a.stress_estimate)))),
      )
    );
  };
  const num = (n) =>
    n instanceof RecordedQuantity
      ? trace.num(n)
      : Number.isFinite(n) && n !== 0 && Math.abs(n) < 0.001
        ? String(n)
        : fmt(n, 3);
  const signed = (n) => (Number.isFinite(n) && n > 0 ? "+" : "") + num(n);
  const exact = String;
  // The host supplies strings even when the integer part exceeds Number's range.
  // Never divide these ratios or use a browser-rounded value to infer a verdict.
  const ratio = (record, key) => {
    const pair = record?.ratios?.[key];
    return Array.isArray(pair) &&
      pair.length === 2 &&
      pair.every((part) => typeof part === "string") &&
      /^-?\d+$/.test(pair[0]) &&
      /^[1-9]\d*$/.test(pair[1])
      ? pair.join("/")
      : "";
  };
  function shown(record, key, format = num) {
    const value = record[key],
      text = format(value);
    const rounded =
      ratio(record, key) || (Number.isFinite(value) && Number(text.replaceAll(",", "")) !== value);
    return (rounded ? "≈ " : "") + text;
  }
  const netOf = (a) => (a.bill ? shown(a.bill, "net", signed) : "0");
  function exactValues(record, fields) {
    const entries = Object.entries(fields)
      .map(([k, name]) => [name, ratio(record, k)])
      .filter(([, value]) => value);
    return entries.length
      ? "<details><summary>Exact ratios</summary>" + dl(entries, "compact") + "</details>"
      : "";
  }
  const stressHeading = (d, a) =>
    d.stress_applied === false || a.same_charges
      ? "Same charges"
      : d.stress_applied === true
        ? "Higher charges"
        : "Stress scenario";
  const note = (d) =>
    d.stress_applied === false
      ? "No surcharges were supplied. Both calculations use the same charges."
      : d.stress_applied === true
        ? ""
        : "Older receipt. Bills and price limits may be rounded without exact ratios.";
  const showHolds = (a) => a.holds.map((h) => holds[h]).join(". ");
  function facts(d) {
    return (
      trace.fact("Latest pilot", d.supported ? "Supported" : "Held", d.panel) +
      trace.fact("Learned net", netOf(d.arms[0]), d.unit + " per job") +
      trace.fact("Histories", trace.num(d.streams), trace.count(d.jobs, "job") + " each") +
      trace.fact("Protected losses", trace.num(d.violations), "Learned policy")
    );
  }
  function bill(a) {
    const b = a.bill;
    if (!b) return "<p>Zero incremental cost and gain by definition.</p>";
    const fields = {
      gross: "Gross per job",
      cost: "Cost per job",
      other_cost: "Of which other charges",
      net: "Net per job",
      stress_cost: "Cost under stress",
      stress_net: "Net under stress",
    };
    return (
      dl(
        [
          ["Total evaluations", trace.num(b.evaluations)],
          ["Of which setup", trace.num(b.setup)],
          ...(a.role === "direct" ? [["Jobs with no calls", trace.num(a.zero_call_jobs)]] : []),
          ["Protected losses", trace.num(a.violations)],
          ...Object.entries(fields).map(([key, name]) => [
            name,
            shown(b, key, key.endsWith("cost") ? num : signed),
          ]),
        ],
        "compact",
      ) + exactValues(b, fields)
    );
  }
  function bills(e) {
    const d = e.evidence;
    return trace.card(
      d.panel,
      "layers",
      `<p>${esc(d.valuation)}</p><small>Amounts in ${esc(d.unit)}. Setup counts are included in each total. The pilot is separate from the current operation’s usage. ${esc(note(d))}</small>
  ${d.arms.map((a, i) => `<details ${i === 0 ? "open" : ""}><summary>${esc(a.name)} · ${esc(netOf(a))} net</summary><small>${esc(roles[a.role])}</small>${bill(a)}</details>`).join("")}`,
      trace.open(e, "Inspect pilot"),
    );
  }
  function bounds(c) {
    return (
      dl(
        [
          ["Mean net advantage", shown(c, "mean", exact)],
          ["Adjusted interval", shown(c, "lower", exact) + " to " + shown(c, "upper", exact)],
          ["Wins / ties / losses", [c.wins, c.ties, c.losses].map(trace.num).join(" / ")],
          ["Error allocation", exact(c.alpha)],
          ["Method", c.method === "student" ? "Paired Student t" : c.method],
        ],
        "compact",
      ) + exactValues(c, { mean: "Mean net advantage", lower: "Lower bound", upper: "Upper bound" })
    );
  }
  function stress(d, a) {
    return (
      `<h4>${esc(stressHeading(d, a))}</h4>` +
      (d.stress_intervals
        ? bounds(a.stress_estimate)
        : `<p>Mean advantage ${esc(shown(a, "stress_mean", exact))}. No stress interval was requested.</p>` +
          exactValues(a, { stress_mean: "Stress mean" }))
    );
  }
  function row(d, a, lo, hi) {
    const c = a.estimate;
    const cleared = !a.holds.length;
    return `<details class="forestRow ${cleared ? "win" : "uncertain"}">
 <summary><span><b>${esc(a.name)}</b><small>${esc(trace.count(a.bill?.evaluations ?? 0, "evaluation"))} · ${esc(netOf(a))} net</small></span>
 ${trace.interval(c, d.minimum_net, lo, hi)}
 <span class="forestScore"><b>${esc(shown(c, "mean", signed))}</b> · ${cleared ? "Cleared" : "Held"}<small>${esc(shown(c, "lower") + " to " + shown(c, "upper"))}</small></span>${ico("right")}</summary>
 ${cleared ? "" : `<p class="note">${esc(showHolds(a))}.</p>`}
 <div class="studySplit"><div class="stack"><h4>Learning vs this option</h4>${bounds(c)}
 ${stress(d, a)}
 </div><div class="stack"><h4>${esc(a.name)}</h4><small>${esc(roles[a.role])}</small>${bill(a)}</div></div>
 </details>`;
  }
  function price(d) {
    const stopped = d.arms.slice(1).filter((a) => a.price_blocker);
    return `<details class="sensitivity">
 <summary>Could lower costs alone change the decision?</summary>
 <p>Give learning every charge back. Subtract each alternative’s net under the stress scenario. Keep all choices fixed.</p>
 ${dl(
   d.arms
     .slice(1)
     .map((a) => [
       a.name,
       shown(a, "upper_if_free", signed) +
         (a.price_blocker ? " · Still short" : "") +
         (ratio(a, "upper_if_free") ? " · Exact ratio " + ratio(a, "upper_if_free") : ""),
     ]),
   "compact",
 )}
 <p>${stopped.length ? "Even free learning misses the target against " + esc(stopped.map((a) => a.name).join(", ")) + "." : "The observed means leave the question open."}</p>
 <small>This check has no confidence interval and cannot change the recorded decision.</small>
 </details>`;
  }
  function panel(event) {
    const d = event.evidence,
      primary = d.arms[0],
      controls = d.arms.slice(1);
    const endpoints = [
      0,
      d.minimum_net,
      ...controls.flatMap((a) => [a.estimate.lower, a.estimate.upper]),
    ];
    const plot = endpoints.every(Number.isFinite);
    const hi = plot ? Math.max(...endpoints) : NaN,
      lo = plot ? Math.min(...endpoints) : NaN;
    const net = netOf(primary);
    const veto = d.violations
      ? `<p class="note">${esc(trace.count(d.violations, "protected loss", "protected losses"))} with ${esc(primary.name)}. This veto applies even if all economic checks pass.</p>`
      : "";
    return trace.card(
      d.panel,
      "chart",
      `
 <div class="between"><h3>${esc(primary.name)}</h3>${tag(d.supported ? "Supported for this horizon" : "Held", d.supported ? "green" : "orange")}</div>
 <p>${esc(d.valuation)}</p>${veto}${primary.holds.length ? `<p class="note">${esc(showHolds(primary))}.</p>` : ""}
 <details><summary>${esc(net + " " + d.unit + " net per job · learned policy bill")}</summary>${bill(primary)}</details>
 <h3>Advantage over each alternative</h3>
 <small>Positive values favor learning. Values are in ${esc(d.unit)} per job. The adjusted lower limit must exceed ${esc(exact(d.minimum_net))}. ${d.stress_intervals ? "The same rule applies to the stress scenario." : "For the stress scenario, the policy checks the mean only."} ${esc(note(d))}</small>
 <small>≈ marks rounded displays. Expand a row for the recorded values and any exact ratios. Student bounds remain estimates.</small>
 ${plot && hi > lo ? `<div class="forestKey"><span>Range ${esc(num(lo) + " to " + num(hi))}</span><span>Solid at zero · dashed at the threshold</span><span>Mean · interval</span></div>` : ""}
 <div class="forest">${controls.map((a) => row(d, a, lo, hi)).join("")}</div>
 ${price(d)}
 <small>${esc(trace.count(d.streams, "paired history", "paired histories"))} · ${esc(trace.count(d.total_jobs, "job"))}. Intervals account for ${esc(trace.count(d.comparisons, "comparison"))}. Case-level observations remain with the host.</small>`,
      trace.open(event, "Inspect pilot"),
      "comparisonPanel",
    );
  }
  function details(event) {
    if (!known(event)) return "";
    const d = event.evidence;
    return `<section class="stack panelProof"><h4>Review this pilot</h4>
 ${dl(
   [
     ["Assessment", d.supported ? "Supported for this horizon" : "Held"],
     ["Matched histories", trace.num(d.streams)],
     ["Jobs per history", trace.num(d.jobs)],
     ["Price per evaluation", exact(d.price) + " " + d.unit],
     ["Minimum advantage", "Above " + exact(d.minimum_net) + " per job"],
     ["Planned settings", trace.num(d.settings)],
     ["Overall error budget", exact(d.alpha)],
     ["Stress test", d.stress_intervals ? "Adjusted intervals" : "Mean only"],
     ["Protected losses", trace.num(d.violations)],
   ],
   "compact",
 )}
 <small>${esc(note(d))} ≈ marks rounded displays. Exact ratios preserve the calculation, including estimated bounds.</small>
 ${d.arms
   .map(
     (a, i) => `<details><summary>${esc(a.name)}</summary><small>${esc(roles[a.role])}</small>
 ${a.holds.length ? `<p>${esc(showHolds(a))}.</p>` : ""}${bill(a)}
 ${i ? bounds(a.estimate) + stress(d, a) : ""}</details>`,
   )
   .join("")}
 ${dl(
   [
     ["Matched evidence", d.evidence_root],
     ["Fixed choices", d.price_root],
     ["Planning limit", d.ceiling_root],
   ],
   "compact",
 )}
 ${price(d)}
 <small>Use verify_reuse with the host’s original observations, plan, prices and labels. An assessment alone cannot authorize changes.</small></section>`;
  }
  return { known, panel, facts, bills, details };
})();
