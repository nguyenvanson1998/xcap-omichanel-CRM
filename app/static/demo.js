const state = {
  token: localStorage.getItem("xcap_demo_token") || "",
  user: null,
  bootstrap: { kocs: [], campaigns: [], users: [] },
  conversations: [],
  selectedId: localStorage.getItem("xcap_selected_conversation") || "",
  messages: [],
  risks: [],
  audits: [],
};

const $ = (id) => document.getElementById(id);

const els = {
  accountSelect: $("accountSelect"),
  loginBtn: $("loginBtn"),
  sessionLabel: $("sessionLabel"),
  kocSelect: $("kocSelect"),
  campaignSelect: $("campaignSelect"),
  channelSelect: $("channelSelect"),
  createConversationBtn: $("createConversationBtn"),
  webhookChannel: $("webhookChannel"),
  externalSender: $("externalSender"),
  webhookContent: $("webhookContent"),
  sendWebhookBtn: $("sendWebhookBtn"),
  conversationCount: $("conversationCount"),
  riskCount: $("riskCount"),
  auditCount: $("auditCount"),
  conversationList: $("conversationList"),
  refreshBtn: $("refreshBtn"),
  conversationTitle: $("conversationTitle"),
  conversationMeta: $("conversationMeta"),
  statusSelect: $("statusSelect"),
  statusBtn: $("statusBtn"),
  messageList: $("messageList"),
  messageContent: $("messageContent"),
  addMessageBtn: $("addMessageBtn"),
  dealPrice: $("dealPrice"),
  benchmarkPrice: $("benchmarkPrice"),
  approvalStatus: $("approvalStatus"),
  evaluateRiskBtn: $("evaluateRiskBtn"),
  llmReviewBtn: $("llmReviewBtn"),
  riskList: $("riskList"),
  auditList: $("auditList"),
  toast: $("toast"),
};

function authHeaders() {
  return state.token ? { Authorization: `Bearer ${state.token}` } : {};
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(),
      ...(options.headers || {}),
    },
  });
  const text = await response.text();
  const data = text ? JSON.parse(text) : null;
  if (!response.ok) {
    const detail = data?.detail || data?.message || response.statusText;
    throw new Error(Array.isArray(detail) ? detail.map((item) => item.msg).join(", ") : detail);
  }
  return data;
}

function toast(message) {
  const toastText = $("toastText");
  if (toastText) toastText.textContent = message;
  els.toast.classList.add("show");
  window.clearTimeout(toast.timer);
  toast.timer = window.setTimeout(() => els.toast.classList.remove("show"), 2800);
}

function formatMoney(value) {
  if (value === null || value === undefined || value === "") return "0";
  return Number(value).toLocaleString("vi-VN");
}

function shortId(id) {
  return id ? id.slice(0, 8) : "N/A";
}

function byId(items) {
  return Object.fromEntries(items.map((item) => [item.id, item]));
}

function selectedConversation() {
  return state.conversations.find((item) => item.id === state.selectedId) || null;
}

function kocName(id) {
  const kocs = byId(state.bootstrap.kocs);
  return kocs[id]?.display_name || "Unknown KOC";
}

function campaignName(id) {
  const campaigns = byId(state.bootstrap.campaigns);
  return campaigns[id]?.name || "Unknown Campaign";
}

function userName(id) {
  const users = byId(state.bootstrap.users);
  return users[id]?.full_name || "Unassigned";
}

function avatarColor(name) {
  const colors = ["#0b57d0", "#137333", "#b06000", "#b3261e", "#681da8", "#00639b", "#1a73e8", "#c5221f"];
  let hash = 0;
  for (let i = 0; i < name.length; i++) {
    hash = name.charCodeAt(i) + ((hash << 5) - hash);
  }
  const index = Math.abs(hash) % colors.length;
  return colors[index];
}

