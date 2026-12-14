/** Main SPA controller for JourneyGuard AI */

const State = {
  view: "overview",
  overview: null,
  sessions: [],
  selectedSessionId: null,
  workflows: null,
  taxonomy: null,
  activeEvidenceTab: "timeline",
  activeResponseTab: "email",
};

const VIEW_META = {
  overview: {
    title: "Executive Intelligence",
    subtitle: "Unified behavioral, transaction, product, and feedback friction analytics across teams",
  },
  inspector: {
    title: "Journey Risk Queue & Causal Explorer",
    subtitle: "Inspect ML risk indicators, behavior-to-cause explanations, and personalized recovery drafts",
  },
  workflows: {
    title: "Automation & Workflow Triggers",
    subtitle: "Configure real-time recovery triggers and audit dispatched cross-team interventions",
  },
  simulator: {
    title: "Data Pipeline & Live Simulator",
    subtitle: "Simulate synthetic friction scenarios, ingest custom JSON, and audit PII anonymization",
  },
};

const SAMPLE_INGEST_PAYLOAD = {
  raw_customer_id: "CUST-EVAL-901",
  product_id: "SKU-103",
  events: [
    { event_type: "product_view", page: "/product/SKU-103", dwell_sec: 70 },
    { event_type: "add_to_cart", page: "/cart", cart_value: 329 },
    { event_type: "shipping_estimator_check", page: "/cart#shipping" },
    { event_type: "shipping_policy_view", page: "/help/shipping" },
    { event_type: "checkout_start", page: "/checkout" },
    { event_type: "promo_code_attempt", page: "/checkout/shipping", promo_status: "FREESHIP_INVALID" },
    { event_type: "checkout_abandoned", page: "/checkout/shipping" },
  ],
  feedback_text: "Surprise $24.99 shipping fee at checkout and 8-day delivery is unclear. Email me at eval.user@example.com if free shipping applies.",
  rating: 2,
};

function esc(val) {
  return String(val ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function tierBadgeClass(tier) {
  const map = {
    Critical: "badge-critical",
    High: "badge-high",
    Medium: "badge-medium",
    Low: "badge-low",
  };
  return map[tier] || "badge-medium";
}

function toast(msg) {
  const container = document.getElementById("toastContainer");
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = msg;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3400);
}

function switchView(viewName) {
  State.view = viewName;
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });
  document.querySelectorAll(".view-section").forEach((sec) => {
    sec.classList.toggle("active", sec.id === `view-${viewName}`);
  });
  const meta = VIEW_META[viewName] || VIEW_META.overview;
  document.getElementById("viewTitle").textContent = meta.title;
  document.getElementById("viewSubtitle").textContent = meta.subtitle;

  if (viewName === "inspector") loadSessions();
  if (viewName === "workflows") loadWorkflows();
  if (viewName === "simulator") loadPreprocessingAudit();
}

async function initApp() {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  document.getElementById("btnRefreshAll").addEventListener("click", async () => {
    await refreshAll();
    toast("Dashboard refreshed from AI pipeline");
  });

  document.getElementById("btnQuickSimulate").addEventListener("click", async () => {
    try {
      const scenarios = ["Payment Failure", "Delivery Uncertainty", "Unclear Product Info", "Post-Purchase Concern"];
      const pick = scenarios[Math.floor(Math.random() * scenarios.length)];
      const res = await API.simulateSession({ scenario: pick, auto_trigger: true });
      await refreshAll();
      State.selectedSessionId = res.analyzed_session.session_id;
      switchView("inspector");
      toast(`Simulated ${res.analyzed_session.session_id}: ${res.analyzed_session.prediction.predicted_friction}`);
    } catch (err) {
      toast(`Simulation failed: ${err.message}`);
    }
  });

  // Filters in Explorer
  ["filterSearch", "filterFriction", "filterRiskTier", "filterTeam"].forEach((id) => {
    const el = document.getElementById(id);
    const evt = id === "filterSearch" ? "input" : "change";
    el.addEventListener(evt, () => loadSessions());
  });

  // Simulator handlers
  document.getElementById("customIngestJson").value = JSON.stringify(SAMPLE_INGEST_PAYLOAD, null, 2);
  document.getElementById("btnResetIngestSample").addEventListener("click", () => {
    document.getElementById("customIngestJson").value = JSON.stringify(SAMPLE_INGEST_PAYLOAD, null, 2);
  });
  document.getElementById("btnRunSimulation").addEventListener("click", runSimulationForm);
  document.getElementById("btnRunIngest").addEventListener("click", runCustomIngest);

  await loadTaxonomy();
  await refreshAll();
}

