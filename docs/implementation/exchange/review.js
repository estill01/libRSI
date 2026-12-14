"use strict";

const data = JSON.parse(document.getElementById("dataset").textContent);
const q = selector => document.querySelector(selector);
const main = q("#content");
const {program,full,counts,architecture,requirements,blocks} = data;
const h = text => String(text).replaceAll("&","&amp;").replaceAll("<","&lt;")
  .replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#39;");
const fmt = value => value.toLocaleString("en-US");
const fx = (value, digits=2) => value.toLocaleString("en-US",{minimumFractionDigits:digits,maximumFractionDigits:digits});
const signed = (n, digits=2) => (n>0 ? "+" : n<0 ? "−" : "") + fx(Math.abs(n),digits);
const join = (values, render) => values.map(render).join("");
const tile = (value,label) => `<div><strong>${h(value)}</strong><span>${h(label)}</span></div>`;
const metrics = rows => `<div class="metrics">${join(rows,([value,label])=>tile(value,label))}</div>`;
const tag = (label,style="") => `<span class="tag ${style}">${h(label)}</span>`;
const intro = (title, summary) => `<div class="intro"><h1>${h(title)}</h1><p>${summary}</p></div>`;
const label = name => `<span class="label">${h(name)}</span>`;
const panel = body => `<section class="panel">${body}</section>`;
const code = s => `<code class="block">${h(s)}</code>`;
const blank = what => `<div class="blank">No ${what} match the current filters.</div>`;
const opts = rows => join(rows,([value,meaning])=>`<option value="${h(value)}">${h(meaning)}</option>`);
const toggles = (name, options, selected=0) => `<div class="switch" role="group" aria-label="${h(name)}">${
  join(options,(text,i)=>`<button type="button" aria-pressed="${selected===i}">${h(text)}</button>`)
}</div>`;
function switcher(parent, update) {
  const buttons = [...q(parent).querySelectorAll(".switch button")];
  buttons.forEach((button,i) => button.onclick = () => {
    buttons.forEach((b,j)=>b.setAttribute("aria-pressed",String(i===j)));
    update(i);
  });
}
function save(name, object) {
  const blob = new Blob([JSON.stringify(object,null,2)+"\n"],{type:"application/json"});
  const anchor = document.createElement("a");
  anchor.href=URL.createObjectURL(blob);
  anchor.download="librsi-"+name+".json";
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(()=>URL.revokeObjectURL(anchor.href),1000);
}
function filterTools(update) {
  q("#reset").onclick=()=>{
    for(const el of document.querySelectorAll(".tools input,.tools select")) el.value="";
    update();
    q("#search").focus();
  };
  for(const el of document.querySelectorAll(".tools input,.tools select")) el.oninput=update;
}
function query(row, term) {
  const key=term.trim().toUpperCase();
  if(Object.hasOwn(requirements,key)) return row.id===key;
  return !key || JSON.stringify(row).toLowerCase().includes(key.toLowerCase());
}
const evidenceNames = {R:"Task receipt", N:"Named test", S:"Module tests", B:"Shared benchmark", U:"Utility command"};
const evidenceOrder = ["R","N","S","B","U"];
const evidenceTotals={ R:"task receipts", N:"named tests", S:"module checks", B:"benchmark checks", U:"utility command" };
function grades() {
  const n=counts.evidence_classes;
  return `<div class="segment" aria-hidden="true">${join(evidenceOrder,grade=>
    `<span class="${grade}" style="flex:${n[grade]}"></span>`)}</div>
    <div class="legend">${join(evidenceOrder,grade=>`<button data-grade="${grade}"><i aria-hidden="true" class="${grade}"></i><b>${n[grade]}</b>${h(evidenceTotals[grade])}</button>`)}</div>`;
}
function studyChart() {
  const pct=x=>100*(x+1)/1.5;
  const rows = [["Uniform items","uniform"],["One high-value item","one_large_item"]];
  return `<figure class="chart" aria-label="Gain as percentage points of exact optimum">
    ${join(rows,([name,key])=>{
      const {gain,lower,upper}=data.demo.paired_final[key];
      const tone=gain>0?"good":"bad";
      return `<div class="row"><b>${name}</b><strong class="${tone}">${signed(100*gain)} points</strong></div>
        <div class="measure ${tone}" aria-label="95% bounds ${signed(lower*100)} to ${signed(upper*100)} points">
          <i style="left:${pct(lower)}%;width:${pct(upper)-pct(lower)}%"></i>
          <b style="left:${pct(gain)}%"></b>
        </div>`;
    })}
    <div class="axis" aria-hidden="true"><span>−100</span><span>−50</span><span>0</span><span>+50</span></div>
    <figcaption>Mean and simultaneous 95% bounds, in points of the optimal score. Each comparison uses 512 fresh generated problems.</figcaption>
  </figure>`;
}
function overview() {
  const runner=full?.coverage;
  main.innerHTML=intro("Implementation review",
    "All 362 original requirements have implementation references. The main unresolved question is whether recursive optimization earns back its cost compared with direct adaptive search.")+
    metrics([
      [fmt(counts.items),"Requirements mapped"],
      [program.findings.length,"Findings corrected"],
      [full ? fmt(full.passed) : "Pending","Distinct passes across runs"],
      [runner ? fx(runner.percent)+"%" : "Pending","Combined coverage"],
    ])+`<div class="stack">
      ${runner?`<p class="note">The complete run had ${fmt(full.initial_passed)} passes and two failures. Both passed on the corrected wheel. Coverage combines unchanged modules with focused checks of both fixes. <a href="#evidence/checks">Review the runs →</a></p>`:""}
      <div class="cols">
        ${panel(`<div class="row"><h2>When a shared lesson fails</h2>${tag("Controlled trial","neutral")}</div>
          <p>The same packing rule helped one application and hurt another. The second result put the recommendation on hold.</p>
          ${studyChart()}
          <p class="metric-text">On uniform problems, density beat value in <strong>435 of 512</strong> comparisons. With one high-value item it lost <strong>all 512</strong>.</p>
          <p class="note">The trial compares two rules on each workload. It does not isolate the benefit of network access.</p>
          <div class="line"><a href="#exchange">See the application decisions →</a></div>`)}
        ${panel(`<div class="row"><h2>libRSI Exchange</h2>${tag("Local build","good")}</div>
          <p>A private or public-read registry for sharing measurements. Each application keeps its own budget and approval rules.</p>
          <a href="#exchange" class="mini" style="display:block" aria-label="View Exchange screenshots and controls"><img alt="Sample registry with package list and study intervals" src="${data.images[0].src}"></a>`)}
      </div>
      ${panel(`<div class="row"><h2>How strong is the original evidence?</h2><a href="#evidence">Browse the register →</a></div>
        <p>The original tracker recorded 361 verified items and one inconclusive finding. A passing module can support many requirements without testing every acceptance criterion directly.</p>
        <div class="space">${grades()}</div>`)}
      <div class="cards">
        ${panel(`${label("Highest priority")}<h3>Block an invalid rollback</h3><p>A fallback could return to service after failing its own monitoring check. Both revisions are now checked before serving.</p><div class="line"><a href="#findings">Inspect all corrections →</a></div>`)}
        ${panel(`${label("Efficiency")}<h3>Less work per decision</h3><p>Median recipient lookup for 32 findings fell from 340.34 to 14.33 ms of CPU time. Three smaller operations took longer.</p><div class="line"><a href="#runtime">Compare 24 operations →</a></div>`)}
        ${panel(`${label("Research priority")}<h3>Fund a local alternative</h3><p>In 24 matched pairs, sharing tied on packing and lost ground in scheduling. An adverse trial left too little budget for local search.</p><div class="line"><a href="#priorities">Review the next studies →</a></div>`)}
      </div>
      <div class="callout"><strong>Release boundary.</strong> This review covers a local candidate. The registry has no hosted endpoint. The historical studies and current generated examples establish no live customer or universal recursive gain.</div>
    </div>`;
  for(const b of main.querySelectorAll("[data-grade]")) b.onclick=()=>location.hash="evidence/grade/"+b.dataset.grade;
}
function findings() {
  const list=program.findings;
  main.innerHTML=intro("Corrected findings",
    "The review followed decisions across module boundaries. Expand a finding for the previous behavior, the change and its regression check. Priority describes the effect before the fix.")+
    `<div class="stack">
    ${panel(`<div class="row"><h2>Implementation and integration</h2>
      ${toggles("Priority",["All", "Critical","High","Medium"].map((k,i)=>k+" · "+(i ? list.filter(x=>x.priority===k).length : list.length)))}
    </div><p class="note">Findings include defects caught while qualifying the new exchange. Test matches can include several parameter values.</p>`)}
    <div class="list" id="findings"></div>
    ${panel(`<h2>Interfaces that still depend on the host</h2>
    <div class="bands">
    <div><h3>Execution</h3><p>A host supplies objective definitions, versioned actions, representative cases, evaluator bindings and prices. Automatic project onboarding handles the supported integer selector pattern. Other projects need adapters.</p></div>
    <div><h3>Accounting</h3><p>Receipts prevent billing the same settled local decision twice. If a provider completes a call before the receipt exists, the application must reconcile that invoice or use a provider idempotency key.</p></div>
    <div><h3>Learning</h3><p>Group identity and affiliation are declarations. Claims from separate journals can overlap. Generalization across populations and performance under drift require new evidence.</p></div>
    </div>`)}</div>`;
  const draw=i=>{
    q("#findings").innerHTML=join(list.filter(x=>!i || x.priority===["","Critical","High","Medium"][i]),(item,n)=>
      `<details ${n===0?"open":""}><summary>${tag(item.priority,({Critical:"bad",High:"warn",Medium:"neutral"})[item.priority])}<span class="name">${h(item.title)}</span></summary>
      <div class="detail">
        <div class="pair"><div>${label("Observed behavior")}<p>${h(item.problem)}</p></div>
        <div>${label("Correction")}<p>${h(item.change)}</p></div></div>
        <div>${label("Implementation and regression check")}${code(item.file+"\n"+item.test)}</div>
        <div>${tag(full ? fmt(item.cases)+" matching test"+(item.cases===1?"":"s")+" passed" : "Pending reconciliation",full?"good":"neutral")}</div>
      </div></details>`);
  };
  draw(0);
  switcher("main",draw);
}