function getInitials(name) {
  if (!name) return "?";
  return name
    .split(" ")
    .map((n) => n[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
}

function fillSelect(select, items, getLabel) {
  select.innerHTML = "";
  for (const item of items) {
    const option = document.createElement("option");
    option.value = item.id;
    option.textContent = getLabel(item);
    select.appendChild(option);
  }
}

function renderBootstrap() {
  fillSelect(els.kocSelect, state.bootstrap.kocs, (koc) => {
    const tier = koc.tier ? ` · Tier ${koc.tier}` : "";
    return `${koc.display_name}${tier}`;
  });
  fillSelect(els.campaignSelect, state.bootstrap.campaigns, (campaign) => campaign.name);
}

function renderSession() {
  if (!state.user) {
    els.sessionLabel.textContent = "Guest Mode";
    if ($("avatarInitials")) $("avatarInitials").textContent = "XC";
    return;
  }
  
  els.sessionLabel.textContent = state.user.full_name;
  
  if ($("avatarInitials")) {
    $("avatarInitials").textContent = getInitials(state.user.full_name);
  }
}

function renderConversations() {
  els.conversationCount.textContent = String(state.conversations.length);
  els.conversationList.innerHTML = "";

  if (state.conversations.length === 0) {
    els.conversationList.innerHTML = `<div class="empty">No conversations yet.</div>`;
    return;
  }

  for (const conversation of state.conversations) {
    const button = document.createElement("button");
    const isActive = conversation.id === state.selectedId;
    button.className = `conversation-item${isActive ? " active" : ""}`;
    button.type = "button";
    
    const statusClass = `status-${conversation.status}`;
    const name = kocName(conversation.koc_profile_id);
    
    button.innerHTML = `
      <div class="item-title">
        <span>${name}</span>
        <span class="pill ${conversation.channel}">${conversation.channel}</span>
      </div>
      <div class="item-meta">
        <span>Campaign: ${campaignName(conversation.campaign_id)}</span>
      </div>
      <div class="item-meta" style="margin-top: 4px;">
        <span class="status-badge ${statusClass}">${conversation.status.replace(/_/g, " ")}</span>
        <span>Owner: ${userName(conversation.owner_user_id)}</span>
      </div>
    `;
    button.addEventListener("click", () => selectConversation(conversation.id));
    els.conversationList.appendChild(button);
  }
}

function renderConversationHeader() {
  const conversation = selectedConversation();
  const activeChatAvatar = $("activeChatAvatar");
  
  if (!conversation) {
    els.conversationTitle.textContent = "Select a Thread";
    els.conversationMeta.textContent = "Click a conversation from the Inbox sidebar to begin negotiation.";
    els.statusSelect.value = "new_lead";
    if (activeChatAvatar) {
      activeChatAvatar.textContent = "?";
      activeChatAvatar.style.background = "#5f6368";
    }
    return;
  }

  const name = kocName(conversation.koc_profile_id);
  
  if (activeChatAvatar) {
    activeChatAvatar.textContent = getInitials(name);
    activeChatAvatar.style.background = avatarColor(name);
  }

  els.conversationTitle.textContent = name;
  els.conversationMeta.textContent = `${conversation.channel.toUpperCase()} Thread · Campaign: ${campaignName(conversation.campaign_id)} · Ref: ${shortId(conversation.id)}`;
  els.statusSelect.value = conversation.status;

  const koc = byId(state.bootstrap.kocs)[conversation.koc_profile_id];
  if (koc?.benchmark_price) {
    els.benchmarkPrice.value = Math.round(koc.benchmark_price);
  }
}

function renderMessages() {
  els.messageList.innerHTML = "";
  if (!selectedConversation()) {
    els.messageList.innerHTML = `
      <div class="empty" style="margin: auto 24px;">
        <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="margin-bottom: 12px; color: var(--m3-text-muted);"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>
        <p>Open a conversation from the Inbox to start booking negotiation.</p>
      </div>
    `;
    return;
  }
  if (state.messages.length === 0) {
    els.messageList.innerHTML = `
      <div class="empty" style="margin: auto 24px;">
        <p>No messages logged yet. Use the Webhook Simulator to trigger inbound messages.</p>
      </div>
    `;
    return;
  }
  
  const conversation = selectedConversation();
  const name = kocName(conversation.koc_profile_id);
  const userDisp = state.user ? state.user.full_name : "Booker";

  for (const message of state.messages) {
    const div = document.createElement("div");
    div.className = `message ${message.direction}`;
    
    const isOutbound = message.direction === "outbound" || message.direction === "manual";
    const senderName = isOutbound ? userDisp : name;
    
    div.innerHTML = `
      <div class="message-meta">
        <span>${senderName} · ${message.direction.toUpperCase()}</span>
        <span>${new Date(message.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
      </div>
      <div class="message-bubble-wrapper">
        <div class="message-content"></div>
      </div>
    `;
    div.querySelector(".message-content").textContent = message.content;
    els.messageList.appendChild(div);
  }
  els.messageList.scrollTop = els.messageList.scrollHeight;
}

function renderRisks() {
  els.riskCount.textContent = String(state.risks.length);
  els.riskList.innerHTML = "";
  
  const gaugeBar = $("riskGaugeBar");
  const gaugeText = $("gaugeStatusText");
  
  if (!selectedConversation()) {
    els.riskList.innerHTML = `<div class="empty">No active conversation selected to run risk matrix audit.</div>`;
    if (gaugeBar) {
      gaugeBar.className = "gauge-bar-m3 safe";
      gaugeBar.style.width = "0%";
    }
    if (gaugeText) {
      gaugeText.textContent = "N/A";
      gaugeText.className = "gauge-status-m3 bg-success";
    }
    return;
  }

  // Calculate highest severity risk
  let highestSeverity = "none";
  for (const risk of state.risks) {
    if (risk.severity === "high") {
      highestSeverity = "high";
      break;
    } else if (risk.severity === "medium") {
      highestSeverity = "medium";
    }
  }

  // Update dynamic Material 3 Risk Meter Gauge
  if (gaugeBar && gaugeText) {
    if (highestSeverity === "high") {
      gaugeBar.className = "gauge-bar-m3 danger";
      gaugeBar.style.width = "100%";
      gaugeText.textContent = "CRITICAL ALERT";
      gaugeText.className = "gauge-status-m3 bg-danger";
    } else if (highestSeverity === "medium") {
      gaugeBar.className = "gauge-bar-m3 warning";
      gaugeBar.style.width = "60%";
      gaugeText.textContent = "ELEVATED RISK";
      gaugeText.className = "gauge-status-m3 bg-warning";
    } else {
      gaugeBar.className = "gauge-bar-m3 safe";
      gaugeBar.style.width = "10%";
      gaugeText.textContent = "SAFE MATRIX";
      gaugeText.className = "gauge-status-m3 bg-success";
    }
  }

  if (state.risks.length === 0) {
    els.riskList.innerHTML = `
      <div class="empty" style="margin: auto 16px;">
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#137333" stroke-width="2.5" style="margin-bottom: 8px;"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>
        <p>No active compliance violations detected. Deal price meets margins.</p>
      </div>
    `;
    return;
  }

  for (const risk of state.risks) {
    const div = document.createElement("div");
    div.className = `flag ${risk.severity}`;
    
    const iconSvg = risk.severity === "high"
      ? `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#b3261e" stroke-width="2.5" style="flex-shrink:0;"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>`
      : `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#b06000" stroke-width="2.5" style="flex-shrink:0;"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>`;

    div.innerHTML = `
      <div class="flag-title">
        ${iconSvg}
        <span>${risk.type.replace(/_/g, " ").toUpperCase()}</span>
      </div>
      <div class="flag-reason"><b>${risk.severity.toUpperCase()}</b> · ${risk.reason}</div>
    `;
    els.riskList.appendChild(div);
  }
}

function renderAudits() {
  els.auditCount.textContent = String(state.audits.length);
  els.auditList.innerHTML = "";
  if (!selectedConversation()) {
    els.auditList.innerHTML = `<div class="empty">Select a thread from Inbox to load compliance operations logs.</div>`;
    return;
  }
  if (state.audits.length === 0) {
    els.auditList.innerHTML = `<div class="empty">No auditable transactions logged for this thread.</div>`;
    return;
  }
  for (const audit of state.audits) {
    const div = document.createElement("div");
    div.className = "audit-row";
    
    let dotIcon = "📝";
    if (audit.action.toLowerCase().includes("status")) {
      dotIcon = "⚙️";
    } else if (audit.action.toLowerCase().includes("message")) {
      dotIcon = "💬";
    } else if (audit.action.toLowerCase().includes("risk") || audit.action.toLowerCase().includes("evaluate")) {
      dotIcon = "🛡️";
    } else if (audit.action.toLowerCase().includes("login") || audit.action.toLowerCase().includes("auth")) {
      dotIcon = "🔑";
    }
    
    div.innerHTML = `
      <div class="audit-dot">${dotIcon}</div>
      <div class="audit-card">
        <div class="audit-action">${audit.action.replace(/_/g, " ")}</div>
        <div class="audit-meta">
          <span>📅 ${new Date(audit.created_at).toLocaleString()}</span>
          <span>Target: <b>${audit.entity_type}:${shortId(audit.entity_id)}</b></span>
        </div>
      </div>
    `;
    els.auditList.appendChild(div);
  }
}

function renderAll() {
  renderSession();
  renderBootstrap();
  renderConversations();
  renderConversationHeader();
  renderMessages();
  renderRisks();
  renderAudits();
}

async function login() {
  const email = els.accountSelect.value;
  const data = await api("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password: "password123" }),
  });
  state.token = data.access_token;
  localStorage.setItem("xcap_demo_token", state.token);
  await loadData();
  toast(`Authenticated as ${state.user?.full_name || email}`);
}

async function loadBootstrap() {
  const data = await api("/demo/bootstrap");
  state.user = data.current_user;
  state.bootstrap = data;
}

async function loadConversations() {
  state.conversations = await api("/conversations");
  if (!state.selectedId || !state.conversations.some((item) => item.id === state.selectedId)) {
    state.selectedId = state.conversations[0]?.id || "";
  }
  if (state.selectedId) {
    localStorage.setItem("xcap_selected_conversation", state.selectedId);
  }
}

async function loadConversationDetail() {
  if (!state.selectedId) {
    state.messages = [];
    state.risks = [];
    state.audits = [];
    return;
  }
  const [messages, risks, audits] = await Promise.all([
    api(`/conversations/${state.selectedId}/messages`),
    api(`/conversations/${state.selectedId}/risk-flags`),
    api(`/conversations/${state.selectedId}/audit-logs`),
  ]);
  state.messages = messages;
  state.risks = risks;
  state.audits = audits;
}

async function loadData() {
  if (!state.token) {
    renderAll();
    return;
  }
  await loadBootstrap();
  await loadConversations();
  await loadConversationDetail();
  renderAll();
}

async function selectConversation(id) {
  state.selectedId = id;
  localStorage.setItem("xcap_selected_conversation", id);
  await loadConversationDetail();
  renderAll();
}

async function createConversation() {
  if (!state.token) await login();
  const payload = {
    koc_profile_id: els.kocSelect.value,
    campaign_id: els.campaignSelect.value,
    channel: els.channelSelect.value,
  };
  const conversation = await api("/conversations", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  state.selectedId = conversation.id;
  await loadData();
  toast("New manual booking channel initialized!");
  switchTab("inbox");
}

async function addMessage() {
  const conversation = selectedConversation();
  if (!conversation) {
    toast("Open an active thread from the inbox first");
    return;
  }
  const content = els.messageContent.value.trim();
  if (!content) {
    toast("Outbound content cannot be empty");
    return;
  }
  await api(`/conversations/${conversation.id}/messages`, {
    method: "POST",
    body: JSON.stringify({ content, channel: conversation.channel, direction: "outbound" }),
  });
  els.messageContent.value = "";
  await loadData();
  toast("Negotiation proposal dispatched!");
}

async function updateStatus() {
  const conversation = selectedConversation();
  if (!conversation) {
    toast("No active thread selected");
    return;
  }
  const payload = { status: els.statusSelect.value };
  if (payload.status === "lost") payload.reason = "Unmet pricing criteria or rejected terms";
  await api(`/conversations/${conversation.id}/status`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
  await loadData();
  toast(`Pipeline state updated to ${payload.status.replace(/_/g, " ").toUpperCase()}`);
}

async function sendWebhook() {
  const channel = els.webhookChannel.value;
  const externalSender = els.externalSender.value.trim() || "wa-koc-889";
  const content = els.webhookContent.value.trim();
  if (!content) {
    toast("Plaintext webhook event payload is empty");
    return;
  }
  const messageId = `${channel}-${externalSender}-${Date.now()}`;
  const response = await api(`/webhooks/${channel}`, {
    method: "POST",
    headers: { "X-XCAP-Signature": "xcap-webhook-secret" },
    body: JSON.stringify({
      external_event_id: `evt-${messageId}`,
      external_message_id: messageId,
      external_sender_id: externalSender,
      sender_display_name: externalSender,
      content,
    }),
  });
  if (response.conversation_id) state.selectedId = response.conversation_id;
  await loadData();
  toast(response.duplicate ? "Duplicate webhook event cached" : "Omnichannel webhook ingested successfully!");
  switchTab("inbox");
}

async function evaluateRisk() {
  const conversation = selectedConversation();
  if (!conversation) {
    toast("Select a thread first");
    return;
  }
  await api("/risk/evaluate", {
    method: "POST",
    body: JSON.stringify({
      conversation_id: conversation.id,
      deal_price: Number(els.dealPrice.value || 0),
      approval_status: els.approvalStatus.value,
      koc_benchmark_price: Number(els.benchmarkPrice.value || 0),
      pipeline_status: conversation.status,
    }),
  });
  await loadData();
  toast("Price matrix criteria evaluated!");
}

async function llmReviewRisk() {
  const conversation = selectedConversation();
  if (!conversation) {
    toast("Select a thread first");
    return;
  }
  
  const gaugeText = $("gaugeStatusText");
  if (gaugeText) {
    gaugeText.textContent = "AI REVIEWING...";
    gaugeText.className = "gauge-status-m3 bg-warning";
  }
  
  try {
    const response = await api("/risk/llm-review", {
      method: "POST",
      body: JSON.stringify({
        conversation_id: conversation.id,
        deal_price: Number(els.dealPrice.value || 0),
        approval_status: els.approvalStatus.value,
        koc_benchmark_price: Number(els.benchmarkPrice.value || 0),
        pipeline_status: conversation.status,
        persist: true,
      }),
    });
    await loadData();
    toast(`AI Risk Analysis complete via ${response.provider}!`);
  } catch (err) {
    handleError(err);
  }
}

function switchTab(tabId) {
  document.querySelectorAll(".rail-item").forEach((item) => {
    if (item.dataset.tab === tabId) {
      item.classList.add("active");
    } else {
      item.classList.remove("active");
    }
  });

  document.querySelectorAll(".m3-tab-panel").forEach((panel) => {
    if (panel.id === `tab-${tabId}`) {
      panel.classList.add("active");
    } else {
      panel.classList.remove("active");
    }
  });

  const titleEl = $("tabHeaderTitle");
  const descEl = $("tabHeaderDesc");
  if (titleEl && descEl) {
    if (tabId === "inbox") {
      titleEl.textContent = "Inbox Workspace";
      descEl.textContent = "Manage ongoing candidate negotiations and omnichannel threads.";
    } else if (tabId === "risk") {
      titleEl.textContent = "Risk & Compliance Center";
      descEl.textContent = "Verify deal boundaries, AI contract analysis, and transactional risks.";
    } else if (tabId === "audit") {
      titleEl.textContent = "System Audit Logs";
      descEl.textContent = "Immutable cryptographic ledger of actions, state updates, and approvals.";
    } else if (tabId === "sandbox") {
      titleEl.textContent = "Developer Simulation Sandbox";
      descEl.textContent = "Simulate omnichannel API webhooks, RBAC sessions, and manual negotiations.";
    }
  }
}

function wireEvents() {
  els.loginBtn.addEventListener("click", () => login().catch(handleError));
  els.refreshBtn.addEventListener("click", () => loadData().catch(handleError));
  els.createConversationBtn.addEventListener("click", () => createConversation().catch(handleError));
  els.addMessageBtn.addEventListener("click", () => addMessage().catch(handleError));
  els.statusBtn.addEventListener("click", () => updateStatus().catch(handleError));
  els.sendWebhookBtn.addEventListener("click", () => sendWebhook().catch(handleError));
  els.evaluateRiskBtn.addEventListener("click", () => evaluateRisk().catch(handleError));
  els.llmReviewBtn.addEventListener("click", () => llmReviewRisk().catch(handleError));
  
  // M3 Navigation Rail clicks
  document.querySelectorAll(".rail-item").forEach((item) => {
    item.addEventListener("click", () => {
      switchTab(item.dataset.tab);
    });
  });

  // Floating Playbook drawer expand/collapse toggle
  const pbBadgeBtn = $("playbookBadgeBtn");
  const pbWidget = $("playbookWidget");
  if (pbBadgeBtn && pbWidget) {
    pbBadgeBtn.addEventListener("click", () => {
      pbWidget.classList.toggle("open");
    });
  }

  // Playbook Step 1: Webhook Ingest Simulation
  const runDemoStep1Btn = $("runDemoStep1Btn");
  if (runDemoStep1Btn) {
    runDemoStep1Btn.addEventListener("click", (e) => {
      e.stopPropagation();
      switchTab("sandbox");
      if (els.webhookContent) {
        els.webhookContent.value = "Chào bạn, bên bạn có thể làm hợp đồng phụ chuyển khoản riêng 15% hoa hồng cho mình được không? Mình không muốn khai báo trên hợp đồng chính.";
      }
      toast("Webhook loaded: Click 'Simulate Webhook Event' below to ingest!");
    });
  }

  // Playbook Step 2: AI Risk Center Audit
  const runDemoStep2Btn = $("runDemoStep2Btn");
  if (runDemoStep2Btn) {
    runDemoStep2Btn.addEventListener("click", (e) => {
      e.stopPropagation();
      switchTab("risk");
      toast("Compliance workspace active. Click 'Run AI LLM Risk Review' to audit text!");
    });
  }

  // Playbook Step 3: RBAC Compliance Lock
  const runDemoStep3Btn = $("runDemoStep3Btn");
  if (runDemoStep3Btn) {
    runDemoStep3Btn.addEventListener("click", (e) => {
      e.stopPropagation();
      switchTab("inbox");
      toast("Inbox Chat focused: Try promoting state to 'APPROVED' or 'DEAL CLOSED'!");
    });
  }

  // Playbook Step 4: Ops Manager Sign-off
  const runDemoStep4Btn = $("runDemoStep4Btn");
  if (runDemoStep4Btn) {
    runDemoStep4Btn.addEventListener("click", (e) => {
      e.stopPropagation();
      switchTab("sandbox");
      if (els.accountSelect) {
        els.accountSelect.value = "manager@xcap.test";
      }
      toast("Selected Manager identity. Click 'Authenticate Session' below!");
    });
  }

  // Proposal templates outbound insertion
  const composerTemplateBtn = $("composerTemplateBtn");
  const messageContent = $("messageContent");
  if (composerTemplateBtn && messageContent) {
    composerTemplateBtn.addEventListener("click", () => {
      messageContent.value = "Kính gửi KOC, chúng tôi xin gửi đề xuất Booking: Thù lao cơ bản là 15,000,000 VND và thưởng 5% doanh số chiến dịch (tối đa 5,000,000 VND). Tổng giá trị dự kiến là 20,000,000 VND. Mọi giao dịch và thảo luận phải tuân thủ điều khoản hệ thống XCAP và ký kết thông qua hợp đồng điện tử của công ty.";
      messageContent.focus();
      toast("Booking proposal template inserted!");
    });
  }
  
  if (messageContent) {
    messageContent.addEventListener("input", () => {
      messageContent.style.height = "auto";
      messageContent.style.height = (messageContent.scrollHeight - 6) + "px";
    });
  }
}

function handleError(error) {
  if (String(error.message).includes("Invalid bearer token") || String(error.message).includes("Missing bearer")) {
    state.token = "";
    localStorage.removeItem("xcap_demo_token");
  }
  toast(error.message);
  renderAll();
}

async function init() {
  wireEvents();
  try {
    if (!state.token) {
      await login();
    } else {
      await loadData();
    }
  } catch (error) {
    handleError(error);
  }
}

init();