async function loadTaxonomy() {
  const tax = await API.getTaxonomy();
  State.taxonomy = tax;

  const filterFric = document.getElementById("filterFriction");
  tax.categories.forEach((cat) => {
    const opt = document.createElement("option");
    opt.value = cat;
    opt.textContent = cat;
    filterFric.appendChild(opt);
  });

  const simProd = document.getElementById("simProduct");
  tax.products.forEach((p) => {
    const opt = document.createElement("option");
    opt.value = p.product_id;
    opt.textContent = `${p.product_id} — ${p.name} ($${p.price})`;
    simProd.appendChild(opt);
  });
}

async function refreshAll() {
  await Promise.all([loadOverview(), loadSessions(), loadWorkflows()]);
}

async function loadOverview() {
  const data = await API.getOverview();
  State.overview = data;
  const k = data.kpis;

  document.getElementById("navRiskCount").textContent = k.critical_high_sessions;
  document.getElementById("navTriggerCount").textContent = k.workflows_triggered;
  document.getElementById("sidebarModelMeta").textContent =
    `F1: ${(data.ml_metrics.friction_macro_f1 * 100).toFixed(1)}% · ${k.total_sessions} Sessions`;

  // KPIs
  document.getElementById("overviewKpis").innerHTML = `
    <div class="kpi-card">
      <div class="kpi-label">Revenue at Risk</div>
      <div class="kpi-value" style="color:#fca5a5;">$${k.revenue_at_risk.toLocaleString()}</div>
      <div class="kpi-meta">${k.at_risk_sessions} friction sessions out of ${k.total_sessions}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Projected Recovery Lift</div>
      <div class="kpi-value" style="color:#6ee7b7;">$${k.projected_recoverable_revenue.toLocaleString()}</div>
      <div class="kpi-meta">Expected recoverable value via AI interventions</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Critical &amp; High Risk</div>
      <div class="kpi-value" style="color:#fcd34d;">${k.critical_high_sessions}</div>
      <div class="kpi-meta">Avg Journey Risk Score: ${k.avg_risk_score} / 100</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Workflows Dispatched</div>
      <div class="kpi-value" style="color:#93c5fd;">${k.workflows_triggered}</div>
      <div class="kpi-meta">Conversion Rate: ${k.conversion_rate_pct}%</div>
    </div>
  `;

  // Funnel with WHY
  const maxSess = Math.max(...data.funnel_stages.map((s) => s.sessions), 1);
  document.getElementById("funnelContainer").innerHTML = data.funnel_stages
    .map((st) => {
      const pct = Math.round((100 * st.sessions) / maxSess);
      return `
        <div class="funnel-row">
          <div>
            <div style="font-weight:600;font-size:0.86rem;">${esc(st.stage)}</div>
            <span class="badge badge-team" style="margin-top:4px;">${esc(st.owning_team)}</span>
          </div>
          <div>
            <div class="funnel-bar-bg"><div class="funnel-bar-fill" style="width:${pct}%"></div></div>
            <div class="funnel-why"><strong>Why drop-off:</strong> ${esc(st.primary_cause)}</div>
          </div>
          <div style="text-align:right;">
            <div style="font-weight:700;">${st.sessions} <span style="color:#94a3b8;font-weight:400;font-size:0.78rem;">sess</span></div>
            <div style="font-size:0.78rem;color:#fca5a5;">-${st.drop_offs} friction</div>
          </div>
        </div>
      `;
    })
    .join("");

  // Donut chart
  document.getElementById("frictionBreakdownContainer").innerHTML = Charts.renderFrictionDonut(
    data.friction_breakdown
  );

  // Team breakdown
  document.getElementById("teamBreakdownContainer").innerHTML = `
    <table>
      <thead>
        <tr>
          <th>Owning Team</th>
          <th>Open Sessions</th>
          <th>Critical</th>
          <th>Top Friction</th>
          <th>Exposure</th>
        </tr>
      </thead>
      <tbody>
        ${data.team_breakdown
          .map(
            (t) => `
          <tr>
            <td><span class="badge badge-team">${esc(t.team)}</span></td>
            <td>${t.open_friction_sessions}</td>
            <td><span class="badge badge-critical">${t.critical_count}</span></td>
            <td>${esc(t.primary_friction)}</td>
            <td><strong>$${t.revenue_at_risk.toLocaleString()}</strong></td>
          </tr>
        `
          )
          .join("")}
      </tbody>
    </table>
  `;

  // ML Metrics & Top Global Features
  const m = data.ml_metrics;
  const maxImp = Math.max(...m.top_global_features.map((f) => f.importance), 0.01);
  document.getElementById("mlMetricsContainer").innerHTML = `
    <div style="display:flex;gap:14px;margin-bottom:14px;flex-wrap:wrap;">
      <div class="causal-box" style="flex:1;min-width:120px;">
        <div class="causal-box-label" style="color:#93c5fd;">Friction Accuracy</div>
        <div style="font-size:1.3rem;font-weight:700;">${(m.friction_accuracy * 100).toFixed(1)}%</div>
      </div>
      <div class="causal-box" style="flex:1;min-width:120px;">
        <div class="causal-box-label" style="color:#6ee7b7;">Macro F1</div>
        <div style="font-size:1.3rem;font-weight:700;">${(m.friction_macro_f1 * 100).toFixed(1)}%</div>
      </div>
      <div class="causal-box" style="flex:1;min-width:120px;">
        <div class="causal-box-label" style="color:#fcd34d;">Risk Classifier</div>
        <div style="font-size:1.3rem;font-weight:700;">${(m.risk_accuracy * 100).toFixed(1)}%</div>
      </div>
    </div>
    <div style="font-size:0.78rem;color:#94a3b8;margin-bottom:8px;">
      Held-out split: ${m.train_samples} train / ${m.test_samples} test sessions · Top Predictive Signals:
    </div>
    ${m.top_global_features
      .slice(0, 5)
      .map(
        (f) => `
      <div class="driver-row">
        <div class="driver-head">
          <span>${esc(f.label)}</span>
          <span style="color:#94a3b8;">${(f.importance * 100).toFixed(1)}%</span>
        </div>
        <div class="driver-bar-bg">
          <div class="driver-bar-fill" style="width:${Math.round((100 * f.importance) / maxImp)}%;background:linear-gradient(90deg,#6366f1,#10b981);"></div>
        </div>
      </div>
    `
      )
      .join("")}
  `;

  // Product hotspots
  document.getElementById("productHotspotsContainer").innerHTML = `
    <table>
      <thead>
        <tr>
          <th>SKU</th>
          <th>Product</th>
          <th>Spec Completeness</th>
          <th>Delivery SLA</th>
          <th>Return Rate</th>
          <th>Friction Rate</th>
          <th>Primary Issue</th>
          <th>Rev at Risk</th>
        </tr>
      </thead>
      <tbody>
        ${data.product_hotspots
          .map(
            (p) => `
          <tr>
            <td><code>${esc(p.product_id)}</code></td>
            <td><strong>${esc(p.name)}</strong><br><span style="color:#94a3b8;font-size:0.76rem;">${esc(p.category)} · $${p.price}</span></td>
            <td>${Math.round(p.spec_completeness * 100)}%</td>
            <td>${p.delivery_sla_days} days</td>
            <td>${Math.round(p.return_rate * 100)}%</td>
            <td><span class="badge ${p.friction_rate_pct > 75 ? "badge-critical" : "badge-medium"}">${p.friction_rate_pct}%</span></td>
            <td>${esc(p.top_friction)}</td>
            <td><strong>$${p.revenue_at_risk.toLocaleString()}</strong></td>
          </tr>
        `
          )
          .join("")}
      </tbody>
    </table>
  `;
}

