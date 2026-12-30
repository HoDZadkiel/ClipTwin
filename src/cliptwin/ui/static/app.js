"use strict";
// 檔名與路徑一律用 textContent 放進畫面，不組 HTML 字串。
const $ = (id) => document.getElementById(id);
const PAGE = 20;
const app = { view: null, state: null, offset: 0, active: 0, groups: [], running: false, seq: 0 };

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "on") for (const [name, fn] of Object.entries(v)) node.addEventListener(name, fn);
    else if (k in node) node[k] = v;
    else node.setAttribute(k, v);
  }
  node.append(...children.filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

async function api(path, body) {
  const init = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json", "X-ClipTwin": "1" }, body: JSON.stringify(body),
  };
  let res;
  try { res = await fetch(path, init); } catch { throw new Error("ClipTwin 已關閉，請重新開啟。"); }
  if (!res.ok) {
    const text = await res.text();
    let message = text;
    try { message = JSON.parse(text).detail; } catch { /* 純文字訊息 */ }
    throw new Error(typeof message === "string" ? message : "輸入的內容不正確");
  }
  return res.json();
}

let toastTimer;
function toast(message) {
  $("toast").textContent = message;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $("toast").hidden = true; }, 6000);
}
const guard = (fn) => async (...args) => { try { await fn(...args); } catch (e) { toast(e.message); } };

function size(n) {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i += 1; }
  return `${i ? n.toFixed(1) : n} ${units[i]}`;
}
const when = (iso) => (iso ? new Date(iso).toLocaleString("zh-TW", { dateStyle: "medium", timeStyle: "short" }) : "還沒掃描");
const fileName = (rel) => rel.split("/").pop();
const fullPath = (m) => (m.root.includes("\\") ? `${m.root}\\${m.rel_path.replaceAll("/", "\\")}` : `${m.root}/${m.rel_path}`);

// ---- 狀態與進度 ----
async function refresh() {
  const s = await api("/api/state");
  app.state = s;
  $("n-same").textContent = s.counts.same || "";
  $("n-review").textContent = s.counts.review || "";
  $("n-errors").textContent = s.counts.errors || "";
  const running = s.job?.state === "running";
  $("job").hidden = !running;
  if (running) {
    $("job-phase").textContent = s.job.phase;
    $("job-count").textContent = s.job.total ? `${s.job.done}／${s.job.total}` : "";
    if (s.job.total) { $("job-bar").max = s.job.total; $("job-bar").value = s.job.done; } else $("job-bar").removeAttribute("value");
  }
  const finished = app.running && !running;
  app.running = running;
  return finished;
}
async function poll() {
  try {
    if (await refresh()) {
      $("job-stop").disabled = false;
      toast({ done: "掃描與比對完成", stopped: "已停止，完成的部分已存檔", failed: "有資料夾沒有掃描完成，請看資料夾頁" }[app.state.job.state]);
      await show(app.state.job.state === "done" && app.view === "folders" && app.state.counts.same ? "same" : app.view);
    }
  } catch (e) { toast(e.message); }
  setTimeout(poll, app.running ? 700 : 3000);
}

// ---- 頁面 ----
async function show(view, keepPlace = false) {
  app.view = view;
  if (!keepPlace) { app.offset = 0; app.active = 0; }
  for (const b of document.querySelectorAll("nav button")) {
    if (b.dataset.view === view) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  }
  const seq = ++app.seq;
  const nodes = await { folders: foldersView, same: groupsView, review: groupsView, judged: judgedView, errors: errorsView }[view]();
  if (seq !== app.seq) return; // 期間切到別頁
  $("main").replaceChildren(...nodes);
  if (!keepPlace) window.scrollTo(0, 0);
}