function runtime() {
  const measurements=data.benchmarks.samples;
  const finalCpu=op=>{
    const row=data.corrected_times.samples["improvement."+op];
    return fx(row.old.cpu_ms.median)+" → "+fx(row.new.cpu_ms.median)+" ms";
  };
  const old=architecture.previous, now=architecture.current;
  main.innerHTML=intro("Runtime and efficiency",
    "The previous Discovery wheel and the first integrated Exchange wheel were installed separately with the same locked dependencies. These timings predate two corrections to setup and calibrated candidate selection. See Verification for the exact build hashes.")+
    `<div class="stack">
      ${panel(`<div class="row"><h2>Cost of 24 operations</h2>${toggles("Timing basis",["CPU time","Elapsed time"])}</div>
        <p class="note">Two blocks per wheel, six measured samples per operation. The first run in each block is excluded. Shorter bars are faster. The scale is independent for each row.</p>
        <div class="tools">
          <select id="timings" aria-label="Filter timing rows">${opts([["","All operations"],["primary","Five main operations"],["slower","Slower operations"],["faster","Faster operations"]])}</select>
          <button id="ranges" aria-pressed="false">Show min and max</button><button id="download">Save measurements</button>
        </div>
        <div id="timingTable"></div>
        <p class="note">Local Linux workloads on one pinned CPU. Medians vary with host load. The comparison does not measure provider or Internet latency.</p>`)}
      <div class="cols">
        ${panel(`<h2>What changed</h2>
          <p><strong>32 catalog findings.</strong> Each query resolves the issuer’s grants once. Lookup still checks for expiry and revocation on every new operation.</p>
          <p><strong>128 saved observations.</strong> A native library read validates and decodes each row once. Reads still inspect unrelated records to preserve integrity checks.</p>
          <p><strong>16 rounds.</strong> Checkpoints hash the exact bytes written. Sessions and discovery each performed 98 evaluator calls and charged $49 per run in both versions.</p>
          <p><strong>640 evaluations.</strong> The improvement run retained the same number of cases, calls and billed units. Replays made no new calls.</p>
          <p class="note">After the finalist change, the same comparison on the final wheel gave ${finalCpu("start")} to run and ${finalCpu("replay")} to replay. Each is the median CPU time across six fresh measurements per build.</p>`)}
        ${panel(`<h2>Remaining costs</h2>
          <p>For cheap evaluations the growing account can dominate computation. The 16-round discovery run still used about 2.75 seconds of CPU.</p>
          <p>Separating immutable history from the changing account could help. Any replacement must preserve atomic settlement, recovery and current grant checks.</p>
          <p>With one failed ticket out of three, recovery used four callbacks in the test that previously needed six. Calling an external provider still needs its own means of reconciling an interrupted request.</p>
          <div class="line"><a href="#evidence/map">Inspect module boundaries →</a></div>`)}
      </div>
      ${panel(`<div class="row"><h2>Package selection</h2>${tag("Same top 20","good")}</div>
        <p>One reader, local storage and loopback HTTP. Each comparison includes every matching release. The batched API returns up to 12 releases with their evidence at a time.</p>
        <div class="tablebox" tabindex="0" role="region" aria-label="Exchange scan performance">
        <table><thead><tr><th>Releases</th><th>Reports</th><th>Access</th><th>HTTP calls</th><th>SQL reads</th><th>Body bytes</th><th>Median ms</th></tr></thead>
          <tbody>${join(data.selection,s=>join([["separate_http","Separate reads"],["http","Batched API"],["embedded","Embedded"]],([k,name])=>{
            const v=s[k];return `<tr><th>${s.releases}</th><td>${s.reports}</td><td>${name}</td><td>${v.warmed_requests}</td><td>${v.warmed_selects}</td><td>${fmt(v.warmed_bytes)}</td><td>${fx(v.warmed_median_ms.wall)}</td></tr>`;
          }))}</tbody>
        </table></div>
        <p class="note">Five warm runs on artificial data. Response bytes exclude headers. SQL counts come from an additional instrumented read. The reference and the batch use the same candidate, ranking rules and studies.</p>`)}
      ${panel(`<h2>Static coupling</h2>
        <p>Direct internal module dependencies grew from ${fmt(old.possible)} to ${fmt(now.possible)}. The graph found no cycles among the ${fmt(now.eager)} possible module-level edges in this candidate.</p>
        <p>Including function-local imports, the largest mutually dependent group grew from ${old.all_cycles[0].length} to ${now.all_cycles[0].length} modules. Extracting a common decision about route prices, evidence and permission would simplify the next change to continuation. A possible cycle alone does not show a failure.</p>
        <div class="line"><a href="#evidence/map">Explore the source map →</a></div>`)}
    </div>`;
  let elapsed=false, ranges=false, shown;
  const draw=()=>{
    const filter=q("#timings").value;
    const unit=elapsed?"wall_ms":"cpu_ms";
    let faster=0;
    const ranks=Object.entries(measurements).map(([key,row])=>{
      const before=row.old[unit],after=row.new[unit];
      if (after.median<before.median) faster++;
      return {key,before,after,primary:row.primary,ratio:after.median/before.median};
    });
    shown=ranks.filter(r=>!filter || (filter==="primary" && r.primary) ||
      (filter==="slower" && r.ratio>1) || (filter==="faster" && r.ratio<1));
    const cell=a=>fx(a.median)+(ranges?`<br><small>${fx(a.min)} – ${fx(a.max)}</small>`:"");
    q("#timingTable").innerHTML=`<div class="row subheading"><p aria-live="polite"><strong>${shown.length} operations</strong> · ${faster} of 24 faster overall</p><small>Median ${elapsed?"elapsed":"CPU"} time in milliseconds</small></div>
      <div class="tablebox" tabindex="0" role="region" aria-label="Paired timing table"><table>
      <thead><tr><th>Operation</th><th>Discovery</th><th>Candidate</th><th>Change</th><th class="scale">Candidate over Discovery</th></tr></thead>
      <tbody>${join(shown,r=>{
        const cap=Math.max(r.after.median,r.before.median);
        return `<tr><th><code>${h(r.key)}</code></th><td>${cell(r.before)}</td><td>${cell(r.after)}</td>
        <td class="${r.ratio>1?"bad":"good"}">${signed((r.ratio-1)*100,1)}%</td>
        <td class="scale"><i style="width:${100*r.after.median/cap}%"></i><i style="width:${100*r.before.median/cap}%"></i></td></tr>`;
      })}</tbody></table></div>`;
  };
  draw();
  switcher("main",i=>{elapsed=!!i;draw();});
  q("#timings").oninput=draw;
  q("#ranges").onclick=e=>{
    ranges=!ranges;e.target.setAttribute("aria-pressed",String(ranges));
    e.target.textContent=ranges?"Hide min and max":"Show min and max";draw();
  };
  q("#download").onclick=()=>save("timings",{...data.benchmarks,samples:Object.fromEntries(shown.map(r=>[r.key,measurements[r.key]])),selection:data.selection,final_wheel_recheck:data.corrected_times});
}