async function loadSessions() {
  const params = {
    search: document.getElementById("filterSearch").value,
    friction: document.getElementById("filterFriction").value,
    risk_tier: document.getElementById("filterRiskTier").value,
    team: document.getElementById("filterTeam").value,
    limit: 80,
  };
  const data = await API.listSessions(params);
  State.sessions = data.sessions;

  const listEl = document.getElementById("sessionQueueList");
  if (!data.sessions.length) {
    listEl.innerHTML = `<div class="empty-state">No sessions match current filters.</div>`;
    document.getElementById("sessionDetailPane").innerHTML = `<div class="empty-state">Adjust filters to inspect sessions.</div>`;
    return;
  }

  if (!State.selectedSessionId || !data.sessions.some((s) => s.session_id === State.selectedSessionId)) {
    State.selectedSessionId = data.sessions[0].session_id;
  }

  listEl.innerHTML = data.sessions
    .map((s) => {
      const p = s.prediction;
      const active = s.session_id === State.selectedSessionId ? "active" : "";
      return `
        <div class="session-item ${active}" data-sid="${esc(s.session_id)}">
          <div class="session-item-top">
            <span class="session-item-title">${esc(s.session_id)} · ${esc(p.predicted_friction)}</span>
            <span class="badge ${tierBadgeClass(p.risk_tier)}">${p.risk_score} ${esc(p.risk_tier)}</span>
          </div>
          <div class="session-item-sub">
            <span>${esc(s.product?.name || s.product_id)}</span>
            <span>$${p.revenue_at_risk.toLocaleString()} risk</span>
          </div>
          <div class="session-item-sub" style="margin-top:4px;">
            <span><code>${esc(s.anon_customer_id)}</code> · ${esc(s.segment)}</span>
            <span>Team: ${esc(p.owning_team)}</span>
          </div>
        </div>
      `;
    })
    .join("");

  listEl.querySelectorAll(".session-item").forEach((item) => {
    item.addEventListener("click", () => {
      State.selectedSessionId = item.dataset.sid;
      loadSessions();
    });
  });

  const selected = data.sessions.find((s) => s.session_id === State.selectedSessionId) || data.sessions[0];
  renderSessionDetail(selected);
}