async function foldersView() {
  await refresh();
  const { folders, job } = app.state;
  const input = el("input", { type: "text", placeholder: "貼上資料夾的完整路徑", "aria-label": "資料夾路徑" });
  const add = guard(async () => { await api("/api/folders", { path: input.value }); await show("folders"); });
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") add(); });
  const list = folders.map((f) => el("div", { className: "card row" },
    el("div", { className: "grow" }, el("strong", { className: "path", textContent: f.path }),
      el("div", { className: "muted", textContent: `圖片 ${f.images} 張，上次掃描：${when(f.last_scan)}` })),
    el("button", { type: "button", textContent: "只掃描這個", disabled: app.running, on: { click: () => start([f.path]) } }),
    el("button", { type: "button", textContent: "從清單移除", disabled: app.running, on: { click: guard(async () => {
      if (!confirm(`從清單移除 ${f.path}？\n資料夾裡的檔案不會變動。`)) return;
      await api("/api/folders/remove", { path: f.path }); await show("folders");
    }) } })));
  return [
    el("h2", { textContent: "要檢查的資料夾" }),
    el("p", { className: "muted", textContent: "ClipTwin 只讀取檔案並列出結果，不會移動或刪除任何東西。" }),
    el("div", { className: "card row" }, input,
      el("button", { type: "button", textContent: "加入", on: { click: add } }),
      el("button", { type: "button", textContent: "瀏覽…", on: { click: guard(pickFolder) } })),
    ...list,
    folders.length ? el("div", { className: "row" }, el("button", { type: "button", className: "primary",
      textContent: "掃描全部並比對", disabled: app.running, on: { click: () => start([]) } }),
      el("span", { className: "muted", textContent: "沒變的檔案會略過，第二次之後會快很多。" })) : null,
    job && job.state !== "running" && job.message ? el("div", { className: "card" },
      el("h3", { textContent: { done: "上次結果", stopped: "上次已停止", failed: "上次沒有全部完成" }[job.state] }),
      el("p", { className: "pre muted", textContent: job.message })) : null,
  ].filter(Boolean);
}

const start = guard(async (folders) => {
  await api("/api/run", { folders });
  app.running = true;
  await refresh();
  await show("folders", true);
});

async function groupsView() {
  const status = app.view;
  const data = await api(`/api/groups?status=${status}&limit=${PAGE}&offset=${app.offset}`);
  app.groups = data.groups;
  const total = data.counts[status];
  if (!data.groups.length && app.offset) { app.offset = Math.max(0, app.offset - PAGE); return groupsView(); }
  if (!total) {
    return [el("div", { className: "empty muted" }, el("p", { textContent: data.counts.images
      ? (status === "same" ? "沒有找到重複的圖片。" : "沒有需要你確認的圖片。") : "還沒有掃描過圖片。" }),
    data.counts.images ? null : el("button", { type: "button", className: "primary", textContent: "選擇資料夾", on: { click: guard(() => show("folders")) } }))];
  }
  app.active = Math.min(app.active, data.groups.length - 1);
  const pages = Math.ceil(total / PAGE);
  const page = app.offset / PAGE + 1;
  const go = (d) => guard(async () => { app.offset += d * PAGE; app.active = 0; await show(status, true); window.scrollTo(0, 0); });
  return [
    el("div", { className: "row" }, el("h2", { className: "grow", textContent: status === "same" ? `重複的圖片，共 ${total} 組` : `需要你確認的圖片，共 ${total} 組` }),
      el("a", { href: "/api/export?format=csv", download: "", textContent: "匯出 CSV" }),
      el("a", { href: "/api/export?format=json", download: "", textContent: "匯出 JSON" })),
    el("p", { className: "muted", textContent: `${status === "review" ? "圖太小或差異介於中間，程式不下結論。" : "點圖片可以放大比較。"}鍵盤：↑↓ 換組，Y 是重複，N 不是重複。` }),
    ...data.groups.map(groupCard),
    pages > 1 ? el("div", { className: "pager" },
      el("button", { type: "button", textContent: "上一頁", disabled: page === 1, on: { click: go(-1) } }),
      el("span", { textContent: `第 ${page}／${pages} 頁` }),
      el("button", { type: "button", textContent: "下一頁", disabled: page === pages, on: { click: go(1) } })) : null,
  ].filter(Boolean);
}