function pilotPanel() {
  const {paired_decisions,exchange_issued,recipient_holds,terminal_batches}=data.pilot;
  return panel(`<div class="row"><h2>Does sharing beat local search?</h2>${tag(paired_decisions+" matched pairs","neutral")}</div>
    <p>Two policies had the same four methods and a $12.28 limit each. One screened on the recipient’s data. The other used a publisher’s screen, paid for a local trial and could hold the recommendation. Prices were simulated.</p>
    <div class="tools">
      <label>Subsequent uses <select id="horizon"><option value="128">128 uses</option><option value="2000" selected>2,000 uses</option></select></label>
      <label>Who can spread screening costs? <select id="spread">
        <option value="one_recipient">One recipient</option>
        <option value="eight_exchange_only">Only Exchange, eight recipients</option>
        <option value="eight_both_share">Both policies, eight recipients</option></select></label>
    </div>
    <div class="tablebox" tabindex="0" role="region" aria-label="Matched decision outcomes"><table>
    <thead><tr><th>Task and load</th><th>Local</th><th>Exchange</th><th>Difference</th><th>Wins / ties / losses</th><th>Net per recipient</th></tr></thead>
    <tbody id="studyRows" aria-live="polite"></tbody></table></div>
    <p class="note" id="sharingNote"></p>
    <p>Each row covers six pairs of investigations. Quality is the fraction of exact optimum achieved on fresh cases. Across ${fmt(terminal_batches)} paired test batches, both packing choices tied. After the scheduling shift, Exchange held every suggestion. The remaining budget allowed one fallback, which failed the development check. The local screen found the earliest-deadline rule each time.</p>
    <p>Across the ${paired_decisions} paid comparisons, ${exchange_issued} suggestions influenced the planner and ${recipient_holds} were held. Early stops cut simulated Exchange spend from the $294.72 limit to $290.22. Both arms pay for research, coordination, local evaluation, validation and terminal checks.</p>
    <details><summary>Uncertainty and interpretation</summary>
      <p>The 95% bounds shown below apply to the decisions already made. For a fresh investigation, six pairs per row leave the simultaneous bounds at −100 to +100 points. The adjusted sign test for shifted scheduling gives p = 0.125. These two generated workloads cannot establish a general benefit or loss.</p>
      <div id="studyBounds"></div>
      <p>Protocol, receipts and an independent verifier are in <code>docs/implementation/exchange/evidence/pilot.zip</code>. The pilot used the first integrated wheel. No host requested preparation.</p>
    </details>
    <div class="line"><a href="#priorities">Why a local reserve matters →</a></div>`);
}
function comparePolicies() {
  const cells=[["Packing · stable","packing_stable"],["Packing · shifted","packing_shifted"],
    ["Scheduling · stable","scheduling_stable"],["Scheduling · shifted","scheduling_shifted"]];
  const results=data.pilot.comparisons;
  const horizon=q("#horizon").value, spread=q("#spread").value;
  q("#studyRows").innerHTML=join(cells,([title,id])=>{
    const {quality,exchange_minus_local:gain,campaigns:c,net_usd}=results[id];
    const delta=net_usd[horizon][spread];
    const tone=n=>n<0?"bad":n>0?"good":"";
    return `<tr><th>${title}</th><td>${fx(quality.local*100)}%</td><td>${fx(quality.exchange*100)}%</td>
      <td class="${tone(gain)}">${signed(100*gain)} points</td><td>${c.wins} / ${c.ties} / ${c.losses}</td>
      <td class="${tone(delta)}">${delta<0?"−":delta>0?"+":""}$${fx(Math.abs(delta))}</td></tr>`;
  });
  q("#studyBounds").innerHTML=join(cells,([title,id])=>{
    const [lo,hi]=results[id].conditional_interval;
    return `<p class="metric-text"><strong>${title}</strong> · ${signed(lo*100)} to ${signed(hi*100)} points</p>`;
  });
  q("#sharingNote").textContent="Difference and net show Exchange minus local. Net uses $0.20 per full unit of quality, with the original choices held fixed. "+
    (spread==="eight_exchange_only"?"Only Exchange spreads research costs, saving $5.86 per recipient.":
     spread==="eight_both_share"?"The $5.86 savings cancel when both policies can reuse their screens.":
     "Each recipient pays the full screening cost.");
}

