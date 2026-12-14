/** Pure SVG visualization helpers (zero external CDN dependency) */
const Charts = {
  renderFrictionDonut(items) {
    const total = items.reduce((acc, i) => acc + i.count, 0) || 1;
    const radius = 64;
    const circumference = 2 * Math.PI * radius;
    let offset = 0;

    const segments = items
      .filter((i) => i.count > 0)
      .map((item) => {
        const frac = item.count / total;
        const dash = frac * circumference;
        const seg = `<circle
          cx="85" cy="85" r="${radius}"
          fill="transparent"
          stroke="${item.color}"
          stroke-width="22"
          stroke-dasharray="${dash.toFixed(2)} ${(circumference - dash).toFixed(2)}"
          stroke-dashoffset="${(-offset).toFixed(2)}"
          transform="rotate(-90 85 85)"
        />`;
        offset += dash;
        return seg;
      })
      .join("");

    const svg = `
      <svg width="170" height="170" viewBox="0 0 170 170" aria-label="Friction Distribution">
        <circle cx="85" cy="85" r="${radius}" fill="transparent" stroke="#1e293b" stroke-width="22" />
        ${segments}
        <text x="85" y="81" text-anchor="middle" fill="#eef2ff" font-size="22" font-weight="700">${total}</text>
        <text x="85" y="100" text-anchor="middle" fill="#94a3b8" font-size="11">Sessions</text>
      </svg>
    `;

    const legend = items
      .map(
        (i) => `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:7px;font-size:0.82rem;">
        <div style="display:flex;align-items:center;gap:8px;">
          <span style="width:10px;height:10px;border-radius:3px;background:${i.color};display:inline-block;"></span>
          <span>${i.category}</span>
        </div>
        <span style="color:#94a3b8;">
          <strong style="color:#eef2ff;">${i.count}</strong> (${i.share_pct}%)
          ${i.revenue_at_risk > 0 ? `· $${i.revenue_at_risk.toLocaleString()}` : ""}
        </span>
      </div>`
      )
      .join("");

    return `${svg}<div style="flex:1;min-width:220px;">${legend}</div>`;
  },

  renderRiskGauge(score, tier) {
    const colorMap = {
      Critical: "#ef4444",
      High: "#f59e0b",
      Medium: "#3b82f6",
      Low: "#10b981",
    };
    const color = colorMap[tier] || "#6366f1";
    const r = 34;
    const c = 2 * Math.PI * r;
    const dash = (score / 100) * c;

    return `
      <svg width="88" height="88" viewBox="0 0 88 88" aria-label="Risk Gauge">
        <circle cx="44" cy="44" r="${r}" fill="transparent" stroke="#1e293b" stroke-width="9" />
        <circle cx="44" cy="44" r="${r}" fill="transparent" stroke="${color}" stroke-width="9"
          stroke-linecap="round"
          stroke-dasharray="${dash.toFixed(1)} ${c.toFixed(1)}"
          transform="rotate(-90 44 44)" />
        <text x="44" y="48" text-anchor="middle" fill="#eef2ff" font-size="19" font-weight="700">${score}</text>
      </svg>
    `;
  },
};
