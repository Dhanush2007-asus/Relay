/** REST API client for JourneyGuard AI */
const API = {
  async request(path, options = {}) {
    const res = await fetch(path, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.error || `Request failed (${res.status})`);
    }
    return data;
  },

  getTaxonomy() {
    return this.request("/api/taxonomy");
  },

  getOverview() {
    return this.request("/api/overview");
  },

  listSessions(params = {}) {
    const qs = new URLSearchParams(params).toString();
    return this.request(`/api/sessions?${qs}`);
  },

  getSession(sessionId) {
    return this.request(`/api/sessions/${encodeURIComponent(sessionId)}`);
  },

  triggerWorkflow(sessionId, ruleId = null) {
    return this.request(`/api/sessions/${encodeURIComponent(sessionId)}/trigger`, {
      method: "POST",
      body: JSON.stringify(ruleId ? { rule_id: ruleId } : {}),
    });
  },

  getWorkflows() {
    return this.request("/api/workflows");
  },

  updateWorkflowRule(ruleId, patch) {
    return this.request(`/api/workflows/rules/${encodeURIComponent(ruleId)}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    });
  },

  getPreprocessingAudit() {
    return this.request("/api/preprocessing/audit");
  },

  simulateSession(payload) {
    return this.request("/api/simulate", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  ingestPayload(payload) {
    return this.request("/api/ingest", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
};