function reservePanel() {
  const study=data.reserve.populations;
  const result=study.mixed.reserve_minus.unreserved;
  const controls=[["Local screen","local"],["More publisher data","unreserved"],["Exchange + local reserve","reserve"]];
  return panel(`<div class="row"><h2>Keep funds for a local alternative</h2>${tag("Follow-up · 48 decisions","neutral")}</div>
    <p>The next study used fresh scheduling problems. Each policy could spend $22.18. Two policies protected $9.90 for a different local option after a paid statistical hold. The third spent that amount on 495 more publisher batches. The publisher always saw stable demand.</p>
    <div class="tablebox" tabindex="0" role="region" aria-label="Independent reserve study"><table>
    <thead><tr><th>Policy</th><th>Stable quality</th><th>Spend</th><th>Mixed quality</th><th>Spend</th><th>Mixed holds</th></tr></thead>
    <tbody id="reserveRows">${join(controls,([title,k])=>{
      const stable=study.stable.policies[k],mixed=study.mixed.policies[k];
      return `<tr><th>${title}</th><td>${fx(100*stable.mean_quality)}%</td><td>$${fx(stable.mean_spend)}</td>
        <td>${fx(100*mixed.mean_quality)}%</td><td>$${fx(mixed.mean_spend)}</td><td>${mixed.held} / 8</td></tr>`;
    })}</tbody></table></div>
    <p>The reserve recovered <strong>${signed(100*result.quality_delta)} points</strong> on average compared with more publisher data across eight mixed-load campaigns. Local screening alone matched the reserve in every mixed campaign and cost $9.90 less per decision. Under stable demand a single hold drove most of the 2.20-point difference.</p>
    <details><summary>What the follow-up can establish</summary>
      <p>The mixed load contained 80% urgent batches in expectation. Each policy saw the same 256 terminal batches per campaign. More screening could change the first suggestion. This tests the entire budget allocation.</p>
      <p>Reserve beat more publisher data in 8 of 8 mixed campaigns. The adjusted sign test gives p = ${result.bonferroni_sign_p}. The simultaneous 95% bounds for the mean across new campaigns are ${signed(100*result.campaign_interval[0])} to +100 points. The narrower bounds (+16.06 to +30.14) apply to the fixed decisions.</p>
      <p>The optional recipe in <code>evidence/reserve.zip</code> excludes the held method, accounts for actual spend and preserves direct verification. This study used the intermediate wheel. The recipe does not run by default.</p>
    </details>`);
}
function exchange() {
  const demo=data.demo;
  main.innerHTML=intro("libRSI Exchange",
    "One private registry can serve several of your applications. A separate public-read registry can collect reviewed contributions. Packages contain aggregate observations and constraints. Only the recipient controls local execution.")+
    `<div class="stack">
      ${panel(`<div class="row"><h2>Inside the repository</h2>${toggles("Captured screens",data.images.map(view=>view.label))}</div>
        <p class="note">Screens from the installed application using sample data. Use the buttons to change the view.</p>
        <figure class="screen"><img class="screenshot" id="screen" alt=""><figcaption id="caption" aria-live="polite"></figcaption></figure>`)}
      <div class="cols">
        ${panel(`<h2>One lesson, two recipients</h2>
          <div class="bands">
            <div><h3>Publish</h3><p>The first application compared sorting by value density with sorting by value. It measured <strong>${signed(demo.publisher_gain*100)} points</strong> of optimum on 512 generated packing problems. A separate curator approved disclosure.</p></div>
            <div><h3>North</h3><p>A fresh local trial gained <strong>${signed(demo.north_gain*100)} points</strong>. After approval, the discovery planner chose density first instead of value. Both search runs spent $4 at example prices.</p></div>
            <div><h3>East</h3><p>A different population produced <strong>${signed(demo.east_gain*100)} points</strong>. The adverse report blocked renewed use. The publisher reconciled a revoked grant, leaving zero visible releases.</p></div>
            <div><h3>Trust</h3><p>The two recipients belonged to the same organization. Both reports affected the decision. Neither counted toward an outside replication requirement.</p></div>
          </div>`)}
        ${panel(`<h2>Fresh comparison of the chosen rules</h2>
          ${studyChart()}
          ${join([["Uniform","uniform"],["One high-value item","one_large_item"]],([title,k])=>{
            const r=demo.paired_final[k];
            return `<p class="metric-text"><strong>${title}</strong> · ${r.wins} wins, ${r.ties} ties, ${r.losses} losses. Bounds ${signed(r.lower*100)} to ${signed(r.upper*100)}.</p>`;
          })}
          <p class="note line">The demonstration used 2,560 generated problems in five panels and $33.60 of simulated spending. An independent exact solver reproduced all five mean differences. The two discovery audits used different cases. Only the final paired panels compare both recommendations on the same cases.</p>`)}
      </div>
      ${panel(`<div class="row"><h2>When an outside report changes the decision</h2>${tag("Public-read · Loopback","neutral")}</div>
        <p>A separate application required at least one outside report. The publisher’s gain of ${signed(data.public.steps.offer.gain*100)} points alone left the package on hold. A separate reviewer controlled publication.</p>
        <div class="bands" id="publicProof">
          <div><h3>Outside result</h3><p>An independent application measured ${signed(data.public.steps.corroborate.gain*100)} points. Its report made a local trial eligible for funding. The reporting application could not count its own result as outside support.</p></div>
          <div><h3>Local approval</h3><p>The recipient measured ${signed(data.public.steps.use.gain*100)} points on fresh cases. After approval the planner tried density first. Each application paid $5.12 for its trial.</p></div>
          <div><h3>Restore</h3><p>The original server stopped. A new server restored the snapshot and log history. A fresh client process reopened the local journal and confirmed that the approval still applied.</p></div>
          <div><h3>Disagreement</h3><p>A second outside report measured ${signed(data.public.steps.dispute.gain*100)} points. The recipient’s next refresh disabled the suggestion. Withdrawal removed the listing.</p></div>
        </div>
        <p class="note">The final wheel ran with a standalone server on the same machine. All organizations, generated packing cases and prices are examples. No Internet deployment or outside organization took part.</p>`)}
      ${pilotPanel()}
      ${reservePanel()}
      ${panel(`<h2>Try the economics</h2><p>Illustration using the lower bound from one of the two final panels. Change a local assumption to see when a $5.12 trial could pay for itself.</p>
        <div class="tools">
          <label>Workload <select id="population"><option value="uniform">Uniform</option><option value="one_large_item">One high-value item</option></select></label>
          <label>Uses <input id="uses" type="number" min="1" max="1000000" step="1" value="100"></label>
          <label>Value per full unit ($) <input id="value" type="number" min="0" max="100000" step="any" value="1"></label>
          <label>Added cost per use ($) <input id="extra" type="number" min="0" max="1000" step="any" value="0.01"></label>
        </div>
        <div id="amount" aria-live="polite" class="line"></div>
        <p class="note">Illustration only. The actual policy checks every included study, compatibility, age, declared source, minimum gain, failures, breaches, costs, latency, permissions and local evidence. This calculator cannot approve a package.</p>`)}
      <div class="cols">
        ${panel(`<h2>Conditions for use</h2><p>The default accepts recorded cases. Generated and simulated evidence need explicit opt-in. An unknown version, missing feature, hidden report or local veto can block use.</p>
          <p>A paid comparison needs fresh independent groups and local implementations of both methods. The owner must approve the trial before the planner may change order. Only eligible peer methods at equal or lower cost can move ahead.</p>
          <p>Remote changes take effect on refresh. The lease defaults to 30 seconds and expires within 60. Publishers must send withdrawals or wait for expiry. Prior downloads cannot be recalled.</p>`)}
        ${panel(`<h2>Run a demonstration</h2>
          <p>In a fresh Python 3.12–3.14 environment, from the source checkout</p>
          ${code("python -m pip install '.[server]'\npython -m librsi.exchange demo sample.sqlite\npython -m librsi.exchange serve sample.sqlite")}
          <p class="note">Open http://127.0.0.1:8700 on the same machine. The sample uses public-read data. Use a separate new database with <code>init</code> for private work.</p>
          <p>A dedicated server bundle uses 14 web dependencies. See the bundle’s README, <code>docs/exchange.md</code> and <code>docs/exchange-operations.md</code>. No public service is running.</p>`)}
      </div>
    </div>`;
  const show=i=>{
    const shot=data.images[i];
    q("#screen").src=shot.src;
    q("#screen").alt=shot.alt;
    q("#caption").textContent=shot.alt+" · Chromium · sample data";
    q(".screen").classList.toggle("phone",shot.label==="Phone");
  };
  show(0);switcher("main",show);
  function calculate() {
    const out=q("#amount");
    if ([...main.querySelectorAll("input")].some(input=>!input.value || !input.validity.valid)) {
      out.textContent="Enter a whole number of uses and nonnegative prices within the field limits.";return;
    }
    const lower=demo.paired_final[q("#population").value].lower;
    const margin=lower*q("#value").valueAsNumber-q("#extra").valueAsNumber;
    const net=margin*q("#uses").valueAsNumber-5.12;
    const decision=lower<=0 ? "Hold · adverse result" : net>0 ? "Positive scenario" : "Hold · no surplus";
    const cash=x=>(x<0?"−":"")+"$"+fx(Math.abs(x));
    out.innerHTML=`<div class="group">${tag(decision,net>0?"good":"warn")}<strong>${cash(net)} after trial</strong>
      <span>${cash(margin)} per use</span><span>${margin>0 ? "Break-even at "+fmt(Math.ceil(5.12/margin))+" uses" : "No break-even at this margin"}</span></div>`;
  }
  for(const control of main.querySelectorAll("input,#population")) control.oninput=calculate;
  for(const control of main.querySelectorAll("#horizon,#spread")) control.oninput=comparePolicies;
  comparePolicies();
  calculate();
}

