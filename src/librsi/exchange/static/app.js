"use strict";

// All network content is plain data. Only local constants can select icons,
// DOM actions or style tokens. The access key exists in memory for this tab.
const $ = (selector, node = document) => node.querySelector(selector);
const $$ = (selector, node = document) => Array.from(node.querySelectorAll(selector));
const html = value => String(value).replace(/[&<>"']/g, mark => (
  {"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"}[mark]
));
const paths = {
  book: "M12 6C8 3 5 3 2 4.5v15c3-1.5 6-1.5 10 1.5 4-3 7-3 10-1.5v-15C19 3 16 3 12 6v15",
  search:"M17.5 10.5a7 7 0 1 1-14 0 7 7 0 0 1 14 0ZM16 16l5 5",
  key:"M14 13a5.5 5.5 0 1 0-3-3L2 19v3h5v-3h3v-3Z M17 7h.01",
  lock:"M7 11V7a5 5 0 0 1 10 0v4 M4 11h16v10H4Z M12 15v2",
  plus:"M12 5v14M5 12h14",
  filter:"M3 7h5m4 0h9M3 17h9m4 0h5 M12 7a2 2 0 1 1-4 0 2 2 0 0 1 4 0M16 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0",
  right:"m9 5 7 7-7 7", left:"m15 5-7 7 7 7", down:"m5 9 7 7 7-7", x:"M5 5l14 14M5 19 19 5",
  globe:"M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M3 12h18M12 3C6 8 6 16 12 21 18 16 18 8 12 3Z",
  stack:"m12 2 10 5-10 5L2 7Zm-10 10 10 5 10-5M2 17l10 5 10-5",
  route:"M6 8v8m0 0 12-8m0 0v7m-3 3a3 3 0 1 0 6 0 3 3 0 1 0-6 0M3 5a3 3 0 1 0 6 0 3 3 0 1 0-6 0M3 19a3 3 0 1 0 6 0 3 3 0 1 0-6 0M15 5a3 3 0 1 0 6 0 3 3 0 1 0-6 0",
  math:"M19 7V4H5l8 8-8 8h14v-3",
  spark:"M12 3l2.3 6.7L21 12l-6.7 2.3L12 21l-2.3-6.7L3 12l6.7-2.3ZM4 2v4M2 4h4M19 18v4m-2-2h4",
  chat:"M4 4h16a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1h-9l-6 4v-4H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1Zm4 5h8m-8 4h5",
  pulse:"M2 12h5L10 3l4 18 3-9h5",
  graph:"M3 4v16h18M7 15l4-5 4 2 5-7m-5 0h5v5",
  cube:"m12 2 9 5v10l-9 5-9-5V7ZM3 7l9 5 9-5M12 12v10M8 5l9 5",
  copy:"M9 9h12v12H9ZM5 15H3V3h12v2",
  arrow:"M4 12h16m-7-7 7 7-7 7", check:"m5 12 4 4L20 5",
  info:"M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 11v5m0-9v.2",
  alert:"M12 3 1 21h22ZM12 10v4m0 3v.2", download:"M12 2v13m-5-5 5 5 5-5M3 15v6h18v-6",
  user:"M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M5 21v-3a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v3",
};
const icon = name => `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor"
  stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
$$("i[data-icon]").forEach(node => { node.outerHTML = icon(node.dataset.icon); });
const families = new Map([
  ["retrieval",["stack",""]],["language-models",["spark","violet"]],
  ["optimization",["math","green"]],["search",["route","amber"]],
  ["support",["chat","pink"]],["operations",["pulse","cyan"]],["training",["graph","violet"]]
]);
function badge(family) {
  const [shape, color] = families.get(family) || ["cube",""];
  return `<span class="badge ${color}" aria-hidden="true">${icon(shape)}</span>`;
}
const pretty = value => html(value.replaceAll(/[_-]/g," ").replace(/^./, c => c.toUpperCase()));
const num = (value, places=1) => value && Math.abs(value)<10**(-places)
  ? value.toPrecision(2) : value.toLocaleString("en-US",{maximumFractionDigits:places});
const date = seconds => new Date(seconds*1000).toLocaleDateString("en-US",{month:"short", day:"numeric", year:"numeric", timeZone:"UTC"});
const signed = value => value === 0 ? "" : value > 0 ? "+" : "−";
const money = (value, places=4) => value === null ? "—" : `${value < 0 ? "−" : ""}$${num(Math.abs(value),places)}`;
const gainClass = value => value > 0 ? "positive" : value < 0 ? "negative" : "";
function units(task) {
  return (task.minimum === 0 && task.maximum === 1 && task.unit === "fraction")
    ? {scale:100, unit:"pp"} : {scale:1, unit:task.unit};
}
function gain(value, task) {
  const {scale,unit} = units(task);
  const display = Math.abs(value)*scale;
  const formatted = display && display < 0.01 ? display.toPrecision(2) : num(display,scale===1?3:2);
  return `${signed(value)}${formatted} ${html(unit)}`;
}
const state = {
  token:null, identity:null, view:"published", page:null, cursors:[null], release:null,
  selected:null, tab:"evidence", listTurn:0, detailTurn:0, notice:null
};
const narrow = window.matchMedia("(max-width: 900px)");
const role = () => state.identity?.member?.role || "guest";
const actor = () => state.identity?.member?.actor;
const destination = () => {
  const {id,visibility} = state.identity.registry;
  return `exchange.${visibility}.${id}`;
};
const serialize = data => JSON.stringify(data,null,2);
const show = (selector, visible=true) => $(selector).hidden=!visible;
function tell(message) {
  clearTimeout(state.notice);
  $("#notice").textContent=message;
  show("#notice");
  state.notice=setTimeout(()=>show("#notice",false),3500);
}
async function copy(value) {
  try {
    await navigator.clipboard.writeText(value);
    tell("Copied to clipboard");
  } catch {
    dialog("Copy this value",`<div class="form"><textarea readonly aria-label="Copy this value">${html(value)}</textarea></div>`);
    $("#modal textarea").select();
  }
}
const wire = new WeakMap();
async function api(path, body, token=state.token, original=null) {
  const headers = {Accept:"application/json"};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body) headers["Content-Type"]="application/json";
  if (state.identity && path!=="/registry") headers["X-LibRSI-Destination"]=destination();
  const response = await fetch("/v1"+path,{
    headers, method:body?"POST":"GET", body:original??(body?JSON.stringify(body):undefined),
    redirect:"error",mode:"same-origin",credentials:"omit",cache:"no-store",
    signal:AbortSignal.timeout(15000),
  });
  const raw = await response.text();
  const data = JSON.parse(raw);
  if (data && typeof data==="object" && data.package) wire.set(data,raw);
  if (!response.ok) {
    const error = new Error(data.error||"Could not complete the request.");
    error.status=response.status;
    throw error;
  }
  return data;
}
function dialog(title,content) {
  $("#modal-title").textContent=title;
  $("#modal-body").innerHTML=content;
  $("#modal-error").textContent="";
  if (!$("#modal").open) $("#modal").showModal();
  $("#modal").scrollTop=0;
}
const closeDialog = () => $("#modal").close();
$("#close").onclick=closeDialog;
$("#modal").addEventListener("close",()=>$("#modal-body").replaceChildren());
function formAction(selector,handler) {
  const form=$(selector);
  form.onsubmit=async event=>{
    event.preventDefault();
    const error=$(".error",form) || $("#modal-error");
    error.textContent="";
    const button=$("button[type=submit]",form);
    button.disabled=true;
    try { await handler(new FormData(form)); }
    catch (e) {
      error.textContent=e.message;
      error.scrollIntoView({block:"nearest"});
    } finally { button.disabled=false; }
  };
}
function section(name) {
  for (const key of ["locked","library","loading","offline"]) show("#"+key,key===name);
}
function reset() {
  clearTimeout(timer);
  state.selected=null;
  state.release=null;
  state.cursors=[null];
  state.page=null;
  state.listTurn++;
  state.detailTurn++;
  $("#query").value="";
  $("#family").value="";
  $("#list").replaceChildren();
  $("#detail").replaceChildren();
  $("#stats").replaceChildren();
  document.body.classList.remove("showing");
}
async function start(identity=null) {
  show("#notice",false);
  reset();
  section("loading");
  try {
    state.identity=identity||await api("/registry");
  } catch (e) {
    state.identity=null;
    state.token=null;
    $("#connect").innerHTML=icon("key")+"Connect";
    $("#problem").textContent=e.message;
    section(e.status===401?"locked":"offline");
    return;
  }
  const info=state.identity.registry;
  show("#example", info.sample);
  show("#mobile-example",info.sample);
  show("[data-view=mine]",role()==="contributor");
  show("[data-view=pending]",role()==="curator");
  $("#registry").innerHTML=`${icon(info.visibility==="private"?"lock":"globe")} ${html(info.name)} · ${pretty(info.visibility)}`;
  $("#connect").innerHTML=actor()?icon("user")+html(actor()):icon("key")+"Connect";
  $("#add").innerHTML=icon("plus")+"Submit package";
  show("#add", ["guest","contributor"].includes(role()));
  section("library");
  await changeView("published");
}
async function changeView(view) {
  state.view=view;
  reset();
  $$("[data-view]").forEach(button=>{
    if (button.dataset.view===view) button.setAttribute("aria-current","page");
    else button.removeAttribute("aria-current");
  });
  $("#headline").textContent=({published:"Package registry",pending:"Review queue",mine:"My packages"})[view];
  await loadPage();
}
function listEntry(item) {
  const p=item.package, task=p.workload;
  const warning=item.adverse>0 || item.retracted>0;
  return `<button class="entry columns" data-root="${item.root}">
    <span class="package">${badge(task.family)}
      <span><strong class="ellipsis">${html(p.title)}</strong>
        <span class="meta">
          <span class="ellipsis">${html(item.publisher)}</span>
          <span class="dot"></span><span class="family-name ellipsis">${pretty(task.family)}</span>
          ${item.state==="pending"?'<span class="tag sample">Pending</span>':""}
        </span>
      </span>
    </span>
    <span class="metric ${gainClass(p.evidence.gain)}">${gain(p.evidence.gain,task)}</span>
    <span>${num(p.evidence.groups)}</span>
    <span class="${warning?"adverse":""}" title="${warning?"Adverse or retracted evidence":"Other studies"}">${warning?icon("alert"):""}${item.reports}</span>
    ${icon("right")}
  </button>`;
}
function listStats(page) {
  const counts=[[page.total,"package"],[page.publishers,"publisher"],[page.replications,"report"]];
  return counts.map(([n,word])=>`<span>${num(n)} ${word}${n===1?"":"s"}</span>`).join('<span class="dot"></span>');
}
async function loadPage(preferred=null,open=false) {
  const turn=++state.listTurn;
  const args=new URLSearchParams({view:state.view,limit:"10"});
  const filter=$("#family").value;
  if (filter) args.set("family",filter);
  if ($("#query").value.trim()) args.set("q",$("#query").value.trim());
  if (state.cursors.at(-1)) args.set("before",state.cursors.at(-1));
  $("#list").setAttribute("aria-busy","true");
  try {
    const page=await api("/packages?"+args);
    if (turn!==state.listTurn) return;
    state.page=page;
    $("#stats").innerHTML=`<div class="statline">${listStats(page)}</div>`;
    const all=[...new Set([filter,...page.families].filter(Boolean))].sort();
    $("#family").innerHTML='<option value="">All families</option>'+all.map(f=>`<option value="${html(f)}">${pretty(f)}</option>`).join("");
    $("#family").value=filter;
    $("#list").innerHTML=page.items.map(listEntry).join("");
    $("#list").removeAttribute("aria-busy");
    show("#pages",state.cursors.length>1||Boolean(page.before));
    $("#page").textContent=`Page ${state.cursors.length}`;
    $("#previous").disabled=state.cursors.length<=1;
    $("#next").disabled=!page.before;
    show("#inspect",page.items.length>0||Boolean(preferred));
    if (!page.items.length) {
      state.detailTurn++;
      $("#list").innerHTML=`<div class="centered">${icon("cube")}<h2>${args.has("q")||filter?"No matches":"No packages here yet"}</h2>
        <p>${args.has("q")||filter?"Try a different family or search term.":state.view==="pending"?"No submissions are waiting for review.":"Approved contributions will appear in this collection."}</p>
        <button id="clear" class="button">${args.has("q")||filter?"Clear filters":"Refresh"}</button></div>`;
      $("#clear").onclick=()=>changeView(state.view);
    }
    const selected=preferred||page.items[0]?.root;
    if (selected) await selectPackage(selected,open);
    else {
      state.release=null;
      state.selected=null;
      $("#detail").replaceChildren();
    }
  } catch (e) {
    if (turn===state.listTurn) {
      $("#problem").textContent=e.message;
      section("offline");
    }
  }
}

async function selectPackage(root,open=true,pane="evidence") {
  const turn=++state.detailTurn;
  state.selected=root;
  state.release=null;
  $$(".entry").forEach(node=>{
    const active=node.dataset.root===root;
    node.classList.toggle("selected",active);
    if (active) node.setAttribute("aria-current","true");
    else node.removeAttribute("aria-current");
  });
  if (open && narrow.matches) {
    document.body.classList.add("showing");
    window.scrollTo(0,0);
    $("#inspect").focus({preventScroll:true});
  }
  // An in-flight change must not leave a previous release's controls active.
  const detail=$("#detail");
  detail.setAttribute("aria-busy","true");
  detail.replaceChildren();
  const progress=setTimeout(()=>{
    if (turn===state.detailTurn) detail.innerHTML='<div class="centered" role="status">Loading package…</div>';
  },160);
  try {
    const release=await api("/packages/"+root);
    if (turn!==state.detailTurn) return;
    state.release=release;
    renderInspector(pane);
  } catch (e) {
    if (turn!==state.detailTurn) return;
    $("#detail").innerHTML=`<div class="centered"><h2>Package unavailable</h2><p>${html(e.message)}</p>
      <button id="refresh" class="button">Refresh results</button></div>`;
    $("#refresh").onclick=()=>changeView(state.view);
  } finally {
    clearTimeout(progress);
    if (turn===state.detailTurn) detail.removeAttribute("aria-busy");
  }
}
function renderInspector(pane) {
  const release=state.release, p=release.package;
  const status=release.state==="published"?"":`<span class="tag sample">${pretty(release.state)}</span>`;
  $("#detail").innerHTML=`<div class="detail-header">
    <div class="row">
      <div class="package">${badge(p.workload.family)}
        <div><h2>${html(p.title)}</h2>
          <div class="subtitle">${html(release.publisher)} / ${html(p.name)}</div>
        </div>
      </div>
      <span class="version">v${p.version}</span>
    </div>
    <p class="lead">${html(p.summary)}</p>${status}
    <div class="tabs" role="group" aria-label="Package information">
      <button data-pane="evidence">Evidence</button>
      <button data-pane="fit">Fit check</button>
      <button data-pane="details">Details</button>
    </div>
  </div>
  <div class="panel stack" id="panel"></div>`;
  $$("[data-pane]").forEach(button=>button.onclick=()=>displayPane(button.dataset.pane));
  displayPane(pane);
}
function displayPane(pane) {
  state.tab=pane;
  $$("[data-pane]").forEach(button=>button.setAttribute("aria-pressed",button.dataset.pane===pane));
  const target=$("#panel");
  target.replaceChildren();
  ({evidence:renderEvidence,fit:renderFit,details:renderDetails})[pane](target,state.release);
}
const infoList = pairs => `<dl class="details-list">${pairs.map(([k,v])=>`<dt>${html(k)}</dt><dd>${html(v)}</dd>`).join("")}</dl>`;
const action = (name,title,appearance="") => `<button class="button small ${appearance}" data-action="${name}">${title}</button>`;
function permissions(release) {
  const own=actor()===release.publisher && role()==="contributor";
  const reviewer=role()==="curator";
  const internal=state.identity.member?.organization===release.organization;
  const canReport=role()==="contributor" && !own && (!internal||state.identity.registry.visibility==="private");
  const reported=release.replications.some(entry=>internal
    ? entry.actor===actor() : entry.organization===state.identity.member?.organization);
  let actions="";
  if (reviewer && release.state==="pending" && actor()!==release.publisher && (!internal||state.identity.registry.visibility==="private")) {
    actions+=action("approve","Approve","primary")+action("reject","Reject","danger");
  }
  if (canReport && !reported && release.state==="published")
    actions+=action("replicate",internal?"Report internal trial":"Report replication");
  if (own || reviewer) actions+=action("withdraw","Withdraw","danger");
  return `<div class="manage">${actions}</div>`;
}
function plot(release) {
  const p=release.package, task=p.workload;
  const {unit,scale}=units(task);
  const rows=[{actor:release.publisher,evidence:p.evidence},...release.replications];
  const span=task.maximum-task.minimum;
  const plotted=rows.map(({actor,evidence:e})=>{
    const radius=e.groups?span*Math.sqrt(2*Math.log(40*rows.length)/e.groups)+e.uncertainty:span;
    return {actor,e,lo:Math.max(-span,e.gain-radius),hi:Math.min(span,e.gain+radius)};
  });
  // The chart is descriptive. Eligibility is always computed by the Python policy.
  const visible=plotted.slice(0,6);
  const lo=Math.min(0,...visible.map(entry=>entry.lo));
  const hi=Math.max(0,...visible.map(entry=>entry.hi));
  const target=(hi-lo)/4;
  const multiple=Math.pow(10,Math.floor(Math.log10(target)));
  const step=multiple*[1,2,2.5,5,10].find(n=>n*multiple>=target);
  const min=step*Math.floor(lo/step);
  const max=step*Math.ceil(hi/step);
  const count=Math.round((max-min)/step);
  const x=value=>105+226*(value-min)/(max-min);
  const bottom=visible.length*31+6;
  let ticks="";
  for (let i=0;i<=count;i++) {
    const value=min+step*i;
    const pos=x(value);
    const label=Math.abs(value)<step*1e-8?0:Number((value*scale).toPrecision(4));
    ticks+=`<path d="M${pos} 4V${bottom}" stroke="#e2e7ef" stroke-dasharray="3 3"/>
      <text x="${pos}" y="${bottom+16}" text-anchor="middle" font-size="11" fill="#607088">${label}</text>`;
  }
  const labels=visible.map(({actor,e,lo,hi},i)=>{
    const y=21+i*31;
    const color=e.gain<0||e.breaches||e.failures?"#bc4935":i?"#4784da":"#2e56d1";
    const short=actor.length>13?actor.slice(0,12)+"…":actor;
    return `<g><title>${html(actor)} · ${gain(e.gain,task)} · ${gain(lo,task)} to ${gain(hi,task)}</title>
       <text x="0" y="${y+4}" font-size="12.5" font-weight="${i?450:600}" fill="#3a4c66">${html(short)}</text>
       <path d="M${x(lo)} ${y}H${x(hi)}" stroke="${color}" stroke-width="3" stroke-linecap="round" opacity=".65"/>
       <path d="M${x(lo)} ${y-4}v8 M${x(hi)} ${y-4}v8" stroke="${color}" stroke-width="1.5"/>
       <circle cx="${x(e.gain)}" cy="${y}" r="5.6" stroke="white" stroke-width="1.7" fill="${color}"/>
    </g>`;
  }).join("");
  const inside=release.replications.filter(r=>r.organization===release.organization).length;
  const outside=release.replications.length-inside;
  const subtitle=rows.length>6?`First 6 of ${rows.length} studies`:rows.length===1?"Publisher only":
    inside ? `Publisher · ${inside} internal · ${outside} external` :
    `Publisher and ${outside} replication${outside===1?"":"s"}`;
  return `<figure class="chart">
    <div class="row"><h3>Gain by study</h3><span class="chart-legend">95% bounds · ${html(unit)}</span></div>
    <svg viewBox="0 0 352 ${bottom+29}" role="img" aria-label="Gain and uncertainty by study. Exact values follow in the table.">
      ${ticks}<path d="M${x(0)} 4V${bottom}" stroke="#8599b6" stroke-width="1.3"/>${labels}
    </svg>
    <figcaption>${subtitle} · ${html(task.metric)} vs. ${html(task.baseline)} · ${new Set(rows.map(row=>row.evidence.basis)).size===1?pretty(p.evidence.basis):"Mixed sources"}</figcaption>
    <details><summary>Study data and assumptions</summary>
      ${plotted.map(({actor,e,lo,hi},i)=>`<div class="study">
        <span><b>${html(actor)}</b> · ${num(e.groups)} groups · ${pretty(e.basis)}
          <small>${i ? (release.replications[i-1].organization===release.organization ? "Internal" : "External") : "Publisher"} · ${html(i?release.replications[i-1].organization:release.organization)}</small>
          <small>${gain(lo,task)} to ${gain(hi,task)}</small>
          ${i && release.replications[i-1].origin!==release.root ? '<small>From a related version · '+html(release.replications[i-1].terms)+'</small>' : ""}
          <small>${date(e.measured_at)} · ${money(e.cost,2)} spent</small>
          <small>${money(e.extra_cost)}/use · ${signed(e.latency_ms)}${num(Math.abs(e.latency_ms))} ms</small>
          <small>${e.failures} failed · ${e.breaches} violations</small>
          ${i && (actor===state.identity.member?.actor||role()==="curator")?`<button class="text-button" data-retract="${html(actor)}">Retract report</button>`:""}
        </span><strong class="${gainClass(e.gain)}">${e.groups?gain(e.gain,task):"No estimate"}</strong></div>`).join("")}
      <p class="small">Positive gains favor the method. ${unit==="pp"?"pp means percentage points. ":""}Bounds assume independent, equally weighted groups and a fixed comparison. We apply Hoeffding’s inequality, adjust for the number of studies and add reported uncertainty. These are contributor claims. They cannot establish transfer to your application.</p>
    </details>
  </figure>`;
}
function renderEvidence(el,release) {
  const p=release.package,e=p.evidence;
  const records=[e,...release.replications.map(r=>r.evidence)];
  const warnings=[];
  if (release.retracted) warnings.push("One or more reports were retracted or expired.");
  if (records.some(r=>r.failures||r.breaches)) warnings.push("A study reports failures or constraint violations.");
  if (records.some(r=>r.gain<=0)) warnings.push("At least one study found no improvement.");
  const note=warnings.length?`<p class="hint caution">${icon("alert")}${warnings.join(" ")} Fit checks will pause use.</p>`:"";
  el.innerHTML=`<div class="summary" role="group" aria-label="Publisher measurements">
    <div><div class="summary-label">Mean gain</div><strong class="${gainClass(e.gain)}">${e.groups?gain(e.gain,p.workload):"—"}</strong></div>
    <div><div class="summary-label">Cost / use</div><strong>${e.extra_cost>0?"+":""}${money(e.extra_cost)}</strong></div>
    <div><div class="summary-label">Latency</div><strong>${signed(e.latency_ms)}${num(Math.abs(e.latency_ms))} ms</strong></div>
  </div>${note}${plot(release)}
  <div class="scope"><h3>Scope and limits</h3><p>${html(p.limitations)}</p></div>
  <div class="actions">
    <button class="button primary" data-action="fit">Check fit ${icon("arrow")}</button>
    <button class="button" data-action="pin">${icon("copy")} Copy ID</button>
  </div>
  ${permissions(release)}`;
}
async function renderDetails(el,release) {
  const p=release.package, t=p.workload;
  el.innerHTML=`<div class="stack">
    <div><h3>Comparison</h3><p class="small">${pretty(t.family)} · ${pretty(p.stage)}</p></div>
    ${infoList([["Method",p.method],["Compared with",t.baseline],["Metric",t.metric],["Direction",t.direction],["Scale",`${t.minimum} to ${t.maximum} ${t.unit}`],["Study source",p.evidence.basis],["Terms",p.terms],["Submitted",date(release.submitted_at)],["Expires",date(p.expires_at)]])}
    <h3>Required versions</h3>${infoList(Object.entries(t.dependencies))}
    <h3>Context</h3>${Object.keys(t.features).length?infoList(Object.entries(t.features)):'<p>Any registered context with the stated bindings.</p>'}
    <div class="actions">
      <button class="button" data-action="json">View JSON</button>
      <button class="button" data-action="download">${icon("download")} Download</button>
    </div>
    <div class="version-list"><h3>Versions</h3><div id="versions">Loading…</div></div>
    <div class="more"><h3>Content ID</h3><code class="small">${html(release.root)}</code>
      <button class="text-button" data-action="pin">${icon("copy")} Copy ID</button></div>
    ${permissions(release)}
  </div>`;
  const output=$("#versions",el);
  const load=async before=>{
    try {
      const {items}=await api(`/versions/${release.publisher}/${p.name}${before?"?before="+before:""}`);
      if (!before) output.replaceChildren();
      else $("button.more-versions",output)?.remove();
      output.insertAdjacentHTML("beforeend",items.map(row=>`<button data-version="${row.root}"
        class="row ${row.root===release.root?"selected":""}"
        ${["published","pending","superseded"].includes(row.state)?"":"disabled"}>
        <b>v${row.version}</b><span>${pretty(row.state)}</span><small>${date(row.submitted_at)}</small>
      </button>`).join(""));
      if (items.length===50) {
        output.insertAdjacentHTML("beforeend",'<button class="text-button more-versions">Older versions</button>');
        $(".more-versions",output).onclick=()=>load(items.at(-1).version);
      }
    } catch (e) { output.textContent=e.message; }
  };
  await load(null);
}

const explanations={
  family:"Task families differ.", metric:"Metric names differ.", unit:"Measurement units differ.",
  direction:"Optimization directions differ.", definition:"Metric definitions differ.",
  minimum:"Metric lower bounds differ.", maximum:"Metric upper bounds differ.", baseline:"The baseline differs.",
  dependencies:"Required versions are missing or different.", features:"Required context fields do not match.",
  stage:"This method belongs to a different research stage.", method:"No matching registered method.",
  publisher:"The publisher is outside your allow-list.", terms:"The distribution terms are outside your allow-list.",
  basis:"At least one study uses a source you did not select.",
  unpublished:"This version is not currently published.", expired:"This version expired.",
  future_submission:"Verify the submission date and registry clock.", age:"Evidence is stale or dated in the future.",
  replications:"Too few studies from outside the publisher’s organization.", groups:"At least one study has too few independent groups.",
  failures:"At least one group failed.", breaches:"A constraint was violated.", retracted_report:"A report was retracted or expired.",
  nonpositive_gain:"At least one study found no gain.", gain_bound:"A lower bound does not exceed the minimum gain.",
  operating_cost:"Per-use cost exceeds the limit.", latency:"Response latency exceeds the limit.",
  net_value:"The conservative value does not recover the trial cost.",
};
function numeric(name,label,value,min="0",step="any",max="") {
  return `<label>${html(label)}<input type="number" name="${name}" value="${html(value)}" step="${step}"
    ${min!==""?`min="${min}"`:""} ${max!==""?`max="${max}"`:""} required></label>`;
}
function renderFit(el,release) {
  const p=release.package;
  const comparison={
    workload:p.workload,stage:p.stage,methods:[p.method],publishers:[release.publisher],terms:[p.terms],
  };
  el.innerHTML=`<div class="scope">
    <h3>Would a local trial pay off?</h3>
    <p>Example settings assume compatible methods, metric, permissions and versions. Edit them to match your application.</p>
  </div><form id="fit" class="form">
    <div class="form-pair">
      ${numeric("uses","Expected uses",10000,"1","1")}
      ${numeric("value_per_unit","USD per unit gained",1)}
      ${numeric("trial_cost","Local trial cost ($)",20)}
      ${numeric("min_gain",`Min. gain (${p.workload.unit})`,0)}
      ${numeric("max_extra_cost","Max. added $ / use",0,"")}
      ${numeric("max_latency_ms","Max. added ms",0,"")}
      ${numeric("min_groups","Groups per study",30,"1","1")}
      ${numeric("min_replications","Outside reports required",0,"0","1","128")}
    </div>
    <fieldset class="bases">
      <legend>Accepted study sources</legend>
      <label class="check"><input type="checkbox" name="bases" value="recorded" checked> Recorded</label>
      <label class="check"><input type="checkbox" name="bases" value="generated"> Generated</label>
      <label class="check"><input type="checkbox" name="bases" value="simulated" ${state.identity.registry.sample?"checked":""}> Simulated</label>
    </fieldset>
    <details><summary>Compatibility and evidence age</summary>
      ${numeric("max_age_days","Maximum age in days",90,"1","1","3650")}
      <label>Local comparison contract
        <textarea name="context" spellcheck="false" rows="12">${html(serialize(comparison))}</textarea>
      </label>
    </details>
    <small>Calculate sends these settings to this registry once. For private values, run <code>assess</code> in Python. No result installs or activates a method.</small>
    <button type="submit" class="button primary">Calculate fit</button>
    <div class="error" role="alert"></div>
    <div id="verdict" aria-live="polite" hidden></div>
  </form>`;
  const output=$("#verdict",el);
  let draft=0;
  $("#fit").oninput=()=>{draft++; output.hidden=true;};
  formAction("#fit",async data=>{
    const version=draft;
    const profile=JSON.parse(data.get("context"));
    for (const [key,val] of data) if (key!=="context" && key!=="bases") profile[key]=Number(val);
    profile.bases=data.getAll("bases");
    const result=await api(`/packages/${release.root}/assess`,{profile});
    if (!output.isConnected||version!==draft) return;
    const ok=result.decision==="trial";
    const label=({trial:"Worth a local trial",hold:"Hold for review",incompatible:"Incompatible"})[result.decision];
    const details=[["Gain envelope",`${gain(result.lower,p.workload)} to ${gain(result.upper,p.workload)}`],
      ["Conservative net",money(result.conservative_net,2)],["Break-even uses",result.break_even_uses?num(result.break_even_uses):"—"]];
    // Escape the raw metric unit once when rendering the definition list.
    output.innerHTML=`<div class="result">
      <div><span class="tag ${ok?"good":"sample"}">${label}</span></div>
      ${result.decision!=="incompatible"?infoList(details.slice(1)):""}
      ${result.decision!=="incompatible"?`<p class="small">Gain range across studies<br><strong>${details[0][1]}</strong></p>`:""}
      ${result.reasons.length?`<ul class="alerts">${result.reasons.map(r=>`<li>${html(explanations[r]||r)}</li>`).join("")}</ul>`:""}
      <p class="small">${ok?"Test on new local groups before approving any change. ":""}Net uses the lowest gain bound and the highest added operating cost, less the trial cost.</p>
    </div>`;
    output.hidden=false;
    output.scrollIntoView({block:"nearest"});
  });
}
function guide() {
  dialog("Using the exchange",`<div class="stack">
    <p>Packages describe research methods and the evidence behind them. They contain no executable code.</p>
    <ol>
      <li><strong>Find a comparison.</strong> Match the task family, baseline, metric and required versions in Details.</li>
      <li><strong>Read the evidence.</strong> Gains use the favorable direction of the metric. Groups are independent observations reported by each contributor. Check uncertainty, failures and conflicting replications.</li>
      <li><strong>Check fit.</strong> Enter your expected usage, value per metric unit, constraints and price of testing. A favorable result only suggests a local trial.</li>
      <li><strong>Decide locally.</strong> Pin the content ID, measure fresh local groups and explicitly approve any method you want to try first.</li>
    </ol>
    <h3>Study sources</h3>
    <p>Recorded means the method ran on observed cases. Generated means it ran on constructed examples. Simulated means the outcomes were modeled or invented. Contributors provide these labels. Recorded cases alone cannot establish a live effect.</p>
    <h3>Contribute</h3>
    <p>Ask the registry operator for a contributor key. Submit an aggregate with permission to distribute it. A curator reviews each version. Other organizations can report positive and negative outcomes. On a private registry, sibling applications can share internal reports. Internal results count toward the gain bounds and can flag a problem. Only outside organizations count toward the replication minimum.</p>
    <a href="/openapi.json" target="_blank" rel="noopener">Open the JSON API specification</a>
    ${state.identity?.registry.sample?'<p class="hint caution">This demonstration contains invented study data. Do not use these examples as performance evidence.</p>':""}
  </div>`);
}
function connect(submitting=false) {
  if (!window.isSecureContext) {
    dialog("Secure connection required","<p>Open the registry over HTTPS or on this computer’s loopback address to connect.</p>");
    return;
  }
  const current=state.identity?.member;
  dialog(current?"Connected account":"Connect to registry",`<form id="signin" class="form">
    ${current?infoList([["Actor",current.actor],["Organization",current.organization],["Role",current.role]]):""}
    <p>${submitting?"A contributor key is required to submit packages. ":""}Use an access key issued by the registry operator. Your key stays in memory until you disconnect or reload the page.</p>
    <label>Access key<input type="password" name="token" maxlength="120" autocomplete="off" spellcheck="false" required></label>
    <div class="actions">
      <button type="submit" class="button primary">${current?"Switch account":"Connect"}</button>
      ${current?'<button type="button" class="button" id="disconnect">Disconnect</button>':""}
    </div>
  </form>`);
  const input=$("input",$("#signin"));
  input.focus();
  formAction("#signin",async data=>{
    const token=data.get("token").trim();
    if (!token) throw new Error("Enter an access key.");
    const identity=await api("/registry",null,token);
    if (!identity.member) throw new Error("The key did not identify a member.");
    if (submitting && identity.member.role!=="contributor") throw new Error("This key cannot submit packages.");
    if (!input.isConnected) return;
    state.token=token;
    input.value="";
    closeDialog();
    await start(identity);
    if (submitting) submitDialog();
  });
  if (current) $("#disconnect").onclick=async()=>{
    state.token=null;
    closeDialog();
    await start();
  };
}
function disclosure() {
  return `<label class="check"><input type="checkbox" name="disclose" required>
    <span>I have permission to distribute these aggregates to the ${html(state.identity.registry.visibility)} audience of
    <b>${html(state.identity.registry.name)}</b>. I excluded raw records, personal data and confidential material.</span></label>`;
}
function mutation(name,release,target) {
  const copy={
    approve:["Approve this version","Publish to this registry after verifying its scope, provenance, terms and limitations."],
    reject:["Reject this version","Return a final decision. The publisher can submit a corrected version."],
    withdraw:["Withdraw version","This removes the current content from the registry. Copies already shared cannot be recalled."],
    retract:["Retract report",`Hide the report from ${target}. Retraction blocks further eligibility of this version.`]
  }[name];
  dialog(copy[0],`<form class="form" id="decision">
    <strong>${html(release.package.title)} · v${release.package.version}</strong>
    <p>${html(copy[1])}</p>
    <label>Reason for the operator log<input name="reason" maxlength="256" required></label>
    <button type="submit" class="button ${name==="approve"?"primary":"danger"}">${copy[0]}</button>
  </form>`);
  formAction("#decision",async data=>{
    const body={reason:data.get("reason").trim()};
    let path=name;
    if (["approve","reject"].includes(name)) {
      path="review";
      body.approve=name==="approve";
    }
    if (name==="retract") body.actor=target;
    const result=await api(`/packages/${release.root}/${path}`,body);
    closeDialog();
    tell(`Version ${result.state}`);
    await changeView(state.view);
  });
}
function evidenceFields() {
  return `<h3>Measured groups</h3>
    <label>Study source<select name="basis" required>
      <option value="">Choose a source</option>
      <option value="recorded">Executed on recorded cases</option>
      <option value="generated">Executed on generated cases</option>
      <option value="simulated">Simulated or illustrative outcomes</option>
    </select></label>
    <label>Cohort fingerprint<input name="cohort" required pattern="[0-9a-f]{64}" maxlength="64"
      title="64 lowercase hexadecimal digits" autocomplete="off">
      <small>Use the same group commitment as your local study. Never enter raw case IDs.</small></label>
    <div class="form-pair">
      ${numeric("groups","Measured groups","","0","1")}
      ${numeric("gain","Mean gain","","")}
      ${numeric("cost","Study spend ($)","")}
      ${numeric("uncertainty","Added uncertainty",0)}
      ${numeric("extra_cost","Change in $ / use","","")}
      ${numeric("latency_ms","Change in latency (ms)","","")}
      ${numeric("failures","Unmeasured failures","","0","1")}
      ${numeric("breaches","Constraint violations","","0","1")}
    </div>
    <label>Measured at (UTC)<input type="datetime-local" name="measured" step="1" required></label>`;
}
function formEvidence(data) {
  const body={cohort:data.get("cohort"),basis:data.get("basis"),measured_at:Date.parse(data.get("measured")+"Z")/1000};
  for (const key of ["groups","gain","cost","uncertainty","extra_cost","latency_ms","failures","breaches"])
    body[key]=Number(data.get(key));
  return body;
}
function reportDialog(release) {
  const p=release.package;
  const internal=state.identity.member.organization===release.organization;
  dialog(internal?"Report an internal trial":"Report a replication",`<form class="form" id="report">
    ${internal?"<p>This trial will be visible to your team as internal evidence. It cannot count toward the outside replication minimum.</p>":""}
    <p>Use fresh, independent groups for <b>${html(p.method)}</b> vs. <b>${html(p.workload.baseline)}</b>.
      Report gain in ${html(p.workload.unit)} units for ${html(p.workload.metric)}. Positive values favor the method.</p>
    ${evidenceFields()}
    <label class="check"><input type="checkbox" required> I used the same metric, baseline and comparison. I included all failures.</label>
    ${disclosure()}
    <button type="submit" class="button primary">Share report</button>
  </form>`);
  formAction("#report",async data=>{
    await api(`/packages/${release.root}/replications`,{evidence:formEvidence(data),disclose:true});
    closeDialog();
    tell(internal?"Internal trial recorded":"Replication recorded");
    await loadPage(release.root,true);
  });
}

function submitDialog() {
  if (role()!=="contributor") return connect(true);
  const info=state.identity.registry;
  dialog("Submit a package",`<form class="form" id="submit">
    <p>Submit an immutable version for review. A curator must approve it before other members can use it.</p>
    <label>Input method<select id="format">
      <option value="file">Upload a libRSI package</option>
      <option value="form">Enter an aggregate</option></select></label>
    <div id="entry-fields" class="form"></div>
    ${disclosure()}
    <button type="submit" class="button primary">Submit for review</button>
  </form>`);
  const fields=$("#entry-fields");
  function refresh() {
    if ($("#format").value==="file") {
      fields.innerHTML=`<label>Package JSON<input type="file" id="file" accept=".json,application/json"></label>
        <label>Review the package before sharing
          <textarea id="document" rows="10" name="document" required spellcheck="false" placeholder="Paste Package.to_dict() as JSON or choose a file above."></textarea></label>
        <p class="small">The destination must match this registry. To prepare a scoped export, use <code>Contribution.prepare</code> in Python.</p>
        <code class="small">${html(destination())}</code>`;
      $("#file").onchange=async event=>{
        const file=event.target.files[0];
        if (!file) return;
        if (file.size>65536) {
          $("#modal-error").textContent="Files must be no larger than 64 KiB.";
          return;
        }
        const area=$("#document");
        area.value=await file.text();
        $("#modal-error").textContent="";
      };
      return;
    }
    const field=(key,caption,limit=128)=>`<label>${caption}<input name="${key}" required maxlength="${limit}"></label>`;
    fields.innerHTML=`<div class="form-pair">${field("name","Package slug",63)}${numeric("version","Version",1,"1","1")}</div>
      ${field("title","Display title",96)}
      ${field("summary","What changes",768)}
      ${field("limitations","Where it may fail",512)}
      <label>Terms<select name="terms">${info.visibility==="private"?"<option>internal</option>":""}<option>CC-BY-4.0</option><option>CC0-1.0</option></select></label>
      <label>Expires at (UTC)<input type="datetime-local" name="expiry" required></label>
      <h3>Comparison</h3>
      <div class="form-pair">
        ${field("family","Task family")}
        <label>Stage<select name="stage"><option>generation</option><option>experiment</option><option>diagnosis</option><option>persistence</option></select></label>
        ${field("method","Method") }${field("baseline","Baseline method")}
        ${field("metric","Metric")}${field("unit","Unit",32)}
        ${numeric("minimum","Lower bound","0","")}${numeric("maximum","Upper bound","1","")}
      </div>
      <label>Direction<select name="direction"><option>maximize</option><option>minimize</option></select></label>
      ${field("definition","Metric definition fingerprint",64)}
      ${field("dependencies","Required versions (JSON object)",4096)}
      ${field("features","Public features (JSON object)",4096)}
      ${evidenceFields()}`;
  }
  refresh();
  $("#format").onchange=refresh;
  formAction("#submit",async data=>{
    let item;
    if (data.has("document")) item=JSON.parse(data.get("document"));
    else {
      const read=keys=>Object.fromEntries(keys.split(" ").map(k=>[k,data.get(k).trim()]));
      item={
        schema:1,destination:destination(),...read("name title summary limitations method stage terms"),
        version:Number(data.get("version")),expires_at:Date.parse(data.get("expiry")+"Z")/1000,
        workload:{...read("family baseline metric unit direction definition"),minimum:Number(data.get("minimum")),
          maximum:Number(data.get("maximum")),dependencies:JSON.parse(data.get("dependencies")),features:JSON.parse(data.get("features"))},
        evidence:formEvidence(data),
      };
    }
    if (item?.destination!==destination()) throw new Error("The package names a different destination.");
    // Preserve the submitted wire document so the strict reader can detect
    // duplicate keys before applying the numeric normalization rules.
    const raw=data.has("document")?'{"disclose":true,"package":'+data.get("document")+'}':null;
    const receipt=await api("/packages",{package:item,disclose:true},state.token,raw);
    closeDialog();
    await changeView("mine");
    tell(`Submission ${receipt.state}`);
  });
}
function download(release) {
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([wire.get(release)+"\n"],{type:"application/json"}));
  link.download=`${release.publisher}-${release.package.name}-v${release.package.version}.json`;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),5000);
}
$("#detail").onclick=event=>{
  const button=event.target.closest("button"), item=state.release;
  if (!button||!item) return;
  const {version,action,retract}=button.dataset;
  if (version) selectPackage(version,true,"details");
  else if (retract) mutation("retract",item,retract);
  else if (action==="json") dialog("Release JSON",`<pre>${html(serialize(item))}</pre>`);
  else if (action==="fit") displayPane("fit");
  else if (action==="pin") copy(item.root);
  else if (action==="download") download(item);
  else if (action==="replicate") reportDialog(item);
  else if (action) mutation(action,item);
};
$("#list").onclick=event=>{
  const entry=event.target.closest("[data-root]");
  if (entry) selectPackage(entry.dataset.root);
};
$$("[data-view]").forEach(button=>button.onclick=()=>changeView(button.dataset.view));
$("#back").onclick=()=>{
  document.body.classList.remove("showing");
  ($(".entry.selected")||$("#query")).focus();
};
$("#guide").onclick=guide;
$("#connect").onclick=()=>connect();
$("#unlock").onclick=()=>connect();
$("#add").onclick=()=>submitDialog();
$("#audience").onclick=()=>copy(destination());
$("#retry").onclick=()=>start();
$("#previous").onclick=()=>{if (state.cursors.length>1) state.cursors.pop(); loadPage();};
$("#next").onclick=()=>{if (state.page.before) state.cursors.push(state.page.before); loadPage();};
let timer;
function filter(delay=0) {
  clearTimeout(timer);
  state.cursors=[null];
  timer=setTimeout(()=>loadPage(),delay);
}
$("#filters").onsubmit=event=>{event.preventDefault(); filter();};
$("#family").onchange=()=>filter();
$("#query").oninput=()=>filter(180);
document.addEventListener("keydown",event=>{
  if (event.key==="/"&&!event.ctrlKey&&!event.metaKey&&!event.altKey&&!$("#modal").open
      &&!event.target.closest("input,textarea,select")&&!$("#library").hidden) {
    event.preventDefault();
    document.body.classList.remove("showing");
    $("#query").focus();
  }
});
start();
