/* Read the fixed projection only. There is no provider or evaluation hook. */
"use strict";
const study = (() => {
  const pinned = "813e77b95731e8b80a8f1d1959cf7f96811d04705b94bdeb3633cdc783acdd05";
  let result;
  const number = (v) => fmt(v, 6);
  const signed = (v) => (v > 0 ? "+" : "") + number(v);
  const name = (id) => (id === "post_meta" ? "Second pass · same instructions" : rule(id).label);
  const rule = (id) => result.systems.find((s) => s.id === id);
  const fixed = (k) => sub(result.guidance[k].label, result.guidance[k].text);
  function ranks() {
    return result.systems
      .map(
        (s) => `<div class="studyRank">
      <div class="between"><b>${esc(name(s.id))}</b><b>${fmt(s.top1)} <span class="note">/ ${fmt(result.queries)}</span></b></div>
      <progress max="${result.queries}" value="${s.top1}" aria-label="${esc(name(s.id))} first-place hits" class="bar"></progress>
      <details><summary>${number(s.mrr)} MRR@5 · Inspect formula</summary>
        <pre tabindex="0">${esc(s.formula)}</pre>
        <p>${esc(s.source)}</p>
        ${dl(
          s.rank_counts.map((n, i) => [
            i === 5 ? "Outside first five" : "First relevant at rank " + (i + 1),
            n,
          ]),
          "compact",
        )}
      </details>
    </div>`,
      )
      .join("");
  }
  function comparisons(index) {
    const c = result.comparisons[index];
    const a = rule(c.left),
      b = rule(c.right);
    const delta = a.top1 - b.top1;
    const outcomes = [
      ["Wins", c.wins],
      ["Ties", c.ties],
      ["Losses", c.losses],
    ];
    return `<h3>${esc(name(a.id))} vs. ${esc(name(b.id))}</h3>
      <p>${esc(name(a.id))} had ${fmt(Math.abs(delta))} ${delta < 0 ? "fewer" : "more"} first-place hits. Its mean reciprocal rank changed by <b>${signed(c.delta)}</b>.</p>
      <div class="splitScore">${outcomes.map(([key, n]) => `<div><span>${esc(key)}</span><b>${fmt(n)}</b></div>`).join("")}</div>
      <small>${esc(result.metric)}</small>
      <details><summary>Compare the four query batches</summary>
      <small>${esc(result.group_note)}</small>
      <div class="measureGrid">${c.groups
        .map(
          (g) => `<div><b>Batch ${g.group} · ${signed(g.delta)}</b>
        <small>${g.wins} wins · ${g.ties} ties · ${g.losses} losses</small></div>`,
        )
        .join("")}</div></details>`;
  }
  function compare(input) {
    const index = Number(input);
    if (!Number.isInteger(index) || !result?.comparisons[index]) return;
    $("#paired").innerHTML = comparisons(index);
    history.replaceState(null, "", "#retrieval?pair=" + index);
  }
  function stage(step, i) {
    const pricing = dl(
      [
        ["Model calls", fmt(step.calls)],
        ["Input / output tokens", fmt(step.input_tokens) + " / " + fmt(step.output_tokens)],
        ["Query executions", fmt(step.query_executions)],
        ["Recorded time", fmt(step.seconds, 2) + " seconds"],
      ],
      "compact",
    );
    const candidates = step.proposals
      .map(
        (p, j) => `<div class="studyCandidate">
      <div class="between"><b>Proposal ${j + 1}</b>${p.selected ? tag("Selected", "green", "check") : tag("Set aside")}</div>
      <pre tabindex="0">${esc(p.formula)}</pre>
      <small>Training gain ${signed(p.training_delta)} · selection score ${signed(p.training_lower)}</small>
    </div>`,
      )
      .join("");
    const gate = step.checks
      .map(
        (c) =>
          `<div><b>${esc(c.label)} · ${fmt(c.queries)} queries</b><small>Gain ${signed(c.delta)} · ${signed(c.lower)} to ${signed(c.upper)}</small></div>`,
      )
      .join("");
    const tests =
      step.id === "meta"
        ? `<div class="stack">${fixed(4)}<div class="list">
      ${result.meta
        .map(
          (m) => `<div class="listItem"><div class="grow"><b>${esc(m.label)}</b>
        <small>MRR@5 · ${m.scores.map(number).join(" / ")} · mean change ${signed(m.delta)}</small></div>${statusTag(m.outcome)}</div>`,
        )
        .join("")}
    </div></div>`
        : `<div class="stack">${candidates}
      <small>The selection score subtracts one standard error from mean gain over four batches. A more consistent formula can win with a smaller mean.</small>
      <div class="measureGrid">${gate}</div>
      <small>Each line reports mean gain over the initial rule and the study’s one-standard-error range. Only the selected formula advanced.</small>
      </div>`;
    return `<section class="card stack stageRead">
      <div class="between"><h2>${i + 1}. ${esc(step.label)}</h2>${step.adopted ? tag("Formula verified", "green", "check") : tag("Original instructions retained", "orange")}</div>
      <div class="studyColumns">${tests}<div class="stack">${pricing}
        ${sub("Saved decision", cap(step.disposition))}
        ${raw("Decision references", { strategy_root: step.strategy_root, result_root: step.result_root })}
      </div></div></section>`;
  }
  async function load(name, digest) {
    const message = "The saved " + name + " study could not be verified. Reopen an intact package.";
    let source = offline?.[name];
    if (!offline) {
      const res = await fetch("/assets/" + name + ".json", {
        cache: "no-store",
        credentials: "omit",
        redirect: "error",
      });
      if (!res.ok) throw new ApiError(message);
      source = await res.text();
    }
    if (!source || !globalThis.crypto?.subtle) throw new ApiError(message);
    const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(source));
    if (Array.from(new Uint8Array(hash), (b) => b.toString(16).padStart(2, "0")).join("") !== digest)
      throw new ApiError(message);
    return JSON.parse(source);
  }
  async function page(version, params) {
    const data = await load("retrieval", pinned);
    if (generation !== version) return;
    result = data;
    const model = data.model;
    const pair = Number(params.get("pair") ?? 1);
    const index = Number.isInteger(pair) && data.comparisons[pair] ? pair : 1;
    const options = data.comparisons
      .map(
        (c, i) =>
          `<option value="${i}" ${i === index ? "selected" : ""}>${esc(name(c.left))} vs. ${esc(name(c.right))}</option>`,
      )
      .join("");
    doc.innerHTML =
      heading(
        data.title,
        "SciFact · " +
          data.date +
          " · " +
          fmt(data.documents) +
          " documents · " +
          fmt(data.queries) +
          " official test queries",
        go("demos", "Demonstrations", "back"),
        tag("Archived study", "violet", "clock"),
      ) +
      `<div class="stack loose archiveStudy">
        <section class="card stack studyLead">
        <div class="between"><h2>${ico("cpu", "accent")}${esc(name("ordinary"))}</h2>${tag("No new inference", "", "eye")}</div>
        <pre tabindex="0">${esc(rule("ordinary").formula)}</pre>
        <p>${esc(data.summary)}</p>
        <details><summary>What the formula means</summary>${fixed(2)}</details></section>
        <div class="studySplit">
          <section class="card stack"><h2>Relevant document ranked first</h2>
            <small>Higher counts are better. Each method used the same ${data.queries} queries.</small>
            ${ranks()}</section>
          <section class="card stack"><h2>Paired results on the same queries</h2>
            <label for="comparison">Paired comparison</label>
            <select id="comparison">${options}</select>
            <div class="stack" id="paired" aria-live="polite">${comparisons(index)}</div></section>
        </div>
        <section class="card stack"><h2>How the loop chose a formula</h2>
          <div class="lessonParts">${fixed(0)}${fixed(1)}${fixed(3)}</div></section>
        ${data.stages.map(stage).join("")}
        <section class="card stack"><h2>What the original experiment cost</h2>
          <div class="studyColumns">${dl(
            [
              ["Provider", model.provider],
              ["Recorded model", model.name + " · " + model.reasoning + " effort"],
              ["Model calls", fmt(model.calls)],
              [
                "Tokens",
                fmt(model.input_tokens) + " input · " + fmt(model.output_tokens) + " output",
              ],
              ["Reasoning tokens", fmt(model.reasoning_tokens) + " included in output"],
              ["Query executions", fmt(model.query_executions)],
              ["Recorded time", fmt(model.seconds) + " seconds"],
              [
                "Provider bill",
                model.provider_cost_usd == null ? "Unknown" : money(model.provider_cost_usd),
              ],
            ],
            "compact",
          )}${fixed(5)}</div>
        </section>
        <section class="card stack"><h2>What you can verify</h2>${list(data.limitations)}
        <p>Recompute the four scores and paired results from the published records in the source checkout. No model or application is started.</p>
        <pre tabindex="0">python -ISB docs/implementation/operations/retrieval/build.py --check</pre>
        <div class="actions">${offline ? "" : '<a class="btn" download href="/assets/retrieval.json">Download study JSON</a>'}
        <small>Public source revision ${esc(data.source.revision.slice(0, 7))} · Packaged study digest matched</small></div>
        ${raw("Source revisions and SHA-256 digests", { ...data.source, projection_sha256: pinned })}</section>
      </div>`;
    document.title = data.title + " · libRSI Observatory";
  }
  return { page, compare, load };
})();