function legacy(arg, value) {
  const countsByBlock=Object.entries(blocks).sort(([a],[b])=>Number(a.slice(1))-Number(b.slice(1)));
  const container=q("#trace");
  container.innerHTML=`<div class="stack">
    ${panel(`<div class="row"><h2>Original program</h2>${tag("51 blocks · 27 waves · 127 dependencies","neutral")}</div>
      <p>361 historical statuses were verified. E2E-009 remains inconclusive. Each entry links its requirement to a representative line on the candidate and retains its original evidence class.</p>
      <div class="space">${grades()}</div>
      <div class="tools">
        <input id="search" type="search" aria-label="Search original requirements" placeholder="Search ID, objective, file or test">
        <select id="block" aria-label="Block"><option value="">All blocks</option>${opts(countsByBlock.map(([key,v])=>[key,key+" · "+v.name]))}</select>
        <select id="grade" aria-label="Original evidence"><option value="">All evidence</option>${opts(evidenceOrder.map(k=>[k,evidenceNames[k]]))}</select>
        <select id="status" aria-label="Historical status or input change"><option value="">All statuses</option><option value="inconclusive">Inconclusive</option><option value="verified">Verified</option><option value="changed">Changed inputs</option></select>
        <button id="reset">Reset</button>
      </div>
      <p class="note line">Test counts overlap. Matching a file or executing a line cannot establish that a particular criterion passed. Acceptance text and assessments refer to the original program. AUD-007 now also has offline build-contract checks using stub commands.</p>`)}
    <div id="blockDetail" hidden></div>
    <div class="row subheading"><h3 id="hits" aria-live="polite"></h3><button id="download">Save matching JSON</button></div>
    <div class="list" id="matched"></div></div>`;
  if(arg==="grade" && evidenceOrder.includes(value)) q("#grade").value=value;
  if(arg==="task" && Object.hasOwn(requirements,value)) q("#search").value=value;
  const rows=countsByBlock.flatMap(([block,group])=>group.items.map(key=>({id:key,...requirements[key]})));
  let filtered=[];
  const draw=()=>{
    const term=q("#search").value, block=q("#block").value, grade=q("#grade").value, status=q("#status").value;
    filtered=rows.filter(row=>(!block||row.block===block) && (!grade||row.evidence_class===grade)
      && (!status||row.register_status===status || (status==="changed" && row.changed_inputs.length)) && query(row,term));
    const group=blocks[block], detail=q("#blockDetail");
    detail.hidden=!group;
    if(group) detail.innerHTML=panel(`<div class="row"><h3>${block} · ${h(group.name)}</h3>${tag("Wave "+group.wave)}</div>
      <p>${h(group.scope)}</p><p class="note">Prerequisites · ${h(group.depends_on.join(", ")||"None")}</p>`);
    q("#hits").textContent=filtered.length+" of 362 requirements";
    q("#matched").innerHTML=join(filtered,row=>{
      const group=blocks[row.block];
      return `<details ${filtered.length===1?"open":""}>
        <summary>${tag(row.id,row.register_status==="inconclusive"?"warn":"")}<span class="fix-count">${row.block}</span>
          <span class="name">${h(row.feature)}</span>${tag(evidenceNames[row.evidence_class],"neutral")}</summary>
        <div class="detail">
          <div class="group">${tag(row.register_status,row.register_status==="verified"?"good":"warn")}
            <b>${h(group.name)}</b><small>Wave ${group.wave} · ${h(row.owner)} · ${h(row.priority)}</small>
          </div>
          <div>${label("Acceptance criterion")}<p>${h(row.acceptance)}</p></div>
          <div>${label("Review of the original evidence")}<p>${h(row.assessment)}</p>
            ${row.experimental_outcome?`<p>${h(row.experimental_outcome)}</p>`:""}
          </div>
          <div class="pair">
            <div>${label("Candidate reference")}${code(row.candidate_ref)}
              <p class="note">${full ? h(row.line_status)+" · "+row.candidate_cases+" matching or illustrative tests" : "Candidate reconciliation pending"}</p></div>
            <div>${label("Historical reference")}${code(row.implementation_ref)}<p class="note">${h(row.register_ref)}</p></div>
          </div>
          <div>${label("Historical verification")}<p>${h(data.grades[row.evidence_class])}.</p>
            ${code(row.recorded_verification)}
            ${row.illustrative_executed_cases.length?code(row.illustrative_executed_cases.join("\n")):""}
          </div>
          ${row.changed_inputs.length?`<div>${label("Changed source inputs")}${code(row.changed_inputs.join("\n"))}</div>`:""}
          <div>${label("Original artifacts")}${code(row.artifacts.join("\n"))}</div>
        </div></details>`;
    }) || blank("requirements");
  };
  for(const b of container.querySelectorAll("[data-grade]")) b.onclick=()=>{
    q("#grade").value=b.dataset.grade;draw();
  };
  q("#download").onclick=()=>save("requirements",{definitions:data.grades,requirements:filtered});
  filterTools(draw);draw();
}