function groupCard(g, index) {
  const lead = g.members[0];
  const answer = (dup, member = null) => guard(async (e) => { e?.stopPropagation(); await judge(g, dup, member); });
  const shots = g.members.map((m, i) => el("li", {},
    el("button", { type: "button", className: "shot", title: "放大比較", "aria-label": `放大比較 ${fileName(m.rel_path)}`,
      on: { click: () => compare(lead, i ? m : g.members[1]) } },
      el("img", { src: `/thumb/${m.id}`, alt: fileName(m.rel_path), loading: "lazy" })),
    el("p", { className: "meta" }, el("span", { className: m.keep ? "tag keep" : "tag", textContent: m.keep ? `建議保留：${m.reason}` : m.reason }),
      ` ${m.width}×${m.height}，${size(m.size)}`),
    el("p", { className: "file", textContent: fullPath(m) }),
    el("div", { className: "links" },
      el("button", { type: "button", textContent: "開啟所在資料夾", on: { click: guard(() => api(`/api/reveal/${m.id}`, {})) } }),
      m.hash !== lead.hash && g.members.length > 2 && g.status === "review"
        ? el("button", { type: "button", textContent: "這張是重複", on: { click: answer(true, i) } }) : null,
      m.hash !== lead.hash && g.members.length > 2 ? el("button", { type: "button", textContent: "這張不是", on: { click: answer(false, i) } }) : null)));
  return el("article", { className: "card group", tabIndex: -1, "aria-current": String(index === app.active),
    on: { focusin: () => activate(index) } },
    el("div", { className: "group-head" },
      el("div", { className: "grow" }, el("h3", { textContent: `${g.members.length} 個檔案，其他版本共 ${size(g.extra_bytes)}` })),
      g.confirmed ? el("span", { className: "tag keep", textContent: "你已確認是重複" }) : null,
      g.exact_only ? el("span", { className: "tag", textContent: "檔案內容完全相同" }) : null,
      g.exact_only || g.confirmed ? null : el("button", { type: "button", textContent: "是重複", on: { click: answer(true) } }),
      g.exact_only ? null : el("button", { type: "button", textContent: "不是重複", on: { click: answer(false) } })),
    el("ul", { className: "shots" }, ...shots));
}

function activate(index) {
  app.active = index;
  document.querySelectorAll(".group").forEach((n, i) => n.setAttribute("aria-current", String(i === index)));
}

async function judge(g, duplicate, member) {
  await api(`/api/groups/${g.id}/judge`, { duplicate, member });
  if (g.status === "same" && duplicate) app.active += 1; // 確認後留在原處，跳到下一組
  await refresh();
  await show(app.view, true);
  toast(duplicate ? "已記為重複" : "已記為不是重複，可在判斷紀錄復原");
  document.querySelectorAll(".group")[app.active]?.focus();
}

async function judgedView() {
  const rows = await api("/api/judgments");
  if (!rows.length) return [el("div", { className: "empty muted" }, el("p", { textContent: "還沒有判斷紀錄。" }))];
  const cell = (f) => (f ? el("span", { textContent: `${fullPath(f)}（${f.width}×${f.height}）` }) : el("span", { className: "muted", textContent: "檔案已不在" }));
  return [el("h2", { textContent: "你的判斷" }),
    el("p", { className: "muted", textContent: "重新掃描後仍會保留。復原後會回到程式原本的判斷。" }),
    el("div", { className: "card" }, el("table", {},
      el("thead", {}, el("tr", {}, ...["判斷", "檔案", "時間", ""].map((t) => el("th", { textContent: t })))),
      el("tbody", {}, ...rows.map((r) => el("tr", {}, el("td", { textContent: `${r.duplicate ? "是重複" : "不是重複"}${r.source === "agent" ? "（AI 標記）" : ""}` }),
        el("td", {}, cell(r.files[0]), el("br"), cell(r.files[1])), el("td", { textContent: when(r.decided_at) }),
        el("td", {}, el("button", { type: "button", textContent: "復原", on: { click: guard(async () => {
          await api("/api/judgments/undo", { a: r.a, b: r.b }); await refresh(); await show("judged", true);
        }) } })))))))];
}

