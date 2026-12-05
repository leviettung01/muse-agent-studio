const STATE = {
  apiKey: "",
  mcpToken: "",
  currentTab: "overview",
  tplSubTab: "video",
  mcpCfgTab: "json",
  jobMode: "single",
  accounts: [],
  proxies: [],
  characters: [],
  products: [],
  videoTemplates: [],
  subtitles: [],
  jobs: [],
  mcpConfigs: null,
  activeTplDetail: null,
  activeTplFile: "",
  openJobId: null,
  logCount: 0,
};

const TAB_TITLES = {
  overview: "Tổng Quan Hệ Thống",
  accounts: "Quản Lý Tài Khoản Muse & Proxy",
  characters: "Kho Nhân Vật KOC (nv1–nv9)",
  products: "Sản Phẩm & Auto-Crawl Theo ID",
  templates: "Kho Template Skill-Video-Veo",
  jobs: "Hàng Chờ Sản Xuất Video SLL",
  agent: "API & Kết Nối AI Agent (MCP)",
};

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]));
}

function fileUrl(p) {
  if (!p) return "";
  return `/api/v1/file?path=${encodeURIComponent(p)}`;
}

function toast(msg, kind = "ok") {
  const wrap = document.getElementById("toast-wrap");
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = msg;
  wrap.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

async function copyText(txt) {
  try {
    await navigator.clipboard.writeText(txt);
    toast("Đã copy vào bộ nhớ tạm!");
  } catch {
    toast("Không thể tự copy — hãy bôi đen copy thủ công.", "err");
  }
}

async function api(path, opts = {}) {
  const headers = { ...(opts.headers || {}) };
  if (STATE.apiKey) headers["Authorization"] = `Bearer ${STATE.apiKey}`;
  if (opts.body && !(opts.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const r = await fetch(path, { ...opts, headers });
  const text = await r.text();
  let data = {};
  try { data = text ? JSON.parse(text) : {}; } catch { data = { raw: text }; }
  if (!r.ok) {
    throw new Error(data.detail || data.error || `HTTP ${r.status}`);
  }
  return data;
}

// ---------------- Navigation ----------------
function switchTab(tab) {
  STATE.currentTab = tab;
  document.querySelectorAll("#sidebar-nav .nav-item").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tab}`));
  document.getElementById("topbar-title").textContent = TAB_TITLES[tab] || tab;
  if (tab === "templates") loadTemplateSubTab(STATE.tplSubTab);
  if (tab === "agent") { loadAgentSettings(); loadMcpAudit(); }
}

document.querySelectorAll("#sidebar-nav .nav-item").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

document.querySelectorAll("#tpl-subtabs .subtab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#tpl-subtabs .subtab").forEach((b) => b.classList.toggle("active", b === btn));
    STATE.tplSubTab = btn.dataset.sub;
    loadTemplateSubTab(btn.dataset.sub);
  });
});

document.querySelectorAll("#mcp-cfg-tabs .subtab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#mcp-cfg-tabs .subtab").forEach((b) => b.classList.toggle("active", b === btn));
    STATE.mcpCfgTab = btn.dataset.cfg;
    renderMcpCfgCode();
  });
});

// ---------------- Bootstrap & Refresh ----------------
async function bootstrap() {
  try {
    const b = await fetch("/api/v1/ui-bootstrap").then((r) => r.json());
    STATE.apiKey = b.api_key || "";
    STATE.mcpToken = b.mcp_token || "";
  } catch (e) {
    console.error("Bootstrap lỗi:", e);
  }
  connectLogWS();
  await refreshAll();
  setInterval(() => {
    loadHealth();
    loadJobs(true);
  }, 5000);
}

async function refreshAll() {
  await Promise.all([
    loadHealth(),
    loadAccounts(),
    loadProxies(),
    loadCharacters(),
    loadProducts(),
    loadCoreTemplates(),
    loadJobs(),
  ]);
  if (STATE.currentTab === "templates") loadTemplateSubTab(STATE.tplSubTab);
  if (STATE.currentTab === "agent") { loadAgentSettings(); loadMcpAudit(); }
}

async function loadHealth() {
  try {
    const h = await api("/api/v1/health");
    document.getElementById("kpi-accs").textContent = `${h.accounts_live} / ${h.accounts_total}`;
    document.getElementById("kpi-accs-meta").textContent = `Proxy: ${h.proxies_total} · Backend: ${h.resolved_backend}`;
    document.getElementById("kpi-jobs").textContent = `${h.active_jobs} job · ${h.active_muse_slots} luồng`;
    document.getElementById("kpi-jobs-meta").textContent = `Tổng: ${h.jobs_total} · Hoàn tất: ${h.jobs_completed}`;
    document.getElementById("kpi-assets").textContent = `${h.characters_count} KOC`;
    document.getElementById("kpi-assets-meta").textContent = `${h.products_count} sản phẩm · ${h.templates.video_templates} video template`;
    document.getElementById("kpi-gpu").textContent = h.gpu_encoder || "libx264";
    document.getElementById("kpi-disk").textContent = `Ổ đĩa trống: ${h.disk_free_gb} GB · MCP ${h.mcp_enabled ? "BẬT" : "TẮT"}`;

    document.getElementById("sb-backend").textContent = `Backend: ${h.resolved_backend}`;
    document.getElementById("sb-gpu").textContent = `Encoder: ${h.gpu_encoder}`;
    document.getElementById("dot-gpu").className = `dot ${h.gpu_encoder && h.gpu_encoder !== "libx264" ? "live" : "warn"}`;

    document.getElementById("badge-accounts").textContent = h.accounts_total;
    document.getElementById("badge-chars").textContent = h.characters_count;
    document.getElementById("badge-prods").textContent = h.products_count;
    document.getElementById("badge-tpls").textContent = h.templates.video_templates;
    document.getElementById("badge-jobs").textContent = h.jobs_total;
  } catch (e) {
    document.getElementById("dot-server").className = "dot err";
  }
}

// ---------------- Accounts & Proxies ----------------
async function loadAccounts() {
  const res = await api("/api/v1/accounts");
  STATE.accounts = res.accounts || [];
  const tbody = document.getElementById("accounts-tbody");
  if (!STATE.accounts.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="empty-state">Chưa có tài khoản Muse. Nhấn <b>"Đồng bộ từ muse_studio / muse2api"</b> hoặc <b>"+ Nạp Cookie"</b>.</td></tr>`;
    return;
  }
  tbody.innerHTML = STATE.accounts.map((a) => {
    let pill = `<span class="pill">Chưa kiểm</span>`;
    if (!a.enabled) pill = `<span class="pill">Đang tắt</span>`;
    else if (a.resting) pill = `<span class="pill amber">Đang nghỉ</span>`;
    else if (a.ok === true) pill = `<span class="pill green">Sống · Sẵn sàng</span>`;
    else if (a.ok === false) pill = `<span class="pill red">Hết phiên (401)</span>`;
    const hrs = a.remaining_sec ? `${Math.round(a.remaining_sec / 3600)}h` : "—";
    return `<tr>
      <td><b>${esc(a.label)}</b><div class="card-sub mono">${esc(a.email || a.id)}</div></td>
      <td>${pill}</td>
      <td class="mono">${a.cookie_count} ck · ${hrs}</td>
      <td class="mono" style="font-size:11.5px">${esc(a.proxy ? a.proxy.split("@").pop().slice(0, 22) : "Direct")}</td>
      <td class="mono">${a.img_threads} ảnh / ${a.vid_threads} vid</td>
      <td style="max-width:200px;font-size:12px;color:var(--muted)">${esc(a.note || "")}</td>
      <td>
        <div class="flex-row">
          <button class="btn btn-sm" onclick="keepaliveOne('${a.id}')">⚡ Test</button>
          <button class="btn btn-cyan btn-sm" onclick="openManualChrome('${a.id}')">Chrome</button>
          <button class="btn btn-amber btn-sm" onclick="syncManualChrome('${a.id}')">Sync</button>
          <button class="btn btn-danger btn-sm" onclick="deleteAccount('${a.id}')">✕</button>
        </div>
      </td>
    </tr>`;
  }).join("");
}

async function importLegacyAccounts() {
  try {
    const r = await api("/api/v1/accounts/import-legacy", { method: "POST" });
    toast(`Đã đồng bộ +${r.accounts_synced} tài khoản Muse và +${r.proxies_synced} proxy!`);
    await refreshAll();
  } catch (e) { toast(e.message, "err"); }
}

async function triggerKeepaliveAll() {
  toast("Đang giữ phiên (keepalive) tất cả tài khoản Muse...");
  try {
    const r = await api("/api/v1/accounts/keepalive?force=true", { method: "POST" });
    const okN = (r.refreshed || []).filter((x) => x.ok).length;
    toast(`Keepalive xong: ${okN}/${r.refreshed_count} tài khoản hoạt động!`);
    await loadAccounts();
    await loadHealth();
  } catch (e) { toast(e.message, "err"); }
}

async function keepaliveOne(id) {
  try {
    const r = await api(`/api/v1/accounts/${id}/keepalive`, { method: "POST" });
    toast(r.ok ? `Acc ${r.label} sống (VM: ${r.vm_state})` : `Lỗi: ${r.error}`, r.ok ? "ok" : "err");
    await loadAccounts();
  } catch (e) { toast(e.message, "err"); }
}

async function openManualChrome(id) {
  try {
    const r = await api(`/api/v1/accounts/${id}/manual-chrome/open`, { method: "POST" });
    toast(r.message || "Đã mở Chrome!");
  } catch (e) { toast(e.message, "err"); }
}

async function syncManualChrome(id) {
  try {
    const r = await api(`/api/v1/accounts/${id}/manual-chrome/sync`, { method: "POST" });
    toast(`Đã bắt được ${r.cookie_count} cookies từ Chrome!`);
    await loadAccounts();
  } catch (e) { toast(e.message, "err"); }
}

async function deleteAccount(id) {
  if (!confirm("Xóa tài khoản này khỏi hệ thống?")) return;
  await api(`/api/v1/accounts/${id}`, { method: "DELETE" });
  toast("Đã xóa tài khoản.");
  await loadAccounts();
  await loadHealth();
}

function openAddAccountModal() { openModal("modal-add-account"); }
function setAccModalTab(t) {
  document.getElementById("acc-tab-cookie").classList.toggle("active", t === "cookie");
  document.getElementById("acc-tab-auto").classList.toggle("active", t === "auto");
  document.getElementById("acc-panel-cookie").style.display = t === "cookie" ? "block" : "none";
  document.getElementById("acc-panel-auto").style.display = t === "auto" ? "block" : "none";
}

async function submitAddCookieAccount() {
  try {
    const raw = document.getElementById("ma-cookie").value.trim();
    const body = { label: document.getElementById("ma-label").value.trim(), proxy: document.getElementById("ma-proxy").value.trim() };
    if (raw.startsWith("{") || raw.startsWith("[")) body.cookies = raw;
    else body.cookie_header = raw;
    await api("/api/v1/accounts", { method: "POST", body: JSON.stringify(body) });
    closeModal("modal-add-account");
    toast("Đã thêm tài khoản Muse!");
    await loadAccounts();
    await loadHealth();
  } catch (e) { toast(e.message, "err"); }
}

async function submitBulkAutoLogin() {
  try {
    toast("Đang chạy Auto-Login SLL...");
    const r = await api("/api/v1/accounts/auto-login", {
      method: "POST",
      body: JSON.stringify({
        accounts_text: document.getElementById("ma-bulk-lines").value,
        enforce_us_ca: document.getElementById("ma-usca").checked,
        headless: false,
      }),
    });
    const okN = (r.results || []).filter((x) => x.ok).length;
    toast(`Hoàn tất Auto-Login: ${okN}/${r.count} thành công.`);
    closeModal("modal-add-account");
    await loadAccounts();
  } catch (e) { toast(e.message, "err"); }
}

async function loadProxies() {
  const res = await api("/api/v1/proxies");
  STATE.proxies = res.proxies || [];
  const tbody = document.getElementById("proxies-tbody");
  if (!STATE.proxies.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="empty-state">Chưa có proxy nào.</td></tr>`;
    return;
  }
  tbody.innerHTML = STATE.proxies.map((p) => {
    const pill = p.status === "live" ? `<span class="pill green">Live</span>` : (p.status === "dead" ? `<span class="pill red">Dead</span>` : `<span class="pill">Chưa check</span>`);
    return `<tr>
      <td class="mono">${esc(p.host)}:${p.port}</td>
      <td class="mono">${esc(p.protocol)}${p.has_auth ? " · auth" : ""}</td>
      <td>${pill}</td>
      <td>${esc(p.country_code || p.country || "—")}</td>
      <td class="mono">${p.latency_ms ? p.latency_ms + " ms" : "—"}</td>
      <td><button class="btn btn-danger btn-sm" onclick="deleteProxy('${esc(p.id)}')">✕</button></td>
    </tr>`;
  }).join("");
}

async function importProxies() {
  const txt = document.getElementById("proxies-input").value.trim();
  if (!txt) return;
  const r = await api("/api/v1/proxies/import", { method: "POST", body: JSON.stringify({ proxies_text: txt }) });
  document.getElementById("proxies-input").value = "";
  toast(`Đã nạp ${r.count} proxy!`);
  await loadProxies();
}

async function checkAllProxies() {
  toast("Đang kiểm tra toàn bộ proxy...");
  const r = await api("/api/v1/proxies/check-all", { method: "POST" });
  toast(`Đã check xong ${r.checked} proxy!`);
  await loadProxies();
}

async function autoAssignProxies() {
  try {
    const r = await api("/api/v1/proxies/auto-assign", { method: "POST" });
    toast(`Đã gán proxy 1-1 cho ${r.assigned} tài khoản!`);
    await loadAccounts();
  } catch (e) { toast(e.message, "err"); }
}

async function deleteProxy(id) {
  await api(`/api/v1/proxies/${encodeURIComponent(id)}`, { method: "DELETE" });
  await loadProxies();
}

// ---------------- Characters (nv1..nv9) ----------------
async function loadCharacters() {
  const res = await api("/api/v1/characters");
  STATE.characters = res.characters || [];
  const grid = document.getElementById("characters-grid");
  grid.innerHTML = STATE.characters.map((c) => {
    const img = c.ref_images && c.ref_images[0] ? fileUrl(c.ref_images[0]) : "";
    return `<div class="char-card">
      <div class="char-img-wrap">
        ${img ? `<img src="${img}" alt="${esc(c.name)}" loading="lazy" />` : `<div class="empty-state">Chưa có ảnh</div>`}
        <span class="char-id-pill">${esc(c.id)}</span>
      </div>
      <div class="char-body">
        <div class="char-name">${esc(c.name)}</div>
        <div class="char-meta">${esc([c.gender, c.region, c.tone].filter(Boolean).join(" · "))}</div>
        <div class="flex-row">
          <span class="pill cyan mono">${esc(c.subtitle_preset || "SUB-001")}</span>
          <span class="pill">${esc(c.source || "repo")}</span>
        </div>
        <div class="char-actions">
          <button class="btn btn-sm" onclick="copyText('${esc(c.id)}')">Copy ID</button>
          <button class="btn btn-primary btn-sm" style="flex:1" onclick="openCreateJobModal({character_id:'${esc(c.id)}'})">🎬 Dùng Tạo Video</button>
        </div>
      </div>
    </div>`;
  }).join("");
}

function openAddCharModal() { openModal("modal-add-char"); }
async function submitAddChar() {
  try {
    let refPath = "";
    const fInp = document.getElementById("mc-file");
    if (fInp.files && fInp.files[0]) {
      const fd = new FormData();
      fd.append("file", fInp.files[0]);
      fd.append("character_id", document.getElementById("mc-id").value.trim());
      const up = await api("/api/v1/characters/upload-ref", { method: "POST", body: fd });
      refPath = up.path;
    }
    const payload = {
      id: document.getElementById("mc-id").value.trim() || undefined,
      name: document.getElementById("mc-name").value.trim(),
      region: document.getElementById("mc-region").value.trim(),
      tone: document.getElementById("mc-tone").value.trim(),
      appearance_en: document.getElementById("mc-app").value.trim(),
      voice_prompt_en: document.getElementById("mc-voice").value.trim(),
      ref_images: refPath ? [refPath] : [],
    };
    await api("/api/v1/characters", { method: "POST", body: JSON.stringify(payload) });
    closeModal("modal-add-char");
    toast("Đã lưu nhân vật KOC!");
    await loadCharacters();
    await loadHealth();
  } catch (e) { toast(e.message, "err"); }
}

// ---------------- Products & Crawl by ID ----------------
async function loadProducts() {
  const res = await api("/api/v1/products");
  STATE.products = res.products || [];
  const dl = document.getElementById("dl-products");
  dl.innerHTML = STATE.products.map((p) => `<option value="${esc(p.product_id)}">${esc(p.title.slice(0, 60))}</option>`).join("");

  const grid = document.getElementById("products-grid");
  if (!STATE.products.length) {
    grid.innerHTML = `<div class="card empty-state" style="grid-column:1/-1">Chưa có sản phẩm nào. Hãy nhập <b>Product ID TikTok Shop</b> ở trên để tự động crawl ảnh & mô tả!</div>`;
    return;
  }
  grid.innerHTML = STATE.products.map((p) => {
    const thumbs = (p.images || []).slice(0, 6).map((im) => `<img src="${fileUrl(im)}" loading="lazy" />`).join("");
    return `<div class="prod-card">
      <div class="flex-row" style="justify-content:space-between">
        <span class="pill green mono">${esc(p.product_id)}</span>
        <span class="pill">${esc(p.source || "crawl")} · ${(p.images || []).length} ảnh</span>
      </div>
      <div class="prod-thumbs">${thumbs || '<span class="card-sub">Chưa có ảnh</span>'}</div>
      <div class="prod-title">${esc(p.title || "(Không tiêu đề)")}</div>
      <div class="card-sub">${esc([p.price, p.sold_count ? "Đã bán: " + p.sold_count : "", p.shop_name].filter(Boolean).join(" · "))}</div>
      <div class="flex-row" style="margin-top:auto">
        <button class="btn btn-primary btn-sm" style="flex:1" onclick="openCreateJobModal({product_id:'${esc(p.product_id)}'})">🎬 Tạo Video Từ SP Này</button>
        <button class="btn btn-sm" onclick="copyText('${esc(p.product_id)}')">Copy ID</button>
        <button class="btn btn-danger btn-sm" onclick="deleteProduct('${esc(p.product_id)}')">✕</button>
      </div>
    </div>`;
  }).join("");
}

async function runCrawlProducts() {
  const txt = document.getElementById("crawl-input").value.trim();
  if (!txt) { toast("Hãy nhập ít nhất 1 Product ID hoặc link TikTok Shop.", "err"); return; }
  const btn = document.getElementById("btn-crawl");
  btn.disabled = true; btn.textContent = "⏳ Đang crawl...";
  try {
    const r = await api("/api/v1/products/crawl-batch", {
      method: "POST",
      body: JSON.stringify({
        product_inputs_text: txt,
        method: document.getElementById("crawl-method").value,
        force_refresh: document.getElementById("crawl-force").checked,
      }),
    });
    const okN = (r.results || []).filter((x) => x.ok).length;
    const errs = (r.results || []).filter((x) => !x.ok).map((x) => x.error || (x.product && x.product.message) || "Lỗi");
    toast(`Crawl xong: ${okN}/${r.count} sản phẩm thành công.` + (errs.length ? " " + errs[0] : ""), okN > 0 ? "ok" : "err");
    await loadProducts();
    await loadHealth();
  } catch (e) {
    toast(e.message, "err");
  } finally {
    btn.disabled = false; btn.textContent = "🔍 Crawl Sản Phẩm Ngay";
  }
}

async function openTiktokChrome() {
  try {
    const raw = (document.getElementById("crawl-input").value || "").trim().split(/\r?\n/)[0] || "";
    const m = raw.match(/\b(\d{15,22})\b/);
    const r = await api("/api/v1/products/open-tiktok-chrome", {
      method: "POST",
      body: JSON.stringify({ product_id: m ? m[1] : "" }),
    });
    toast(`Đã mở Chrome TikTok (CDP :${r.cdp_port}). Đăng nhập/xác minh xong bấm Crawl Ngay!`);
  } catch (e) { toast(e.message, "err"); }
}

function openManualProdModal() { openModal("modal-manual-prod"); }
async function submitManualProd() {
  try {
    const fd = new FormData();
    fd.append("product_id", document.getElementById("mp-id").value.trim());
    fd.append("title", document.getElementById("mp-title").value.trim());
    fd.append("price", document.getElementById("mp-price").value.trim());
    fd.append("description", document.getElementById("mp-desc").value.trim());
    const fl = document.getElementById("mp-files").files;
    for (let i = 0; i < fl.length; i++) fd.append("files", fl[i]);
    await api("/api/v1/products/manual", { method: "POST", body: fd });
    closeModal("modal-manual-prod");
    toast("Đã thêm sản phẩm thủ công!");
    await loadProducts();
  } catch (e) { toast(e.message, "err"); }
}

async function deleteProduct(pid) {
  if (!confirm(`Xóa sản phẩm ${pid}?`)) return;
  await api(`/api/v1/products/${encodeURIComponent(pid)}`, { method: "DELETE" });
  await loadProducts();
}

// ---------------- Templates Hub ----------------
async function loadCoreTemplates() {
  const [vRes, sRes] = await Promise.all([
    api("/api/v1/templates/video"),
    api("/api/v1/templates/subtitles"),
  ]);
  STATE.videoTemplates = vRes.templates || [];
  STATE.subtitles = sRes.templates || [];
}

async function loadTemplateSubTab(sub) {
  const box = document.getElementById("tpl-content");
  if (sub === "video") {
    box.innerHTML = `<div class="tpl-grid">${STATE.videoTemplates.map((t) => `
      <div class="card">
        <div class="flex-row" style="justify-content:space-between;margin-bottom:8px">
          <span class="pill green mono">#${esc(t.code)}</span>
          <span class="pill cyan">${t.scenes_per_video} cảnh × ${t.scene_duration_sec}s (${t.total_duration_sec}s)</span>
        </div>
        <h3 class="card-title" style="margin-bottom:4px">${esc(t.name)}</h3>
        <div class="card-sub" style="margin-bottom:10px">${esc(t.category)} · ${esc(t.continuity_mode)} · Slide: ${esc(t.overlay_layout)}</div>
        <div class="flex-row" style="margin-bottom:12px">
          ${t.needs_character ? '<span class="pill">Có KOC</span>' : '<span class="pill amber">POV Không Mặt</span>'}
          ${t.has_subtitles ? `<span class="pill mono">${esc(t.default_subtitle_id)}</span>` : '<span class="pill">No Sub</span>'}
          ${t.enable_comment_card ? '<span class="pill cyan">Comment Card</span>' : ''}
          ${t.enable_health_disclaimer ? '<span class="pill amber">Khuyến cáo TPCN</span>' : ''}
        </div>
        <div class="flex-row">
          <button class="btn btn-primary btn-sm" style="flex:1" onclick="openCreateJobModal({template_id:'${esc(t.id)}'})">🎬 Dùng Template</button>
          <button class="btn btn-sm" onclick="openTemplateDocModal('${esc(t.id)}')">📄 Sửa Quy Tắc (${t.docs.length})</button>
        </div>
      </div>`).join("")}</div>`;
  } else if (sub === "subtitles") {
    box.innerHTML = `<div class="tpl-grid">${STATE.subtitles.map((s) => {
      const st = s.settings || s;
      const pcol = st.primary_color || "#FFFFFF";
      const scol = st.secondary_color || "#FFE066";
      const ocol = st.outline_color || "#000000";
      const isBox = Number(st.border_style) === 3;
      const boxBg = st.box_bg_color || "#000000";
      const innerStyle = isBox
        ? `background:${boxBg};padding:4px 10px;border-radius:6px;display:inline-block;`
        : `text-shadow:0 0 3px ${ocol}, 1px 1px 0 ${ocol}, -1px -1px 0 ${ocol};`;
      return `<div class="card">
        <div class="flex-row" style="justify-content:space-between">
          <span class="pill green mono">${esc(s.code || s.id)}</span>
          <span class="pill">${esc(st.animation_style || "karaoke")}</span>
        </div>
        <div style="font-weight:600;margin-top:6px">${esc(s.name || s.id)}</div>
        <div class="sub-preview" style="color:${pcol}">
          <span style="${innerStyle}">SÀN ĐANG <span style="color:${scol}">TRỢ GIÁ</span> CỰC HỜI</span>
        </div>
        <div class="card-sub">${esc(st.font_family || st.font_name || "Arial")} · ${st.font_size || 48}px · ${esc(s.description || "")}</div>
      </div>`;
    }).join("")}</div>`;
  } else if (sub === "role_skills") {
    const r = await api("/api/v1/templates/role-skills");
    box.innerHTML = `<div class="tpl-grid">${(r.role_skills || []).map((f) => `
      <div class="card">
        <div class="card-title mono">${esc(f.filename)}</div>
        <div class="card-sub" style="margin:6px 0 12px">${(f.size / 1024).toFixed(1)} KB</div>
        <button class="btn btn-sm" onclick="viewRoleSkill('${esc(f.filename)}')">📖 Đọc Nội Dung</button>
      </div>`).join("")}</div>`;
  } else if (sub === "char_sheets") {
    const r = await api("/api/v1/templates/character-sheets");
    box.innerHTML = `<div class="tpl-grid">${(r.templates || []).map((c) => `
      <div class="card">
        <span class="pill cyan mono">${esc(c.id || c.code || "")}</span>
        <h3 class="card-title" style="margin:8px 0 4px">${esc(c.name || c.title || "")}</h3>
        <div class="card-sub">${esc((c.description || c.prompt || "").slice(0, 140))}</div>
      </div>`).join("")}</div>`;
  } else if (sub === "thumbnails") {
    const r = await api("/api/v1/templates/thumbnails");
    box.innerHTML = `<div class="card-sub" style="margin-bottom:12px">Tổng ${r.total} mẫu Thumbnail + ${(r.ai_styles || []).length} phong cách AI</div>
      <div class="tpl-grid">${(r.templates || []).map((t) => `
      <div class="card">
        <div class="flex-row" style="justify-content:space-between">
          <span class="pill amber mono">${esc(t.id || "")}</span>
          <span class="pill">${esc(t.category || "")}</span>
        </div>
        <h3 class="card-title" style="margin:8px 0 4px">${esc(t.name || t.title || "")}</h3>
        <div class="card-sub">${esc((t.description || t.layout || "").slice(0, 140))}</div>
      </div>`).join("")}</div>`;
  } else if (sub === "fashion") {
    box.innerHTML = `<div class="flex-row" style="margin-bottom:12px">
      <input class="input" id="fashion-q" style="max-width:340px" placeholder="Tìm OOTD theo từ khóa (áo dài, công sở, streetwear...)" oninput="searchFashion()" />
      <span class="card-sub" id="fashion-count"></span>
    </div><div class="tpl-grid" id="fashion-grid"></div>`;
    searchFashion();
  } else if (sub === "workflows") {
    const r = await api("/api/v1/templates/workflows");
    box.innerHTML = `<div class="tpl-grid">${(r.workflows || []).map((w) => `
      <div class="card">
        <span class="pill green mono">${esc(w.id)}</span>
        <h3 class="card-title" style="margin:8px 0 4px">${esc(w.name)}</h3>
        <div class="card-sub">${w.node_count} nodes · ${esc(w.filename)}</div>
      </div>`).join("")}</div>`;
  }
}

async function searchFashion() {
  const q = (document.getElementById("fashion-q") || {}).value || "";
  const r = await api(`/api/v1/templates/fashion?search=${encodeURIComponent(q)}&limit=36`);
  document.getElementById("fashion-count").textContent = `Hiển thị ${(r.items || []).length} / ${r.total} mẫu OOTD`;
  document.getElementById("fashion-grid").innerHTML = (r.items || []).map((x) => `
    <div class="card">
      <span class="pill cyan mono">${esc(x.id || "")}</span>
      <div style="font-weight:600;margin:6px 0 4px">${esc(x.name || x.title || "")}</div>
      <div class="card-sub">${esc((x.category || "") + " · " + (x.description || x.prompt || "").slice(0, 110))}</div>
    </div>`).join("");
}

async function viewRoleSkill(fn) {
  const r = await api(`/api/v1/templates/role-skills/${encodeURIComponent(fn)}`);
  STATE.activeTplDetail = null;
  document.getElementById("td-title").textContent = fn;
  document.getElementById("td-sub").textContent = "Role Skill Markdown (chỉ xem)";
  document.getElementById("td-file-tabs").innerHTML = "";
  document.getElementById("td-content").value = r.content || "";
  openModal("modal-tpl-doc");
}

async function openTemplateDocModal(tid) {
  const d = await api(`/api/v1/templates/video/${encodeURIComponent(tid)}`);
  STATE.activeTplDetail = d;
  document.getElementById("td-title").textContent = `#${d.code} — ${d.name}`;
  document.getElementById("td-sub").textContent = `Thư mục: templates/${d.folder}`;
  const files = [...Object.keys(d.docs_content || {}), "template_config.json"];
  const tabs = document.getElementById("td-file-tabs");
  tabs.innerHTML = files.map((f, i) => `<button class="subtab ${i === 0 ? "active" : ""}" onclick="selectTplDocFile('${esc(f)}', this)">${esc(f)}</button>`).join("");
  selectTplDocFile(files[0]);
  openModal("modal-tpl-doc");
}

function selectTplDocFile(fn, btn) {
  STATE.activeTplFile = fn;
  if (btn) document.querySelectorAll("#td-file-tabs .subtab").forEach((b) => b.classList.toggle("active", b === btn));
  const d = STATE.activeTplDetail;
  if (!d) return;
  document.getElementById("td-content").value = fn === "template_config.json"
    ? JSON.stringify(d.config || {}, null, 2)
    : (d.docs_content[fn] || "");
}

async function saveTemplateDoc() {
  if (!STATE.activeTplDetail || !STATE.activeTplFile) { closeModal("modal-tpl-doc"); return; }
  try {
    await api(`/api/v1/templates/video/${encodeURIComponent(STATE.activeTplDetail.id)}/doc`, {
      method: "PUT",
      body: JSON.stringify({ filename: STATE.activeTplFile, content: document.getElementById("td-content").value }),
    });
    toast(`Đã lưu ${STATE.activeTplFile}!`);
    closeModal("modal-tpl-doc");
  } catch (e) { toast(e.message, "err"); }
}

// ---------------- Jobs & Create Job Modal ----------------
async function loadJobs(silent = false) {
  const f = (document.getElementById("jobs-filter") || {}).value || "";
  const res = await api(`/api/v1/jobs${f ? "?status=" + encodeURIComponent(f) : ""}`);
  STATE.jobs = res.jobs || [];
  renderJobsTable();
  renderOverviewRecentJobs();
  if (STATE.openJobId && !silent) openJobDrawer(STATE.openJobId);
}

function statusPill(st) {
  if (st === "completed") return `<span class="pill green">Hoàn tất</span>`;
  if (st === "running") return `<span class="pill cyan">Đang chạy</span>`;
  if (st === "queued") return `<span class="pill amber">Đang chờ</span>`;
  if (st === "failed") return `<span class="pill red">Lỗi</span>`;
  return `<span class="pill">${esc(st)}</span>`;
}

function renderJobsTable() {
  const tb = document.getElementById("jobs-tbody");
  if (!STATE.jobs.length) {
    tb.innerHTML = `<tr><td colspan="6" class="empty-state">Chưa có job nào. Nhấn <b>"+ Tạo Video / Lô SLL"</b> để bắt đầu!</td></tr>`;
    return;
  }
  tb.innerHTML = STATE.jobs.map((j) => `
    <tr style="cursor:pointer" onclick="openJobDrawer('${j.id}')">
      <td><b>${esc(j.job_name)}</b><div class="card-sub mono">${esc(j.id)}${j.batch_id ? " · " + esc(j.batch_id) : ""}</div></td>
      <td class="mono">${esc(j.template_id)}</td>
      <td class="mono" style="font-size:12px">${esc(j.product_id || "—")} / ${esc(j.character_id || "POV")}</td>
      <td>${statusPill(j.status)}<div class="card-sub">${esc((j.stage_msg || "").slice(0, 42))}</div></td>
      <td style="min-width:120px">
        <div class="prog-bar"><div class="prog-fill" style="width:${Math.min(100, j.progress || 0)}%"></div></div>
        <div class="card-sub mono">${Math.round(j.progress || 0)}%</div>
      </td>
      <td onclick="event.stopPropagation()">
        <div class="flex-row">
          <button class="btn btn-cyan btn-sm" onclick="openJobDrawer('${j.id}')">Chi tiết</button>
          ${j.status === "running" || j.status === "queued" ? `<button class="btn btn-amber btn-sm" onclick="stopJob('${j.id}')">Dừng</button>` : ""}
          <button class="btn btn-danger btn-sm" onclick="deleteJob('${j.id}')">✕</button>
        </div>
      </td>
    </tr>`).join("");
}

function renderOverviewRecentJobs() {
  const el = document.getElementById("overview-recent-jobs");
  if (!STATE.jobs.length) { el.innerHTML = `<div class="empty-state">Chưa có video nào được tạo.</div>`; return; }
  el.className = "";
  el.innerHTML = STATE.jobs.slice(0, 5).map((j) => `
    <div style="display:flex;align-items:center;justify-content:space-between;padding:8px 0;border-bottom:1px solid var(--border);cursor:pointer" onclick="openJobDrawer('${j.id}')">
      <div><b>${esc(j.job_name.slice(0, 46))}</b><div class="card-sub">${esc(j.stage_msg || "")}</div></div>
      <div>${statusPill(j.status)}</div>
    </div>`).join("");
}

function openCreateJobModal(prefill = {}) {
  const tplSel = document.getElementById("cj-template");
  tplSel.innerHTML = STATE.videoTemplates.map((t) => `<option value="${esc(t.id)}">#${esc(t.code)} — ${esc(t.name)} (${t.scenes_per_video}×${t.scene_duration_sec}s)</option>`).join("");
  if (prefill.template_id) tplSel.value = prefill.template_id;

  const chSel = document.getElementById("cj-char");
  chSel.innerHTML = `<option value="">— Không dùng nhân vật (POV / Sản phẩm) —</option>` +
    STATE.characters.map((c) => `<option value="${esc(c.id)}">${esc(c.id)} — ${esc(c.name)} (${esc(c.region || c.tone)})</option>`).join("");
  chSel.value = prefill.character_id !== undefined ? prefill.character_id : (STATE.characters[0] ? "nv4" : "");

  const subSel = document.getElementById("cj-sub");
  subSel.innerHTML = STATE.subtitles.map((s) => `<option value="${esc(s.code || s.id)}">${esc(s.code || s.id)} — ${esc(s.name)}</option>`).join("");

  if (prefill.product_id) document.getElementById("cj-product").value = prefill.product_id;
  document.getElementById("cj-scenes-json").value = "";
  setJobMode("single");
  onJobTemplateChange();
  openModal("modal-create-job");
}

function setJobMode(mode) {
  STATE.jobMode = mode;
  document.querySelectorAll("#job-mode-tabs .subtab").forEach((b) => b.classList.toggle("active", b.dataset.mode === mode));
  document.getElementById("cj-single-box").style.display = mode === "single" ? "block" : "none";
  document.getElementById("cj-batch-box").style.display = mode === "batch" ? "block" : "none";
  document.getElementById("cj-script-section").style.display = mode === "single" ? "block" : "none";
}

function onJobTemplateChange() {
  const tid = document.getElementById("cj-template").value;
  const t = STATE.videoTemplates.find((x) => x.id === tid);
  if (!t) return;
  document.getElementById("cj-nscenes").value = t.scenes_per_video || 3;
  document.getElementById("cj-dur").value = t.scene_duration_sec || 10;
  document.getElementById("cj-continuity").value = t.continuity_mode || "anchor_locked";
  document.getElementById("cj-overlay").value = t.overlay_layout || "top_left";
  if (t.default_subtitle_id) document.getElementById("cj-sub").value = t.default_subtitle_id;
  document.getElementById("cj-comment-en").checked = !!t.enable_comment_card;
  document.getElementById("cj-disc-en").checked = !!t.enable_health_disclaimer;
  if (!t.needs_character) document.getElementById("cj-char").value = "";
}

async function previewAutoScript() {
  try {
    const r = await api("/api/v1/scripts/generate", {
      method: "POST",
      body: JSON.stringify({
        template_id: document.getElementById("cj-template").value,
        product_id: document.getElementById("cj-product").value.trim(),
        character_id: document.getElementById("cj-char").value,
        num_scenes: parseInt(document.getElementById("cj-nscenes").value, 10) || 3,
        scene_duration_sec: parseInt(document.getElementById("cj-dur").value, 10) || 10,
      }),
    });
    document.getElementById("cj-scenes-json").value = JSON.stringify(r.plan.scenes, null, 2);
    toast("Đã sinh kịch bản mẫu 10s! Bạn có thể chỉnh sửa trực tiếp trước khi chạy.");
  } catch (e) { toast(e.message, "err"); }
}

async function submitCreateJob() {
  const basePost = {
    subtitle: { enabled: true, template_id: document.getElementById("cj-sub").value },
    product_slide_overlay: { enabled: document.getElementById("cj-overlay").value !== "none", layout: document.getElementById("cj-overlay").value },
    comment_card: { enabled: document.getElementById("cj-comment-en").checked },
    health_disclaimer: { enabled: document.getElementById("cj-disc-en").checked, text: "Thực phẩm này không phải là thuốc\\Nvà không có tác dụng thay thế thuốc chữa bệnh" },
  };
  const common = {
    template_id: document.getElementById("cj-template").value,
    character_id: document.getElementById("cj-char").value,
    num_scenes: parseInt(document.getElementById("cj-nscenes").value, 10) || 3,
    scene_duration_sec: parseInt(document.getElementById("cj-dur").value, 10) || 10,
    continuity_mode: document.getElementById("cj-continuity").value,
    post_production: basePost,
  };
  try {
    if (STATE.jobMode === "batch") {
      const pids = document.getElementById("cj-batch-pids").value.split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
      if (!pids.length) { toast("Cần nhập ít nhất 1 Product ID để chạy SLL.", "err"); return; }
      const r = await api("/api/v1/jobs/batch", {
        method: "POST",
        body: JSON.stringify({ defaults: common, items: pids.map((pid) => ({ product_id: pid })) }),
      });
      toast(`Đã tạo lô SLL ${r.batch_id} gồm ${r.count} video!`);
    } else {
      const payload = {
        ...common,
        product_id: document.getElementById("cj-product").value.trim(),
        job_name: document.getElementById("cj-name").value.trim() || undefined,
      };
      const rawSc = document.getElementById("cj-scenes-json").value.trim();
      if (rawSc) payload.scenes = JSON.parse(rawSc);
      const r = await api("/api/v1/jobs", { method: "POST", body: JSON.stringify(payload) });
      toast(`Đã xếp hàng job ${r.job.id}!`);
    }
    closeModal("modal-create-job");
    switchTab("jobs");
    await loadJobs();
  } catch (e) { toast(e.message, "err"); }
}

async function openJobDrawer(jid) {
  STATE.openJobId = jid;
  const j = await api(`/api/v1/jobs/${jid}`);
  const subOpts = STATE.subtitles.map((s) => `<option value="${esc(s.code || s.id)}" ${(j.config?.post_production?.subtitle?.template_id === (s.code || s.id)) ? "selected" : ""}>${esc(s.code || s.id)} — ${esc(s.name)}</option>`).join("");
  const curLay = j.config?.post_production?.product_slide_overlay?.layout || "top_left";
  const body = document.getElementById("drawer-job-body");
  body.innerHTML = `
    <div class="card-header">
      <div>
        <h2 class="card-title">${esc(j.job_name)}</h2>
        <div class="card-sub mono">${esc(j.id)} · ${esc(j.template_id)} · ${esc(j.stage_msg)}</div>
      </div>
      <button class="btn btn-sm" onclick="closeJobDrawer()">✕</button>
    </div>
    <div class="flex-row" style="margin-bottom:14px">
      ${statusPill(j.status)}
      <span class="pill mono">${Math.round(j.progress || 0)}%</span>
      ${j.product_id ? `<span class="pill">SP: ${esc(j.product_id)}</span>` : ""}
      ${j.character_id ? `<span class="pill cyan">KOC: ${esc(j.character_id)}</span>` : ""}
    </div>
    ${j.error ? `<div class="card" style="border-color:var(--danger);color:#fca5a5;margin-bottom:14px"><b>Lỗi:</b> ${esc(j.error)}</div>` : ""}

    ${j.final_video_path ? `
      <div class="card" style="margin-bottom:14px">
        <div class="card-header"><h3 class="card-title">🎥 Video Final 1080p</h3><a class="btn btn-cyan btn-sm" href="${fileUrl(j.final_video_path)}" download>⬇ Tải MP4</a></div>
        <video controls style="width:100%;max-height:380px;border-radius:8px;background:#000" src="${fileUrl(j.final_video_path)}&t=${Date.now()}"></video>
      </div>
      <div class="card" style="margin-bottom:14px">
        <h3 class="card-title" style="margin-bottom:10px">⚡ Fast Remux 2s (Đổi Sub / Ảnh Góc Không Gọi Lại Muse)</h3>
        <div class="form-row">
          <div><label class="label">Mẫu phụ đề mới</label><select class="select" id="rmx-sub">${subOpts}</select></div>
          <div><label class="label">Bố cục ảnh góc</label>
            <select class="select" id="rmx-ov">
              <option value="top_left" ${curLay==="top_left"?"selected":""}>Góc trên trái (390px)</option>
              <option value="top_left_compact" ${curLay==="top_left_compact"?"selected":""}>Góc trên trái gọn (310px)</option>
              <option value="top_right_compact" ${curLay==="top_right_compact"?"selected":""}>Góc trên phải (310px)</option>
              <option value="cta_white_card" ${curLay==="cta_white_card"?"selected":""}>Thẻ trắng CTA</option>
              <option value="health_center_showcase" ${curLay==="health_center_showcase"?"selected":""}>Giữa màn hình (800px)</option>
              <option value="none" ${curLay==="none"?"selected":""}>Tắt ảnh góc</option>
            </select>
          </div>
        </div>
        <button class="btn btn-primary btn-sm" onclick="runFastRemux('${j.id}')">⚡ Remux Lại Ngay (~2s)</button>
      </div>` : ""}

    ${j.anchor_path ? `<div class="card" style="margin-bottom:14px"><h3 class="card-title" style="margin-bottom:8px">🖼️ Ảnh Gốc (Anchor)</h3><img src="${fileUrl(j.anchor_path)}" style="max-height:220px;border-radius:8px" /></div>` : ""}

    <h3 class="card-title" style="margin-bottom:8px">🎞️ Các Phân Cảnh 10s (${(j.scenes || []).length})</h3>
    ${(j.scenes || []).map((s) => `
      <div class="card" style="margin-bottom:10px">
        <div class="flex-row" style="justify-content:space-between;margin-bottom:6px">
          <b>Cảnh #${s.scene_number}: ${esc(s.title)}</b>
          <div class="flex-row">
            ${statusPill(s.status)}
            <button class="btn btn-amber btn-sm" onclick="retryScene('${j.id}', ${s.scene_number})">↻ Retry Cảnh</button>
          </div>
        </div>
        <div class="card-sub" style="margin-bottom:6px">${esc((s.video_prompt || "").slice(0, 180))}...</div>
        ${s.video_path ? `<video controls style="width:100%;max-height:200px;border-radius:6px;background:#000" src="${fileUrl(s.video_path)}"></video>` : ""}
        ${s.error ? `<div style="color:#fca5a5;font-size:12px;margin-top:4px">${esc(s.error)}</div>` : ""}
      </div>`).join("")}
  `;
  document.getElementById("drawer-job").classList.add("open");
}

function closeJobDrawer() {
  STATE.openJobId = null;
  document.getElementById("drawer-job").classList.remove("open");
}

async function retryScene(jid, snum) {
  try {
    await api(`/api/v1/jobs/${jid}/retry-scene`, { method: "POST", body: JSON.stringify({ scene_numbers: [snum] }) });
    toast(`Đang render lại phân cảnh #${snum}...`);
    await loadJobs();
  } catch (e) { toast(e.message, "err"); }
}

async function runFastRemux(jid) {
  toast("Đang Fast Remux 1080p...");
  try {
    const r = await api(`/api/v1/jobs/${jid}/remux`, {
      method: "POST",
      body: JSON.stringify({
        post_production: {
          subtitle: { enabled: true, template_id: document.getElementById("rmx-sub").value },
          product_slide_overlay: { enabled: document.getElementById("rmx-ov").value !== "none", layout: document.getElementById("rmx-ov").value },
        },
      }),
    });
    toast(`Fast Remux xong trong ${r.elapsed_sec}s!`);
    await openJobDrawer(jid);
  } catch (e) { toast(e.message, "err"); }
}

async function stopJob(jid) {
  await api(`/api/v1/jobs/${jid}/stop`, { method: "POST" });
  toast("Đã gửi lệnh dừng job.");
  await loadJobs();
}

async function deleteJob(jid) {
  if (!confirm("Xóa job này?")) return;
  await api(`/api/v1/jobs/${jid}`, { method: "DELETE" });
  await loadJobs();
}

// ---------------- Agent / MCP Tab ----------------
async function loadAgentSettings() {
  const [st, cfgs] = await Promise.all([api("/api/v1/settings"), api("/api/v1/mcp/configs")]);
  STATE.mcpConfigs = cfgs;
  document.getElementById("cfg-api-key").value = st.api_key || "";
  document.getElementById("cfg-mcp-token").value = st.mcp_token || "";
  document.getElementById("cfg-backend").value = st.execution_backend || "auto";
  document.getElementById("cfg-encoder").value = st.video_encoder || "auto";
  document.getElementById("cfg-concurrency").value = st.global_max_concurrency || 12;
  document.getElementById("cfg-mcp-enabled").value = String(!!st.mcp_enabled);
  renderMcpCfgCode();
}

function renderMcpCfgCode() {
  const c = STATE.mcpConfigs;
  if (!c) return;
  const el = document.getElementById("mcp-cfg-code");
  if (STATE.mcpCfgTab === "toml") el.textContent = c.codex_toml;
  else if (STATE.mcpCfgTab === "curl") el.textContent = c.curl_sample;
  else el.textContent = c.antigravity_claude_cursor_json;
}

async function saveAgentSettings() {
  await api("/api/v1/settings", {
    method: "PATCH",
    body: JSON.stringify({
      execution_backend: document.getElementById("cfg-backend").value,
      video_encoder: document.getElementById("cfg-encoder").value,
      global_max_concurrency: parseInt(document.getElementById("cfg-concurrency").value, 10) || 12,
      mcp_enabled: document.getElementById("cfg-mcp-enabled").value === "true",
    }),
  });
  toast("Đã lưu cấu hình!");
  await loadHealth();
}

async function rotateKeys() {
  if (!confirm("Xoay mới API Key & MCP Token? Các AI Agent cũ sẽ cần cập nhật key mới.")) return;
  const r = await api("/api/v1/settings/rotate-keys", { method: "POST", body: "{}" });
  STATE.apiKey = r.api_key;
  STATE.mcpToken = r.mcp_token;
  toast("Đã tạo mới API Key & MCP Token!");
  await loadAgentSettings();
}

async function loadMcpAudit() {
  const r = await api("/api/v1/mcp/audit");
  const tb = document.getElementById("mcp-audit-tbody");
  const rows = r.audit || [];
  if (!rows.length) { tb.innerHTML = `<tr><td colspan="5" class="empty-state">Chưa có lệnh MCP nào được gọi.</td></tr>`; return; }
  tb.innerHTML = rows.map((x) => `<tr>
    <td class="mono">${esc(x.time)}</td>
    <td class="mono">${esc(x.tool)}</td>
    <td>${x.ok ? '<span class="pill green">OK</span>' : '<span class="pill red">Lỗi</span>'}</td>
    <td class="mono">${x.elapsed_ms} ms</td>
    <td>${esc(x.note || "")}</td>
  </tr>`).join("");
}

// ---------------- Live WebSocket Log Dock ----------------
function connectLogWS() {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  const ws = new WebSocket(`${proto}//${location.host}/ws/logs`);
  ws.onmessage = (ev) => {
    try { appendLogLine(JSON.parse(ev.data)); } catch {}
  };
  ws.onclose = () => setTimeout(connectLogWS, 4000);
}

function appendLogLine(e) {
  const body = document.getElementById("log-dock-body");
  const div = document.createElement("div");
  div.className = `log-line ${e.level || "info"}`;
  div.innerHTML = `<span class="log-time">[${esc(e.time)}]</span><span class="log-cat">[${esc(e.category)}]</span><span>${esc(e.msg)}</span>`;
  body.appendChild(div);
  if (body.children.length > 250) body.removeChild(body.firstChild);
  body.scrollTop = body.scrollHeight;
  STATE.logCount += 1;
  document.getElementById("log-count").textContent = STATE.logCount;
}

function toggleLogDock() {
  const d = document.getElementById("log-dock");
  const open = d.classList.toggle("open");
  document.getElementById("log-toggle-lbl").textContent = open ? "▼ Thu gọn" : "▲ Mở rộng";
}

function openModal(id) { document.getElementById(id).classList.add("open"); }
function closeModal(id) { document.getElementById(id).classList.remove("open"); }

window.addEventListener("DOMContentLoaded", bootstrap);