function renderSessionDetail(s) {
  const p = s.prediction;
  const r = s.reasoning;
  const ar = s.assisted_responses;
  const pane = document.getElementById("sessionDetailPane");

  const driversHtml = p.top_drivers.length
    ? p.top_drivers
        .map(
          (d) => `
        <div class="driver-row">
          <div class="driver-head">
            <span>${esc(d.label)} <code style="color:#94a3b8;">(val: ${d.value})</code></span>
            <strong>${d.share_pct}%</strong>
          </div>
          <div class="driver-bar-bg">
            <div class="driver-bar-fill" style="width:${Math.min(100, d.share_pct)}%"></div>
          </div>
        </div>`
        )
        .join("")
    : `<div style="color:#94a3b8;font-size:0.84rem;">No negative risk anomalies detected.</div>`;

  // Evidence tabs content
  let evidenceHtml = "";
  if (State.activeEvidenceTab === "timeline") {
    evidenceHtml = `
      <div class="timeline">
        ${s.events
          .map(
            (ev) => `
          <div class="timeline-item">
            <span class="timeline-dot"></span>
            <div style="flex:1;">
              <div style="display:flex;justify-content:space-between;gap:8px;">
                <strong>${esc(ev.event_type)}</strong>
                <span style="color:#94a3b8;font-size:0.76rem;">${esc(ev.timestamp.replace("T", " ").slice(0, 19))}</span>
              </div>
              <div style="color:#94a3b8;">Page: <code>${esc(ev.page)}</code> · Device: ${esc(ev.device)} ${ev.error_code ? `· Error: <span style="color:#fca5a5;">${esc(ev.error_code)}</span>` : ""}</div>
            </div>
          </div>`
          )
          .join("")}
      </div>
    `;
  } else if (State.activeEvidenceTab === "payments") {
    const payRows = s.payment_logs.length
      ? s.payment_logs
          .map(
            (pl) => `
          <tr>
            <td><code>${esc(pl.payment_id)}</code></td>
            <td>${esc(pl.payment_method)}</td>
            <td>$${pl.amount}</td>
            <td><span class="badge ${pl.status === "SUCCESS" ? "badge-low" : "badge-critical"}">${esc(pl.status)}</span></td>
            <td><code>${esc(pl.error_code)}</code></td>
            <td>${pl.gateway_latency_ms} ms</td>
          </tr>`
          )
          .join("")
      : `<tr><td colspan="6" style="color:#94a3b8;">No payment attempts in this session.</td></tr>`;

    const orderRows = s.orders.length
      ? s.orders
          .map(
            (o) => `
          <tr>
            <td><code>${esc(o.order_id)}</code></td>
            <td>${esc(o.carrier)}</td>
            <td><span class="badge ${o.actual_delay_days > 0 ? "badge-critical" : "badge-low"}">${esc(o.status)}</span></td>
            <td>+${o.actual_delay_days} days</td>
            <td>$${o.order_total}</td>
          </tr>`
          )
          .join("")
      : `<tr><td colspan="5" style="color:#94a3b8;">No post-purchase orders linked to this session.</td></tr>`;

    evidenceHtml = `
      <div style="margin-bottom:14px;">
        <div class="field-label" style="margin-bottom:6px;">Payment Gateway Logs</div>
        <table><thead><tr><th>ID</th><th>Method</th><th>Amount</th><th>Status</th><th>Error</th><th>Latency</th></tr></thead><tbody>${payRows}</tbody></table>
      </div>
      <div>
        <div class="field-label" style="margin-bottom:6px;">Order Fulfillment Status</div>
        <table><thead><tr><th>Order</th><th>Carrier</th><th>Status</th><th>Delay</th><th>Total</th></tr></thead><tbody>${orderRows}</tbody></table>
      </div>
    `;
  } else {
    evidenceHtml = s.feedback.length
      ? s.feedback
          .map(
            (f) => `
          <div class="causal-box" style="margin-bottom:10px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
              <span class="badge badge-team">${esc(f.source)} · Theme: ${esc(f.theme)}</span>
              <span style="font-size:0.78rem;color:#94a3b8;">Rating: ${f.rating ?? "N/A"}/5 · Sentiment: ${f.sentiment_score}</span>
            </div>
            <div style="font-size:0.86rem;">"${esc(f.text)}"</div>
          </div>`
          )
          .join("")
      : `<div style="color:#94a3b8;font-size:0.84rem;">No textual reviews, chat transcripts, or tickets attached to this session.</div>`;
  }

  // Response tabs content
  const respMap = {
    email: { label: "Subject: " + ar.email_subject + "\n\n" + ar.email_body, title: "Personalized Recovery Email" },
    inapp: { label: ar.in_app_prompt, title: "In-App Real-Time Intervention Banner" },
    macro: { label: ar.support_agent_macro, title: "Customer Service Agent Assisted Macro" },
    ticket: { label: ar.internal_team_alert, title: "Internal Cross-Team Action Brief" },
  };
  const activeResp = respMap[State.activeResponseTab] || respMap.email;

  const triggeredCount = (s.triggered_workflows || []).length;

  pane.innerHTML = `
    <div class="card">
      <div class="detail-hero">
        <div class="risk-gauge-box">
          ${Charts.renderRiskGauge(p.risk_score, p.risk_tier)}
          <div>
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <h2 style="margin:0;font-size:1.18rem;">${esc(s.session_id)} — ${esc(p.predicted_friction)}</h2>
              <span class="badge ${tierBadgeClass(p.risk_tier)}">${esc(p.risk_tier)} Risk</span>
              <span class="badge badge-team">Owner: ${esc(p.owning_team)}</span>
            </div>
            <div style="color:#94a3b8;font-size:0.83rem;margin-top:4px;">
              Customer: <code>${esc(s.anon_customer_id)}</code> (${esc(s.segment)}) · SKU: <strong>${esc(s.product?.name || s.product_id)}</strong> · Confidence: ${(p.friction_confidence * 100).toFixed(0)}%
            </div>
            <div style="color:#94a3b8;font-size:0.83rem;margin-top:2px;">
              Revenue at Risk: <strong style="color:#fca5a5;">$${p.revenue_at_risk.toLocaleString()}</strong> · Expected Recovery Lift: <strong style="color:#6ee7b7;">+${Math.round(p.expected_recovery_lift * 100)}%</strong>
            </div>
          </div>
        </div>
        <div class="btn-row">
          <button class="btn btn-success" id="btnTriggerSessionWorkflow">
            ⚡ Trigger Recovery Workflow ${triggeredCount > 0 ? `(${triggeredCount} fired)` : ""}
          </button>
        </div>
      </div>

      <div class="causal-grid">
        <div class="causal-box">
          <div class="causal-box-label" style="color:#93c5fd;">1. Observed Behavior</div>
          <div style="font-size:0.83rem;">${esc(r.causal_chain.behavior)}</div>
        </div>
        <div class="causal-box">
          <div class="causal-box-label" style="color:#fcd34d;">2. Likely Business Root Cause</div>
          <div style="font-size:0.83rem;">${esc(r.causal_chain.root_cause)}</div>
        </div>
        <div class="causal-box">
          <div class="causal-box-label" style="color:#fca5a5;">3. Business Impact</div>
          <div style="font-size:0.83rem;">${esc(r.causal_chain.business_impact)}</div>
        </div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-header">
          <div>
            <h3>ML Signal Attribution</h3>
            <p class="card-sub">Top quantitative drivers pushing risk score to ${p.risk_score}/100</p>
          </div>
        </div>
        ${driversHtml}
        <div style="margin-top:12px;">
          <div class="field-label" style="margin-bottom:6px;">All Observed Evidence Signals</div>
          <ul style="margin:0;padding-left:18px;font-size:0.82rem;color:#cbd5e1;">
            ${r.observed_signals.map((sig) => `<li style="margin-bottom:4px;">${esc(sig)}</li>`).join("")}
          </ul>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h3>Recommended Business Interventions</h3>
            <p class="card-sub">Practical cross-team recovery actions</p>
          </div>
        </div>
        ${r.recommended_interventions
          .map(
            (inv) => `
          <div class="causal-box" style="margin-bottom:10px;">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:4px;">
              <strong>${esc(inv.action_title)}</strong>
              <span class="badge badge-team">${esc(inv.target_team)}</span>
            </div>
            <div style="font-size:0.8rem;color:#6ee7b7;margin-bottom:4px;">
              Urgency: ${esc(inv.urgency)} · Channel: ${esc(inv.channel)} · Est. Impact: ${esc(inv.expected_impact)}
            </div>
            <div style="font-size:0.82rem;color:#cbd5e1;">${esc(inv.description)}</div>
          </div>`
          )
          .join("")}
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <div>
          <h3>Personalized Assisted Responses</h3>
          <p class="card-sub">PII-safe, context-aware recovery messages ready for dispatch</p>
        </div>
        <button class="btn btn-secondary btn-sm" id="btnCopyResponse">📋 Copy Draft</button>
      </div>
      <div class="tabs" id="responseTabs">
        <button class="tab-btn ${State.activeResponseTab === "email" ? "active" : ""}" data-rtab="email">Recovery Email</button>
        <button class="tab-btn ${State.activeResponseTab === "inapp" ? "active" : ""}" data-rtab="inapp">In-App Intervention</button>
        <button class="tab-btn ${State.activeResponseTab === "macro" ? "active" : ""}" data-rtab="macro">Support Agent Macro</button>
        <button class="tab-btn ${State.activeResponseTab === "ticket" ? "active" : ""}" data-rtab="ticket">Internal Team Brief</button>
      </div>
      <div class="response-box" id="activeResponseText">${esc(activeResp.label)}</div>
    </div>

    <div class="card">
      <div class="card-header">
        <div>
          <h3>Multi-Source Session Evidence</h3>
          <p class="card-sub">Cleaned clickstream sequence, payment/order logs, and NLP-classified customer feedback</p>
        </div>
      </div>
      <div class="tabs" id="evidenceTabs">
        <button class="tab-btn ${State.activeEvidenceTab === "timeline" ? "active" : ""}" data-etab="timeline">Event Timeline (${s.events.length})</button>
        <button class="tab-btn ${State.activeEvidenceTab === "payments" ? "active" : ""}" data-etab="payments">Payments &amp; Orders (${s.payment_logs.length + s.orders.length})</button>
        <button class="tab-btn ${State.activeEvidenceTab === "feedback" ? "active" : ""}" data-etab="feedback">Reviews / Chat / Tickets (${s.feedback.length})</button>
      </div>
      ${evidenceHtml}
    </div>
  `;

  // Bind detail buttons
  document.getElementById("btnTriggerSessionWorkflow").addEventListener("click", async () => {
    try {
      const res = await API.triggerWorkflow(s.session_id);
      toast(`Triggered ${res.trigger_record.execution_id} -> ${res.trigger_record.target_team} ($${res.trigger_record.estimated_revenue_protected} protected)`);
      await Promise.all([loadOverview(), loadWorkflows()]);
      renderSessionDetail(res.session);
    } catch (err) {
      toast(`Trigger failed: ${err.message}`);
    }
  });

  document.getElementById("btnCopyResponse").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(activeResp.label);
      toast("Copied personalized response draft to clipboard");
    } catch {
      toast("Draft ready (clipboard permission unavailable)");
    }
  });

  pane.querySelectorAll("[data-rtab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      State.activeResponseTab = btn.dataset.rtab;
      renderSessionDetail(s);
    });
  });

  pane.querySelectorAll("[data-etab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      State.activeEvidenceTab = btn.dataset.etab;
      renderSessionDetail(s);
    });
  });
}

