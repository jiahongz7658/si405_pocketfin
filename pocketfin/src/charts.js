import React from "react";

// ── Dynamic charts driven by viz_specs from the API ──────────

export function VizBarChart({ spec }) {
  const labels = spec.data.labels;
  const rawValues = spec.data.datasets[0].data;
  const values = rawValues.map((v) => (typeof v === "number" && isFinite(v) ? v : 0));
  const colors = spec.data.datasets[0].backgroundColor;

  const max = Math.max(...values.map(Math.abs), 1);
  const w = 300, h = 130, padL = 10, padB = 28, padT = 10;
  const plotW = w - padL * 2;
  const plotH = h - padB - padT;
  const bw = Math.min(36, (plotW / labels.length) - 8);
  const zero = padT + plotH; // y position of zero line

  const scaleY = (v) => (Math.abs(v) / max) * plotH;

  return (
    <svg viewBox={`0 0 ${w} ${h}`} style={{ width: "100%", maxHeight: 150 }}>
      {/* zero line */}
      <line x1={padL} y1={zero} x2={w - padL} y2={zero} stroke="rgba(255,255,255,0.08)" strokeWidth="1" />

      {labels.map((label, i) => {
        const x = padL + (plotW / labels.length) * i + (plotW / labels.length) / 2;
        const v = values[i] || 0;
        const barH = scaleY(v);
        const barY = v >= 0 ? zero - barH : zero;
        const color = Array.isArray(colors) ? colors[i % colors.length] : colors;

        return (
          <g key={i}>
            <rect
              x={x - bw / 2} y={barY}
              width={bw} height={Math.max(barH, 2)}
              fill={color} rx="4"
              opacity="0.9"
            />
            <text
              x={x} y={h - 6}
              textAnchor="middle" fontSize="8"
              fill="rgba(255,255,255,0.4)"
            >
              {label.length > 8 ? label.slice(0, 7) + "…" : label}
            </text>
            {barH > 16 && (
              <text
                x={x} y={barY + (v >= 0 ? -4 : barH + 12)}
                textAnchor="middle" fontSize="7.5"
                fill="rgba(255,255,255,0.55)"
              >
                {v >= 0 ? "" : "-"}${Math.abs(v) >= 1000 ? (Math.abs(v) / 1000).toFixed(0) + "k" : Math.abs(v)}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}

export function VizDonutChart({ spec }) {
  const labels = spec.data.labels;
  const values = spec.data.datasets[0].data;
  const colors = spec.data.datasets[0].backgroundColor;

  const total = values.reduce((s, v) => s + (v || 0), 0) || 1;
  const cx = 55, cy = 55, r = 44, inner = 24;
  const toRad = (deg) => (deg * Math.PI) / 180;

  let angle = 0;
  const slices = values.map((v, i) => {
    const sweep = (v / total) * 360;
    const start = angle;
    angle += sweep;
    const x1 = cx + r * Math.cos(toRad(start - 90));
    const y1 = cy + r * Math.sin(toRad(start - 90));
    const x2 = cx + r * Math.cos(toRad(angle - 90));
    const y2 = cy + r * Math.sin(toRad(angle - 90));
    const large = sweep > 180 ? 1 : 0;
    const xi1 = cx + inner * Math.cos(toRad(start - 90));
    const yi1 = cy + inner * Math.sin(toRad(start - 90));
    const xi2 = cx + inner * Math.cos(toRad(angle - 90));
    const yi2 = cy + inner * Math.sin(toRad(angle - 90));
    return {
      path: `M${x1},${y1} A${r},${r} 0 ${large},1 ${x2},${y2} L${xi2},${yi2} A${inner},${inner} 0 ${large},0 ${xi1},${yi1} Z`,
      color: Array.isArray(colors) ? colors[i % colors.length] : colors,
      label: labels[i],
      pct: Math.round((v / total) * 100),
    };
  });

  return (
    <svg viewBox="0 0 220 115" style={{ width: "100%", maxHeight: 130 }}>
      {slices.map((s, i) => <path key={i} d={s.path} fill={s.color} opacity="0.9" />)}
      {slices.map((s, i) => (
        <g key={i} transform={`translate(120, ${10 + i * 20})`}>
          <rect width={8} height={8} rx={2} fill={s.color} />
          <text x={13} y={8} fontSize="9" fill="rgba(255,255,255,0.5)">
            {s.label.length > 14 ? s.label.slice(0, 13) + "…" : s.label} {s.pct}%
          </text>
        </g>
      ))}
    </svg>
  );
}

export function BarChart({ data }) {
  const max = Math.max(...data.map((d) => Math.max(d.revenue, d.expenses)));
  const w = 320, h = 140, pad = 30, barW = 10, gap = 6;
  const cols = data.length;
  const colW = (w - pad * 2) / cols;
  const scale = (v) => ((h - pad) * v) / max;

  return (
    <svg viewBox={`0 0 ${w} ${h}`} style={{ width: "100%", maxHeight: 160 }}>
      {data.map((d, i) => {
        const x = pad + i * colW + colW / 2;
        return (
          <g key={i}>
            <rect x={x - barW - gap / 2} y={h - pad - scale(d.revenue)} width={barW} height={scale(d.revenue)} fill="#34d399" rx="2" />
            <rect x={x + gap / 2} y={h - pad - scale(d.expenses)} width={barW} height={scale(d.expenses)} fill="#f87171" rx="2" />
            {i % 3 === 0 && (
              <text x={x} y={h - 4} textAnchor="middle" fontSize="8" fill="#94a3b8">{d.month}</text>
            )}
          </g>
        );
      })}
      <line x1={pad} y1={h - pad} x2={w - pad} y2={h - pad} stroke="#334155" strokeWidth="1" />
      <circle cx={12} cy={10} r={4} fill="#34d399" />
      <text x={20} y={14} fontSize="8" fill="#94a3b8">Revenue</text>
      <circle cx={70} cy={10} r={4} fill="#f87171" />
      <text x={78} y={14} fontSize="8" fill="#94a3b8">Expenses</text>
    </svg>
  );
}

export function DonutChart({ data }) {
  const total = data.reduce((s, d) => s + d.value, 0);
  const colors = ["#818cf8", "#34d399", "#fb923c", "#f472b6"];
  let angle = 0;
  const cx = 60, cy = 60, r = 50, inner = 28;
  const toRad = (deg) => (deg * Math.PI) / 180;

  const slices = data.map((d, i) => {
    const sweep = (d.value / total) * 360;
    const start = angle;
    angle += sweep;
    const x1 = cx + r * Math.cos(toRad(start - 90));
    const y1 = cy + r * Math.sin(toRad(start - 90));
    const x2 = cx + r * Math.cos(toRad(angle - 90));
    const y2 = cy + r * Math.sin(toRad(angle - 90));
    const large = sweep > 180 ? 1 : 0;
    const xi1 = cx + inner * Math.cos(toRad(start - 90));
    const yi1 = cy + inner * Math.sin(toRad(start - 90));
    const xi2 = cx + inner * Math.cos(toRad(angle - 90));
    const yi2 = cy + inner * Math.sin(toRad(angle - 90));
    return {
      path: `M${x1},${y1} A${r},${r} 0 ${large},1 ${x2},${y2} L${xi2},${yi2} A${inner},${inner} 0 ${large},0 ${xi1},${yi1} Z`,
      color: colors[i],
      label: d.label,
      pct: Math.round((d.value / total) * 100),
    };
  });

  return (
    <svg viewBox="0 0 200 120" style={{ width: "100%", maxHeight: 130 }}>
      {slices.map((s, i) => <path key={i} d={s.path} fill={s.color} />)}
      {slices.map((s, i) => (
        <g key={i} transform={`translate(125, ${14 + i * 22})`}>
          <rect width={10} height={10} rx={2} fill={s.color} />
          <text x={14} y={9} fontSize="9" fill="#cbd5e1">{s.label} {s.pct}%</text>
        </g>
      ))}
    </svg>
  );
}

export function TrendChart({ labels, values, color = "#34d399" }) {
  const vals = values.map((v) => (typeof v === "number" && isFinite(v) ? v : 0));
  if (vals.length < 2) return null;
  const min = Math.min(...vals);
  const max = Math.max(...vals);
  const range = max - min || 1;
  const w = 300, h = 90, padL = 8, padR = 8, padT = 22, padB = 20;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const xi = (i) => padL + (i / (vals.length - 1)) * plotW;
  const yi = (v) => padT + plotH - ((v - min) / range) * plotH;
  const pathD = vals.map((v, i) => `${i === 0 ? "M" : "L"}${xi(i).toFixed(1)},${yi(v).toFixed(1)}`).join(" ");
  const areaD = `${pathD} L${xi(vals.length - 1).toFixed(1)},${h - padB} L${xi(0).toFixed(1)},${h - padB} Z`;
  const fmtV = (v) => v >= 1e6 ? `$${(v / 1e6).toFixed(1)}M` : v >= 1e3 ? `$${(v / 1e3).toFixed(0)}k` : `$${v}`;

  return (
    <svg viewBox={`0 0 ${w} ${h}`} style={{ width: "100%", maxHeight: 100 }}>
      <path d={areaD} fill={color} opacity="0.08" />
      <path d={pathD} fill="none" stroke={color} strokeWidth="1.5" strokeLinejoin="round" />
      {vals.map((v, i) => (
        <g key={i}>
          <circle cx={xi(i)} cy={yi(v)} r={2.5} fill={color} />
          <text x={xi(i)} y={yi(v) - 6} textAnchor="middle" fontSize="7.5" fill={color} opacity="0.85">{fmtV(v)}</text>
          <text x={xi(i)} y={h - 4} textAnchor="middle" fontSize="7.5" fill="rgba(255,255,255,0.3)">{String(labels[i]).slice(0, 3)}</text>
        </g>
      ))}
    </svg>
  );
}

export function WaterfallChart({ revenue, cogs, opex, net }) {
  const max = revenue;
  const w = 300, h = 110, pad = 30;
  const items = [
    { label: "Revenue", value: revenue, color: "#34d399", from: 0 },
    { label: "COGS", value: -cogs, color: "#f87171", from: revenue },
    { label: "OpEx", value: -opex, color: "#fb923c", from: revenue - cogs },
    { label: "Net", value: net, color: "#60a5fa", from: 0, isNet: true },
  ];
  const bw = (w - pad * 2) / items.length - 8;
  const sc = (v) => Math.abs(v) / max * (h - pad - 10);

  return (
    <svg viewBox={`0 0 ${w} ${h}`} style={{ width: "100%", maxHeight: 120 }}>
      {items.map((item, i) => {
        const x = pad + i * ((w - pad * 2) / items.length) + 4;
        const barH = sc(item.value);
        const barY = item.isNet
          ? h - pad - barH
          : item.value < 0
            ? h - pad - sc(item.from)
            : h - pad - sc(item.from) - barH;
        return (
          <g key={i}>
            <rect x={x} y={barY} width={bw} height={barH} fill={item.color} rx="3" />
            <text x={x + bw / 2} y={h - 4} textAnchor="middle" fontSize="8" fill="#94a3b8">{item.label}</text>
          </g>
        );
      })}
      <line x1={pad} y1={h - pad} x2={w - pad} y2={h - pad} stroke="#334155" strokeWidth="1" />
    </svg>
  );
}