function delivery() {
  const items=program.items;
  q("#trace").innerHTML=`<div class="stack">
    ${panel(`<div class="row"><h2>Review and Exchange</h2>${tag("12 tasks · 7 waves · 20 dependencies","neutral")}</div>
    <p>Tasks in each row could run in parallel once their prerequisites passed. Choose an ID to open its acceptance record. Selectors can cover the same tests in several tasks.</p>
    <div class="space">${join(Array.from({length:7},(_,i)=>i+1),wave=>
      `<div class="wave"><strong>Wave ${wave}</strong><div class="group">${join(items.filter(row=>row.wave===wave),row=>
        `<button data-item="${row.id}">${h(row.id)} <span class="note">← ${h(row.depends_on.join(" + ")||"Start")}</span></button>`)}</div></div>`)}
    </div>`)}
    <div class="row subheading"><h3>Acceptance records</h3><button id="download">Save register</button></div>
    <div class="list">${join(items,item=>
      `<details id="task-${item.id}"><summary>${tag(item.id)}<span class="name">${h(item.title)}</span>${tag(item.status.replaceAll("_"," "),item.status==="verified"?"good":"warn")}</summary>
      <div class="detail">
        <div class="group"><b>${h(item.owner)}</b><small>Wave ${item.wave} · Prerequisites ${h(item.depends_on.join(", ")||"none")}</small></div>
        <div class="pair"><div>${label("Scope")}<p>${h(item.scope)}</p></div><div>${label("Acceptance")}<p>${h(item.acceptance)}</p></div></div>
        <div>${label("Limits")}<p>${h(item.limit)}</p></div>
        <div>${label("Implementation")}${code(item.sources.join("\n"))}</div>
        <div class="pair"><div>${label(full?item.case_count+" cases in linked files":"Linked tests")}${code(item.tests.join("\n"))}</div>
        <div>${label("Evidence files")}${code(item.results.join("\n"))}</div></div>
      </div></details>`)}
    </div></div>`;
  for(const b of main.querySelectorAll("[data-item]")) b.onclick=()=>{
    const el=document.getElementById("task-"+b.dataset.item);
    el.open=true;el.querySelector("summary").focus();el.scrollIntoView({block:"start"});
  };
  q("#download").onclick=()=>save("review-register",program);
}
function modules() {
  const now=architecture.current;
  const names=Object.keys(now.areas);
  const linked=now.all_cycles[0];
  q("#trace").innerHTML=`<div class="stack">
    ${metrics([[now.modules,"Runtime modules"],[fmt(now.lines),"Python source lines"],[fmt(now.eager),"Module-level edges"],[fmt(now.possible-now.eager),"Additional local edges"]])}
    ${panel(`<h2>Module dependencies</h2>
      <p>This graph counts explicit internal imports. It excludes type-only blocks, dynamic imports and implicit package initialization. A deferred edge represents an import possible within a function. Code size includes comments and blank lines.</p>
      <p>The exchange imports selected host contracts. Other packages use discovery’s method advice interface without importing the exchange. The largest mutually dependent group with local imports includes ${linked.length} discovery and session modules.</p>
      <div class="tools">
        <input id="search" type="search" aria-label="Search module path" placeholder="Search a source path">
        <select id="area" aria-label="Source area"><option value="">All areas</option>
          ${opts(names.map(name=>[name,name+" · "+now.areas[name].modules+" modules"]))}
        </select>
        <select id="scope" aria-label="Dependency filter">${opts([["","All modules"],["cycle","Largest connected group"],["common","At least 20 importers"],["long","Over 700 lines"]])}</select>
        <button id="reset">Reset</button>
      </div><div id="areaDetail" class="line"></div>`)}
    <div class="row"><h3 id="hits" aria-live="polite"></h3><button id="download">Save complete map</button></div>
    <div class="list" id="matched"></div></div>`;
  const draw=()=>{
    const term=q("#search").value.toLowerCase().trim(), area=q("#area").value, scope=q("#scope").value;
    const matches=Object.entries(now.sources).filter(([name,row])=>
      (!area || row.area===area) && (row.path.toLowerCase().includes(term) || name.includes(term)) &&
      (!scope || (scope==="cycle"&&linked.includes(name)) || (scope==="common"&&row.users.length>=20) || (scope==="long"&&row.lines>700)));
    const stats=now.areas[area];
    const coverage=area?full?.packages[area]:full?.coverage;
    const title=area||"All areas", names=stats?Object.keys(stats.imports).join(", "):"";
    q("#areaDetail").innerHTML=`<div class="row"><b>${h(title)} · ${fmt((stats||now).lines)} lines</b>
      ${coverage ? tag(fx(coverage.percent)+"% line and branch coverage","neutral") : ""}</div>
      ${stats ? `<p class="note">Imports from ${h(names||"no other area")} · Imported by ${h(Object.keys(stats.imported_by).join(", ")||"no other area")}</p>`:""}`;
    q("#hits").textContent=matches.length+" of "+now.modules+" modules";
    const links=(list,desc)=>`<div>${label(desc+" · "+list.length)}${list.length?code(list.join("\n")):"<p>None</p>"}</div>`;
    q("#matched").innerHTML=join(matches,([name,row])=>
      `<details><summary><span class="name module"><code>${h(name)}</code></span>
        <span class="fix-count">${fmt(row.lines)} lines</span>${tag(row.users.length+" importers","neutral")}</summary>
      <div class="detail">
        <p>${h(row.path)}</p>
        <div class="pair">${links(row.imports,"Module-level")}${links(row.deferred,"Deferred only")}</div>
        ${links(row.users,"Imported by")}
      </div></details>`) || blank("modules");
  };
  q("#download").onclick=()=>save("architecture",{...architecture,coverage:full?.packages});
  filterTools(draw);draw();
}