async function loadWorkflows() {
  const data = await API.getWorkflows();
  State.workflows = data;

  document.getElementById("navTriggerCount").textContent = data.execution_log.length;

  document.getElementById("workflowRulesGrid").innerHTML = data.rules
    .map(
      (r) => `
    <div class="rule-card">
      <div class="rule-top">
        <div>
          <strong><code>${esc(r.rule_id)}</code> · ${esc(r.name)}</strong>
          <div style="font-size:0.78rem;color:#94a3b8;">Trigger on: ${esc(r.friction_category)} · Team: ${esc(r.target_team)}</div>
        </div>
        <label class="checkbox-row">
          <input type="checkbox" class="rule-toggle" data-rid="${esc(r.rule_id)}" ${r.enabled ? "checked" : ""} />
          <span>${r.enabled ? "Active" : "Paused"}</span>
        </label>
      </div>
      <div style="font-size:0.82rem;color:#cbd5e1;margin-bottom:10px;">${esc(r.action)}</div>
      <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;font-size:0.8rem;">
        <span>Min Risk Threshold: <strong id="threshVal-${esc(r.rule_id)}">${r.min_risk_score}</strong></span>
        <input type="range" min="20" max="90" step="5" value="${r.min_risk_score}" class="rule-slider" data-rid="${esc(r.rule_id)}" />
      </div>
    </div>
  `
    )
    .join("");

  document.querySelectorAll(".rule-toggle").forEach((chk) => {
    chk.addEventListener("change", async () => {
      await API.updateWorkflowRule(chk.dataset.rid, { enabled: chk.checked });
      toast(`Updated rule ${chk.dataset.rid} (${chk.checked ? "Active" : "Paused"})`);
      loadWorkflows();
    });
  });

  document.querySelectorAll(".rule-slider").forEach((rng) => {
    rng.addEventListener("input", () => {
      document.getElementById(`threshVal-${rng.dataset.rid}`).textContent = rng.value;
    });
    rng.addEventListener("change", async () => {
      await API.updateWorkflowRule(rng.dataset.rid, { min_risk_score: Number(rng.value) });
      toast(`Rule ${rng.dataset.rid} threshold set to ${rng.value}`);
    });
  });

  document.getElementById("workflowLogTable").innerHTML = `
    <table>
      <thead>
        <tr>
          <th>Execution ID</th>
          <th>Time</th>
          <th>Mode</th>
          <th>Session</th>
          <th>Friction</th>
          <th>Team &amp; Channel</th>
          <th>Action Executed</th>
          <th>Est. Protected</th>
        </tr>
      </thead>
      <tbody>
        ${data.execution_log
          .map(
            (log) => `
          <tr>
            <td><code>${esc(log.execution_id)}</code></td>
            <td style="font-size:0.78rem;color:#94a3b8;">${esc(log.timestamp.replace("T", " ").slice(0, 19))}</td>
            <td><span class="badge ${log.mode === "auto" ? "badge-medium" : "badge-low"}">${esc(log.mode.toUpperCase())}</span></td>
            <td><code>${esc(log.session_id)}</code></td>
            <td>${esc(log.friction_category)} (${log.risk_score})</td>
            <td><span class="badge badge-team">${esc(log.target_team)}</span><br><span style="font-size:0.75rem;color:#94a3b8;">${esc(log.channel)}</span></td>
            <td style="font-size:0.8rem;">${esc(log.action_executed)}</td>
            <td><strong style="color:#6ee7b7;">$${log.estimated_revenue_protected.toLocaleString()}</strong></td>
          </tr>
        `
          )
          .join("")}
      </tbody>
    </table>
  `;
}