async function errorsView() {
  const rows = await api("/api/errors");
  if (!rows.length) return [el("div", { className: "empty muted" }, el("p", { textContent: "所有圖片都讀取成功。" }))];
  return [el("h2", { textContent: "讀取失敗的檔案" }),
    el("p", { className: "muted", textContent: "壞檔在檔案內容改變前不會重試；讀取中斷的檔案下次掃描會再試一次。" }),
    el("div", { className: "card" }, el("table", {},
      el("thead", {}, el("tr", {}, ...["檔案", "原因"].map((t) => el("th", { textContent: t })))),
      el("tbody", {}, ...rows.map((r) => el("tr", {}, el("td", { textContent: fullPath(r) }), el("td", { textContent: r.message }))))))];
}

// ---- 選資料夾 ----
async function pickFolder() {
  if (!app.state.native_picker) { await browse(""); return; }
  const { path } = await api("/api/pick-folder", {});
  if (!path) return; // 按了取消
  await api("/api/folders", { path });
  await show("folders");
}
let picked = "";
async function browse(path) {
  const d = await api(`/api/browse?path=${encodeURIComponent(path)}`);
  picked = d.path;
  $("picker-path").textContent = d.path || "選一個位置";
  $("picker-ok").disabled = !d.path;
  const item = (name, target) => el("li", {}, el("button", { type: "button", textContent: name, on: { click: guard(() => browse(target)) } }));
  $("picker-list").replaceChildren(...(d.parent !== null ? [item("↑ 上一層", d.parent)] : []), ...d.folders.map((f) => item(f.name, f.path)));
  if (!$("picker").open) $("picker").showModal();
}
$("picker-cancel").addEventListener("click", () => $("picker").close());
$("picker-ok").addEventListener("click", guard(async () => {
  await api("/api/folders", { path: picked });
  $("picker").close();
  await show("folders");
}));

// ---- 放大比較 ----
function compare(a, b) {
  for (const [side, m] of [["a", a], ["b", b]]) {
    $(`img-${side}`).src = `/image/${m.id}`;
    $(`img-${side}`).alt = fileName(m.rel_path);
    $(`cap-${side}`).textContent = `${m.keep ? "建議保留：" : ""}${fullPath(m)}（${m.width}×${m.height}，${size(m.size)}）`;
  }
  const e = b.evidence;
  $("compare-evidence").textContent = e ? `雜湊差 ${e.distance}／256，畫面位移 ${(e.flow / 10).toFixed(2)}%，最大局部差異 ${Math.round(e.worst * 100)}%` : "";
  setMode("side");
  $("compare").showModal();
}
function setMode(mode) {
  $("stage").className = mode;
  $("mode-side").setAttribute("aria-pressed", String(mode === "side"));
  $("mode-over").setAttribute("aria-pressed", String(mode === "over"));
  $("slider-label").hidden = mode !== "over";
  $("img-b").style.clipPath = mode === "over" ? `inset(0 0 0 ${$("slider").value}%)` : "";
}
$("mode-side").addEventListener("click", () => setMode("side"));
$("mode-over").addEventListener("click", () => setMode("over"));
$("slider").addEventListener("input", () => setMode("over"));
$("compare-close").addEventListener("click", () => $("compare").close());

// ---- 啟動 ----
document.addEventListener("keydown", (e) => {
  if (!["same", "review"].includes(app.view) || document.querySelector("dialog[open]") || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.target instanceof Element && e.target.matches("input, textarea")) return;
  const cards = document.querySelectorAll(".group");
  const g = app.groups[app.active];
  if (!cards.length || !g) return;
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    const next = Math.min(cards.length - 1, Math.max(0, app.active + (e.key === "ArrowDown" ? 1 : -1)));
    activate(next);
    cards[next].focus({ preventScroll: true });
    cards[next].scrollIntoView({ block: "center" });
  } else if (!g.exact_only && !e.repeat && (e.key === "n" || e.key === "N" || ((e.key === "y" || e.key === "Y") && !g.confirmed))) {
    guard(() => judge(g, e.key.toLowerCase() === "y", null))();
  }
});
for (const b of document.querySelectorAll("nav button")) b.addEventListener("click", guard(() => show(b.dataset.view)));
$("job-stop").addEventListener("click", guard(async () => { $("job-stop").disabled = true; await api("/api/stop", {}); }));
guard(async () => {
  await refresh();
  await show(app.state.counts.same ? "same" : "folders");
})().then(poll);