function verification() {
  const cov=full?.coverage;
  const hashes=(name,entries)=>panel(`<h3>${name}</h3>${code(join(Object.entries(entries),([k,v])=>v+"  "+k+"\n").trimEnd())}`);
  q("#trace").innerHTML=`<div class="stack">
    ${cov?metrics([[fmt(full.passed),"Passes across runs"],[fmt(full.additional),"Added test cases"],[fmt(cov.modules),"Covered module files"],[fx(cov.percent)+"%","Combined coverage"]]):""}
    <div class="cols">
      ${panel(`<h2>Candidate validation</h2>
       ${cov?`<p>On Python 3.12.14 the initial run had <strong>${fmt(full.initial_passed)} passes and two failures</strong>, with ${fx(full.initial_coverage.percent)}% coverage. We ran 25 preparation checks and 20 selection checks including eight new cases. Both original failures also passed together on the installed final wheel.</p><p>The combined results include all ${fmt(full.previous)} older cases. One parameter number changed. Its input and assertion match the archive. We reused unchanged inputs without a second full run.</p><p>The combined coverage replaces both corrected modules with their focused measurements. That counts ${fmt(cov.covered_lines)} of ${fmt(cov.num_statements)} statements and ${fmt(cov.covered_branches)} of ${fmt(cov.num_branches)} branch exits. The required combined minimum was 90%.</p>`:"<p>Full validation pending.</p>"}
       <p>Each of Python 3.13 and 3.14 had 231 distinct cases across four focused runs of 153, 88, 8 and 10 cases. The last two covered the respective corrections.</p>
       <p>The separate server bundle ran on 3.12.14, 3.13.5 and 3.14.10. The initial installed distribution and final server bundle passed the Chromium review on 3.12.</p>`)}
      ${panel(`<h2>Installed scenarios</h2>
       <p>Simulated support accuracy improved from 80% to 90%. The target was met early. The investigation continued until diminishing returns at $83, then paused. A $13 approved extension took total spend to $96. A tail latency regression failed its independent check.</p>
       <p>The mathematical workload qualified an exact quadratic fit. A separate overfit candidate was rejected. The supported integer selector change cut mean comparisons from 80.2 to 23, passed 20 checks and was rolled back on a disposable copy.</p>
       <p>Python, CLI, HTTP and MCP agreed on the exercised decisions.</p>`)}
    </div>
    ${panel(`<div class="row"><h2>What remains unproven</h2><a href="#evidence/task/E2E-009">Open E2E-009 →</a></div>
      <p>The earlier seven-domain study included 18 planned contrasts. Four favored the study arm over the designated alternative, six met equivalence criteria and eight were inconclusive. It established no general advantage over direct adaptive search.</p>
      <p>Original source inventories were reconstructed to recheck the historical results. Scores describe those experiments. Workloads were not rerun to claim a new effect for the candidate.</p>`)}
    ${hashes("Candidate builds · SHA-256",data.builds.first)}
    ${hashes("Server-only bundle · SHA-256",{"librsi-exchange.pyz":data.host.archive,"requirements.txt":data.host.requirements})}
    ${hashes("Intermediate builds · Reserve study",data.preparation_builds.first)}
    ${hashes("Integrated builds · Full run and first pilot",data.integrated_builds.first)}
    ${hashes("Previous builds · SHA-256",data.builds.previous)}
    ${panel(`<h3>Reconcile from source</h3>
      <p>In the supplied source bundle use Python 3.12 and the development environment for historical scorecards. This verifies recorded evidence without repeating the experiments.</p>
      ${code("python -IB docs/implementation/exchange/verify.py --dist ../dist --server ../server --outcomes")}
      <p class="note">The ${fmt(data.inputs)} candidate inputs exclude this review and its output files. Their inventory SHA-256 is</p>${code(data.builds.inputs)}`)}
  </div>`;
}
function evidence(arg,value) {
  const index=Math.max(0,["","delivery","map","checks"].indexOf(arg));
  main.innerHTML=intro("Evidence explorer",
    "Search requirements, inspect the additional work, trace imports or check the release. Paths refer to the source tree in the implementation bundle.")+
    `<div id="views">${toggles("Evidence section",["362 requirements","12 new tasks","310 modules","Verification"],index)}</div><div class="space" id="trace"></div>`;
  switcher("#views",i=>{location.hash=["evidence","evidence/delivery","evidence/map","evidence/checks"][i];});
  [legacy,delivery,modules,verification][index](arg,value);
}
function priorities() {
  main.innerHTML=intro("Where to invest next",
    "Measure the incremental value of shared learning before expanding automated use. These recommendations are proposals. Each includes a concrete way to judge the result.")+
  `<div class="stack">${join(program.opportunities,rec=>panel(`<div class="row">
      <h2>${h(rec.rank)}. ${h(rec.title)}</h2>
      <div class="group">${tag(rec.impact)}${tag(rec.effort,"neutral")}</div></div>
      <p>${h(rec.reason)}</p>
      <div class="line">${label("Proposed test")}<p>${h(rec.experiment)}</p></div>`))}
    <div class="row"><small>These seven proposals are outside the completed implementation register.</small><button id="download">Save proposals</button></div>
  </div>`;
  q("#download").onclick=()=>save("proposals",program.opportunities);
}
function route() {
  const [type,arg,value]=location.hash.slice(1).split("/");
  const pages={overview,findings,runtime,exchange,evidence,priorities};
  const active=Object.hasOwn(pages,type)?type:"overview";
  for(const a of document.querySelectorAll("nav a")) {
    if(a.hash==="#"+active) a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  }
  pages[active](arg,value);
  document.title=q("h1").textContent+" · libRSI";
  if (location.hash) main.focus({preventScroll:true});
  window.scrollTo(0,0);
}
q("#skip").onclick=e=>{e.preventDefault();main.focus();};
document.addEventListener("click",e=>{
  const a=e.target.closest("a[href^='#']");
  if (a && a.hash===location.hash && a.id!=="skip") {e.preventDefault();route();}
});
q("#draft").hidden=Boolean(full);
window.addEventListener("hashchange",route);
route();