async function runSimulationForm() {
  const scenario = document.getElementById("simScenario").value;
  const product_id = document.getElementById("simProduct").value || null;
  const auto_trigger = document.getElementById("simAutoTrigger").checked;

  try {
    const res = await API.simulateSession({ scenario, product_id, auto_trigger });
    const s = res.analyzed_session;
    const p = s.prediction;
    const m = res.preprocessing_metrics;

    document.getElementById("simResultBox").innerHTML = `
      <div class="causal-box">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
          <strong>Created ${esc(s.session_id)} -> ${esc(p.predicted_friction)}</strong>
          <span class="badge ${tierBadgeClass(p.risk_tier)}">Risk ${p.risk_score}/100 (${esc(p.risk_tier)})</span>
        </div>
        <div style="font-size:0.8rem;color:#94a3b8;margin-bottom:8px;">
          Privacy &amp; Cleaning: Stripped ${m.pii_fields_stripped} PII fields · Redacted ${m.pii_text_redactions} inline PII strings · Removed ${m.noise_events_removed} bot/noise + ${m.duplicates_removed} duplicate clicks · Anon ID: <code>${esc(s.anon_customer_id)}</code>
        </div>
        <div style="font-size:0.83rem;margin-bottom:10px;">
          <strong>Causal Inference:</strong> ${esc(s.reasoning.narrative_explanation)}
        </div>
        <button class="btn btn-primary btn-sm" id="btnInspectSimResult">Inspect ${esc(s.session_id)} in Causal Explorer →</button>
      </div>
    `;

    document.getElementById("btnInspectSimResult").addEventListener("click", () => {
      State.selectedSessionId = s.session_id;
      switchView("inspector");
    });

    await refreshAll();
    await loadPreprocessingAudit();
    toast(`Simulated & scored ${s.session_id}`);
  } catch (err) {
    toast(`Simulation error: ${err.message}`);
  }
}

async function runCustomIngest() {
  const box = document.getElementById("ingestResultBox");
  try {
    const payload = JSON.parse(document.getElementById("customIngestJson").value);
    const res = await API.ingestPayload(payload);
    const s = res.analyzed_session;
    const p = s.prediction;

    box.innerHTML = `
      <div class="causal-box">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
          <strong>Ingested ${esc(s.session_id)} -> ${esc(p.predicted_friction)}</strong>
          <span class="badge ${tierBadgeClass(p.risk_tier)}">Risk ${p.risk_score}/100</span>
        </div>
        <div style="font-size:0.82rem;margin-bottom:8px;">
          <strong>Anonymized ID:</strong> <code>${esc(s.anon_customer_id)}</code> · <strong>Owning Team:</strong> ${esc(p.owning_team)}
        </div>
        <div style="font-size:0.82rem;margin-bottom:10px;">${esc(s.reasoning.narrative_explanation)}</div>
        <button class="btn btn-primary btn-sm" id="btnInspectIngestResult">Open in Causal Explorer →</button>
      </div>
    `;
    document.getElementById("btnInspectIngestResult").addEventListener("click", () => {
      State.selectedSessionId = s.session_id;
      switchView("inspector");
    });
    await refreshAll();
    toast(`Custom payload ingested as ${s.session_id}`);
  } catch (err) {
    box.innerHTML = `<div class="causal-box" style="border-color:#ef4444;color:#fca5a5;">Invalid payload or error: ${esc(err.message)}</div>`;
  }
}

async function loadPreprocessingAudit() {
  const data = await API.getPreprocessingAudit();
  const sum = data.summary;
  document.getElementById("preprocessingAuditContainer").innerHTML = `
    <div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-bottom:14px;">
      <div class="causal-box">
        <div class="causal-box-label" style="color:#93c5fd;">PII Fields Stripped</div>
        <div style="font-size:1.25rem;font-weight:700;">${sum.pii_fields_stripped}</div>
        <div style="font-size:0.75rem;color:#94a3b8;">${esc(sum.anonymization_method)}</div>
      </div>
      <div class="causal-box">
        <div class="causal-box-label" style="color:#fcd34d;">Text PII Redactions</div>
        <div style="font-size:1.25rem;font-weight:700;">${sum.pii_text_redactions}</div>
        <div style="font-size:0.75rem;color:#94a3b8;">Emails &amp; phones masked in reviews/chats</div>
      </div>
      <div class="causal-box">
        <div class="causal-box-label" style="color:#fca5a5;">Noise &amp; Duplicates Cleaned</div>
        <div style="font-size:1.25rem;font-weight:700;">${sum.noise_events_removed + sum.duplicates_removed}</div>
        <div style="font-size:0.75rem;color:#94a3b8;">${sum.noise_events_removed} bot pings + ${sum.duplicates_removed} double-clicks</div>
      </div>
      <div class="causal-box">
        <div class="causal-box-label" style="color:#6ee7b7;">Sessions &amp; NLP Themes</div>
        <div style="font-size:1.25rem;font-weight:700;">${sum.sessions_created}</div>
        <div style="font-size:0.75rem;color:#94a3b8;">${sum.feedback_classified} feedback items tagged</div>
      </div>
    </div>
    <div class="grid-2">
      <div>
        <div class="field-label" style="margin-bottom:6px;">Raw Uncleaned Event &amp; Feedback Sample (With PII)</div>
        <pre class="response-box" style="max-height:240px;overflow:auto;font-size:0.76rem;">${esc(JSON.stringify({ raw_events: data.raw_events_sample.slice(0, 2), raw_feedback: data.raw_feedback_sample.slice(0, 2) }, null, 2))}</pre>
      </div>
      <div>
        <div class="field-label" style="margin-bottom:6px;">Anonymized, Sessionized &amp; NLP-Classified Output</div>
        <pre class="response-box" style="max-height:240px;overflow:auto;font-size:0.76rem;">${esc(JSON.stringify(data.cleaned_sessions_sample, null, 2))}</pre>
      </div>
    </div>
  `;
}

document.addEventListener("DOMContentLoaded", initApp);
