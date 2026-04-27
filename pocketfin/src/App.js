import React, { useState, useRef, useEffect } from "react";
import { LANGUAGES, SYNTHETIC_DATA, getText, getUI, getChatResponse } from "./data";
import { BarChart, DonutChart, WaterfallChart, VizBarChart, VizDonutChart, TrendChart } from "./charts";
import { jsPDF } from "jspdf";
import "./App.css";

const API_BASE = "http://localhost:8000";

const fmt = (n) => {
  if (n == null) return "N/A";
  return "$" + Number(n).toLocaleString();
};

const fmtDelta = (delta, pct) => {
  if (delta == null) return null;
  const sign = delta >= 0 ? "+" : "";
  const arrow = delta >= 0 ? "▲" : "▼";
  const pctStr = pct != null ? ` (${Math.abs(pct).toFixed(1)}%)` : "";
  return { arrow, text: `${sign}$${Math.abs(delta).toLocaleString()}${pctStr}`, positive: delta >= 0 };
};

// Strip [SOURCE: ...] citations and render basic markdown as React elements
const renderChatText = (text) => {
  // Remove all [SOURCE: ...] tags
  const clean = text.replace(/\[SOURCE:[^\]]*\]/g, "").replace(/\s{2,}/g, " ").trim();
  return clean.split("\n").map((line, li) => {
    const trimmed = line.trim();
    if (!trimmed || trimmed === "---") return null;
    // Heading ### or ##
    if (trimmed.startsWith("### ")) return <h4 key={li} style={{ margin: "10px 0 4px", fontSize: 14, fontWeight: 700, color: "#e2e8f0" }}>{trimmed.slice(4)}</h4>;
    if (trimmed.startsWith("## ")) return <h3 key={li} style={{ margin: "12px 0 4px", fontSize: 15, fontWeight: 700, color: "#e2e8f0" }}>{trimmed.slice(3)}</h3>;
    if (trimmed.startsWith("# ")) return <h3 key={li} style={{ margin: "12px 0 6px", fontSize: 16, fontWeight: 700, color: "#e2e8f0" }}>{trimmed.slice(2)}</h3>;
    // Table rows — render as simple key: value lines
    if (trimmed.startsWith("|")) {
      const cells = trimmed.split("|").map(c => c.trim()).filter(Boolean);
      if (cells.every(c => c.replace(/-/g, "").trim() === "")) return null; // separator row
      if (cells.length === 2) {
        const [label, val] = cells;
        return (
          <div key={li} style={{ display: "flex", justifyContent: "space-between", padding: "2px 0", borderBottom: "1px solid rgba(255,255,255,0.05)", fontSize: 13 }}>
            <span style={{ color: "#94a3b8" }}>{label}</span>
            <span style={{ fontWeight: 600, color: "#e2e8f0" }}>{val}</span>
          </div>
        );
      }
      return <div key={li} style={{ fontSize: 13, color: "#94a3b8" }}>{cells.join(" · ")}</div>;
    }
    // Blockquote >
    if (trimmed.startsWith("> ")) return <p key={li} style={{ margin: "6px 0", fontSize: 13, color: "#94a3b8", fontStyle: "italic", borderLeft: "2px solid #4f46e5", paddingLeft: 8 }}>{trimmed.slice(2)}</p>;
    // Bullet list
    if (trimmed.startsWith("- ") || trimmed.startsWith("• ")) return <li key={li} style={{ margin: "2px 0", fontSize: 13, color: "#cbd5e1", listStyle: "disc", marginLeft: 16 }}>{trimmed.slice(2)}</li>;
    // Bold **text**
    const boldParts = trimmed.split("**").map((part, i) => i % 2 === 1 ? <strong key={i}>{part}</strong> : part);
    return <p key={li} style={{ margin: "4px 0", fontSize: 13, color: "#cbd5e1", lineHeight: 1.6 }}>{boldParts}</p>;
  }).filter(Boolean);
};

// Navigate a dot-path in an object: getNestedVal({a:{b:1}}, "a.b") => 1
function getNestedVal(obj, path) {
  return path.split(".").reduce((acc, k) => (acc != null ? acc[k] : null), obj);
}

// Fill {placeholder} tokens in a translated template string
const tpl = (str, vars) => str.replace(/\{(\w+)\}/g, (_, k) => vars[k] ?? `{${k}}`);

// periods is [{period:"January", assets:{...}, liabilities:{...}, equity:{...}}, ...]
// Returns {vals, labels, delta, pct} by extracting dotPath from each period object.
function fieldTrend(schema, dotPath) {
  const periods = schema?.periods;
  if (!Array.isArray(periods) || periods.length < 2) return null;
  if (!periods[0]?.period) return null; // not the object-per-period format
  const vals = periods.map(p => getNestedVal(p, dotPath));
  const clean = vals.filter(v => typeof v === "number");
  if (clean.length < 2) return null;
  const labels = periods.map(p => p.period);
  const delta = clean[clean.length - 1] - clean[0];
  const pct = clean[0] !== 0 ? (delta / Math.abs(clean[0])) * 100 : null;
  return { vals: clean, labels, delta, pct };
}

function generateTrendInsights(schema, docType, lang) {
  const periods = schema?.periods;
  if (!Array.isArray(periods) || periods.length < 2 || !periods[0]?.period) return [];
  const first = periods[0].period;
  const last = periods[periods.length - 1].period;
  const insights = [];
  const add = (type, text) => insights.push({ type, text });
  const trend = (path) => fieldTrend(schema, path);
  const t = getUI(lang).insightTpls;

  if (docType === "balance_sheet") {
    const assetT = trend("assets.total_assets");
    const equityT = trend("equity.total_equity");
    const liabT = trend("liabilities.total_liabilities");
    const cashT = trend("assets.current.cash");
    const arT = trend("assets.current.accounts_receivable");

    if (assetT?.delta > 0)
      add("positive", tpl(t.tbs_assets_up, { delta: Math.abs(assetT.delta).toLocaleString(), pct: assetT.pct?.toFixed(1) ?? "", first, last }));
    else if (assetT?.delta < 0)
      add("warning", tpl(t.tbs_assets_dn, { delta: Math.abs(assetT.delta).toLocaleString(), first, last }));

    if (cashT?.delta > 0)
      add("positive", tpl(t.tbs_cash_up, { delta: Math.abs(cashT.delta).toLocaleString(), pct: cashT.pct?.toFixed(1) ?? "" }));
    else if (cashT?.delta < 0)
      add("warning", tpl(t.tbs_cash_dn, { delta: Math.abs(cashT.delta).toLocaleString() }));

    if (equityT?.delta > 0)
      add("positive", tpl(t.tbs_equity_up, { delta: Math.abs(equityT.delta).toLocaleString() }));

    if (liabT?.delta < 0)
      add("positive", tpl(t.tbs_liab_dn, { delta: Math.abs(liabT.delta).toLocaleString() }));
    else if (liabT?.delta > 0 && liabT.pct > 5)
      add("warning", tpl(t.tbs_liab_up, { delta: Math.abs(liabT.delta).toLocaleString(), pct: liabT.pct?.toFixed(1) ?? "" }));

    if (arT?.delta > 0)
      add("info", tpl(t.tbs_ar_up, { delta: Math.abs(arT.delta).toLocaleString() }));
  }

  if (docType === "income_statement") {
    const revT = trend("revenue.total");
    const niT = trend("net_income");
    const cogsT = trend("cost_of_goods_sold");

    if (revT?.delta > 0)
      add("positive", tpl(t.tis_rev_up, { delta: Math.abs(revT.delta).toLocaleString(), pct: revT.pct?.toFixed(1) ?? "", first, last }));
    else if (revT?.delta < 0)
      add("warning", tpl(t.tis_rev_dn, { delta: Math.abs(revT.delta).toLocaleString() }));

    if (niT?.delta > 0)
      add("positive", tpl(t.tis_ni_up, { delta: Math.abs(niT.delta).toLocaleString() }));
    else if (niT?.delta < 0)
      add("warning", tpl(t.tis_ni_dn, { delta: Math.abs(niT.delta).toLocaleString() }));

    if (cogsT?.pct > 10)
      add("warning", tpl(t.tis_cogs_up, { pct: cogsT.pct?.toFixed(1) ?? "" }));
  }

  return insights;
}

// DOC_TYPE_LABELS and complementary docs are now language-aware via getUI(lang)

function parseReport(text) {
  if (!text) return { sections: [], citations: [] };

  const citationRegex = /\[SOURCE:\s*([^\]]+)\]/g;
  const rawCitations = [];
  let match;
  while ((match = citationRegex.exec(text)) !== null) rawCitations.push(match[1].trim());
  const citations = [...new Set(rawCitations)];

  const clean = text.replace(/\[SOURCE:[^\]]*\]/g, "").replace(/📋[^\n]*/g, "").trim();

  const sections = [];
  let current = null;
  for (const raw of clean.split("\n")) {
    const line = raw.trim();
    if (!line) continue;
    const m = line.match(/^(?:\d+\.\s+)?\*\*([^*]+)\*\*[:\s—-]*(.*)/);
    if (m) {
      if (current) sections.push(current);
      current = { title: m[1].trim(), body: m[2].trim() };
    } else if (current) {
      current.body += (current.body ? " " : "") + line;
    } else {
      sections.push({ title: null, body: line });
    }
  }
  if (current) sections.push(current);

  return { sections: sections.filter(s => s.body), citations };
}

function generateStaticInsights(schema, docType, lang) {
  if (!schema) return [];
  const insights = [];
  const add = (type, text) => insights.push({ type, text });
  const t = getUI(lang).insightTpls;

  if (docType === "balance_sheet") {
    const curAssets = schema.assets?.current?.total_current;
    const curLiab = schema.liabilities?.current?.total_current;
    const totalLiab = schema.liabilities?.total_liabilities;
    const equity = schema.equity?.total_equity;
    const totalAssets = schema.assets?.total_assets;
    const cash = schema.assets?.current?.cash;
    const ar = schema.assets?.current?.accounts_receivable;

    if (curAssets != null && curLiab != null && curLiab > 0) {
      const cr = (curAssets / curLiab).toFixed(2);
      if (curAssets / curLiab >= 2)
        add("positive", tpl(t.bs_cr_high, { cr }));
      else if (curAssets / curLiab >= 1)
        add("info", tpl(t.bs_cr_mid, { cr }));
      else
        add("warning", tpl(t.bs_cr_low, { cr }));
    }

    if (totalLiab != null && equity != null && equity > 0) {
      const de = (totalLiab / equity).toFixed(2);
      if (totalLiab / equity < 1)
        add("positive", tpl(t.bs_de_low, { de }));
      else if (totalLiab / equity < 2)
        add("info", tpl(t.bs_de_mid, { de }));
      else
        add("warning", tpl(t.bs_de_high, { de }));
    }

    if (equity != null && totalAssets != null && totalAssets > 0) {
      const ep = ((equity / totalAssets) * 100).toFixed(0);
      if (equity / totalAssets >= 0.5)
        add("positive", tpl(t.bs_ep_high, { ep }));
      else if (equity / totalAssets < 0.2)
        add("warning", tpl(t.bs_ep_low, { ep }));
    }

    if (cash != null && curLiab != null && curLiab > 0) {
      const cashRatio = cash / curLiab;
      if (cashRatio < 0.2)
        add("warning", tpl(t.bs_cash_low, { cashPct: (cashRatio * 100).toFixed(0) }));
    }

    if (ar != null && totalAssets != null && totalAssets > 0 && (ar / totalAssets) > 0.3)
      add("info", tpl(t.bs_ar_high, { arPct: ((ar / totalAssets) * 100).toFixed(0) }));
  }

  if (docType === "income_statement") {
    const rev = schema.revenue?.total;
    const cogs = schema.cost_of_goods_sold;
    const opex = schema.operating_expenses?.total;
    const net = schema.net_income;
    const gross = schema.gross_profit ?? (rev != null && cogs != null ? rev - cogs : null);

    if (rev != null && gross != null && rev > 0) {
      const gmVal = (gross / rev) * 100;
      const gm = gmVal.toFixed(1);
      if (gmVal >= 50)
        add("positive", tpl(t.is_gm_high, { gm }));
      else if (gmVal >= 30)
        add("info", tpl(t.is_gm_mid, { gm }));
      else
        add("warning", tpl(t.is_gm_low, { gm }));
    }

    if (rev != null && net != null && rev > 0) {
      const nmVal = (net / rev) * 100;
      const nm = nmVal.toFixed(1);
      if (nmVal >= 15)
        add("positive", tpl(t.is_nm_excellent, { nm }));
      else if (nmVal >= 5)
        add("info", tpl(t.is_nm_moderate, { nm }));
      else if (nmVal >= 0)
        add("warning", tpl(t.is_nm_thin, { nm }));
      else
        add("warning", tpl(t.is_nm_neg, { nm }));
    }

    if (rev != null && opex != null && rev > 0) {
      const opVal = (opex / rev) * 100;
      if (opVal > 50)
        add("warning", tpl(t.is_opex_high, { op: opVal.toFixed(1) }));
    }

    if (rev != null && cogs != null && rev > 0) {
      const cpVal = (cogs / rev) * 100;
      if (cpVal > 70)
        add("warning", tpl(t.is_cogs_high, { cp: cpVal.toFixed(1) }));
    }
  }

  if (docType === "cash_flow_statement") {
    const opCash = schema.operating_activities?.net_cash;
    const net = schema.net_change_in_cash;
    if (opCash != null) {
      if (opCash > 0)
        add("positive", tpl(t.cf_op_pos, { val: fmt(opCash) }));
      else
        add("warning", tpl(t.cf_op_neg, { val: fmt(opCash) }));
    }
    if (net != null && net < 0)
      add("info", tpl(t.cf_net_dec, { val: fmt(Math.abs(net)) }));
  }

  return insights;
}

// KPIs use the flat top-level schema fields (backend already resolves latest period there)
function extractKPIs(schema, docType) {
  if (!schema) return null;

  if (docType === "income_statement") {
    return {
      revenue: schema.revenue?.total,
      netIncome: schema.net_income,
      totalExpenses: ((schema.cost_of_goods_sold || 0) + (schema.operating_expenses?.total || 0)) || null,
      cash: null,
    };
  }

  if (docType === "balance_sheet") {
    return {
      totalAssets: schema.assets?.total_assets,
      totalEquity: schema.equity?.total_equity,
      totalLiabilities: schema.liabilities?.total_liabilities,
      cash: schema.assets?.current?.cash,
    };
  }

  if (docType === "cash_flow_statement") {
    return {
      operatingCash: schema.operating_activities?.net_cash,
      netChange: schema.net_change_in_cash,
      totalExpenses: null,
      cash: schema.ending_cash_balance,
    };
  }
  return null;
}

function kpiDefs(docType, ui) {
  const u = ui || { totalAssets:"Total Assets", totalEquity:"Total Equity", totalLiabilities:"Total Liabilities", cash:"Cash", operatingCash:"Operating Cash", netChange:"Net Change", expenses:"Expenses", endingCash:"Ending Cash", revenue:"Revenue", netIncome:"Net Income" };
  if (docType === "balance_sheet") return [
    { key: "totalAssets", label: u.totalAssets, color: "#34d399" },
    { key: "totalEquity", label: u.totalEquity, color: "#a78bfa" },
    { key: "totalLiabilities", label: u.totalLiabilities, color: "#f87171" },
    { key: "cash", label: u.cash, color: "#fbbf24" },
  ];
  if (docType === "cash_flow_statement") return [
    { key: "operatingCash", label: u.operatingCash, color: "#34d399" },
    { key: "netChange", label: u.netChange, color: "#a78bfa" },
    { key: "totalExpenses", label: u.expenses, color: "#f87171" },
    { key: "cash", label: u.endingCash, color: "#fbbf24" },
  ];
  return [
    { key: "revenue", label: u.revenue, color: "#34d399" },
    { key: "netIncome", label: u.netIncome, color: "#a78bfa" },
    { key: "totalExpenses", label: u.expenses, color: "#f87171" },
    { key: "cash", label: u.cash, color: "#fbbf24" },
  ];
}

export default function App() {
  const [lang, setLang] = useState("en");
  const [showLangMenu, setShowLangMenu] = useState(false);
  const [step, setStep] = useState("upload");
  const [uploadedFiles, setUploadedFiles] = useState([]);
  const [fileName, setFileName] = useState(null);
  const [pasteText, setPasteText] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const [activeSection, setActiveSection] = useState("overview");
  const [chatMessages, setChatMessages] = useState([]);
  const [chatInput, setChatInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);
  const [notification, setNotification] = useState(null);
  const [apiData, setApiData] = useState(null);
  const [sessionId, setSessionId] = useState(null);
  const [isSample, setIsSample] = useState(false);
  const fileInputRef = useRef(null);
  const chatEndRef = useRef(null);

  const t = (key) => getText(lang, key);

  // Re-translate report + pain_points whenever language changes (after a real upload)
  useEffect(() => {
    if (!sessionId || isSample || !apiData) return;
    const formData = new FormData();
    formData.append("session_id", sessionId);
    formData.append("target_lang", lang);
    fetch(`${API_BASE}/translate`, { method: "POST", body: formData })
      .then((r) => r.json())
      .then((data) => {
        if (data.report) {
          setApiData((prev) => ({
            ...prev,
            report: data.report,
            pain_points: data.pain_points ?? prev.pain_points,
          }));
        }
      })
      .catch(() => {});
  }, [lang]); // eslint-disable-line

  const notify = (msg) => {
    setNotification(msg);
    setTimeout(() => setNotification(null), 4000);
  };

  const downloadPDF = () => {
    const doc = new jsPDF({ unit: "pt", format: "letter" });
    const W = doc.internal.pageSize.getWidth();
    const margin = 48;
    const contentW = W - margin * 2;
    let y = 48;

    const addPage = () => { doc.addPage(); y = 48; };
    const checkY = (needed = 20) => { if (y + needed > doc.internal.pageSize.getHeight() - 48) addPage(); };

    const h1 = (text) => {
      checkY(32);
      doc.setFont("helvetica", "bold").setFontSize(20).setTextColor(30, 30, 30);
      doc.text(text, margin, y); y += 28;
    };
    const h2 = (text, color = [50, 50, 50]) => {
      checkY(24);
      doc.setFont("helvetica", "bold").setFontSize(13).setTextColor(...color);
      doc.text(text, margin, y); y += 18;
    };
    const body = (text, indent = 0) => {
      doc.setFont("helvetica", "normal").setFontSize(10).setTextColor(70, 70, 70);
      const lines = doc.splitTextToSize(text, contentW - indent);
      lines.forEach((line) => { checkY(14); doc.text(line, margin + indent, y); y += 14; });
    };
    const rule = () => {
      checkY(10);
      doc.setDrawColor(220, 220, 220).line(margin, y, W - margin, y); y += 10;
    };
    const gap = (n = 8) => { y += n; };

    const data = isSample ? null : apiData;
    const docTypeLabel = data ? (ui.docTypes[data.doc_type] || data.doc_type) : "Sample Report";
    const sourceFile = data?.schema?.source_file || fileName || "Uploaded document";
    const today = new Date().toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" });

    // Header
    doc.setFillColor(15, 15, 25).rect(0, 0, W, 60, "F");
    doc.setFont("helvetica", "bold").setFontSize(22).setTextColor(255, 255, 255);
    doc.text("PocketFin", margin, 38);
    doc.setFont("helvetica", "normal").setFontSize(10).setTextColor(180, 180, 180);
    doc.text("Financial Document Summary", margin + 94, 38);
    doc.setTextColor(140, 140, 140).setFontSize(9);
    doc.text(`Generated ${today}`, W - margin, 38, { align: "right" });
    y = 80;

    // Document info
    h1(docTypeLabel);
    body(`Source: ${sourceFile}`);
    if (data?.ocr_method) body(`Read via: ${data.ocr_method}`);
    if (data?.extraction_confidence != null)
      body(`Extraction confidence: ${Math.round(data.extraction_confidence * 100)}%`);
    gap(16); rule();

    // KPIs
    h2(ui.insightTpls.keyNumbers);
    const kpiList = data ? kpiDefs(data.doc_type, ui).map(k => ({ label: k.label, val: kpis?.[k.key] })) : [
      { label: ui.revenue, val: SYNTHETIC_DATA.revenue },
      { label: ui.netIncome, val: SYNTHETIC_DATA.netIncome },
      { label: ui.expenses, val: SYNTHETIC_DATA.opex + SYNTHETIC_DATA.cogs },
      { label: ui.cash, val: SYNTHETIC_DATA.cash },
    ];
    kpiList.forEach(({ label, val }) => {
      if (val != null) { checkY(16); doc.setFont("helvetica", "bold").setFontSize(10).setTextColor(50, 50, 50); doc.text(`${label}:`, margin + 8, y); doc.setFont("helvetica", "normal").setTextColor(70, 70, 70); doc.text(fmt(val), margin + 110, y); y += 16; }
    });
    gap(8); rule();

    // Key Concerns
    const concerns = data?.pain_points;
    if (concerns?.length) {
      h2(ui.insightTpls.keyConcerns, [180, 80, 30]);
      concerns.forEach((c) => { body(`• ${c.replace(/\[SOURCE:[^\]]*\]/g, "").trim()}`, 8); gap(4); });
      gap(4); rule();
    }

    // Complete your picture
    h2(ui.completeYourPicture);
    const comp = data ? (ui.complementaryDocs[data.doc_type] || []) : [];
    comp.forEach((d) => { body(`• ${d.name}: ${d.why}`, 8); gap(4); });
    if (data?.missing_fields?.length) { gap(4); body(`${ui.fieldsNotFound}: ${data.missing_fields.join(", ")}`); }
    gap(8); rule();

    // Full analysis
    const reportText = data?.report;
    if (reportText) {
      h2(ui.insightTpls.fullAnalysis);
      body(reportText.replace(/\*\*/g, "").replace(/\[SOURCE:[^\]]*\]/g, "").trim());
      gap(8); rule();
    }

    // Disclaimer
    gap(4);
    doc.setFont("helvetica", "italic").setFontSize(8).setTextColor(150, 150, 150);
    const disc = "This report is for informational purposes only. Please consult a qualified accountant or tax professional before making any decisions.";
    doc.splitTextToSize(disc, contentW).forEach((line) => { checkY(12); doc.text(line, margin, y); y += 12; });

    const safeName = (sourceFile || "report").replace(/[^a-z0-9]/gi, "_").toLowerCase();
    doc.save(`pocketfin_${safeName}.pdf`);
  };

  const handleAnalyze = async () => {
    if (!uploadedFiles.length && !pasteText.trim()) { notify(t("noFile")); return; }
    setAnalyzing(true);
    try {
      const formData = new FormData();
      if (uploadedFiles.length) {
        uploadedFiles.forEach((f) => formData.append("files", f));
      } else {
        formData.append("text", pasteText);
      }
      formData.append("target_lang", lang);

      const res = await fetch(`${API_BASE}/analyze`, { method: "POST", body: formData });
      const data = await res.json();

      if (!res.ok) {
        notify(data.detail || "Analysis failed. Please try again.");
        setAnalyzing(false);
        return;
      }

      setApiData(data);
      setSessionId(data.session_id);
      setIsSample(false);
      setStep("report");
      setActiveSection("overview");
      window.scrollTo(0, 0);
    } catch {
      notify("Could not connect to backend. Make sure it is running on port 8000.");
    } finally {
      setAnalyzing(false);
    }
  };

  const handleSample = () => {
    setUploadedFiles([]);
    setFileName(null);
    setPasteText("");
    setIsSample(true);
    setApiData(null);
    setSessionId(null);
    setAnalyzing(true);
    setTimeout(() => {
      setAnalyzing(false);
      setStep("report");
      setActiveSection("overview");
      window.scrollTo(0, 0);
      notify(t("sampleLoaded"));
    }, 1400);
  };

  const handleBack = () => {
    if (sessionId) {
      fetch(`${API_BASE}/session/${sessionId}`, { method: "DELETE" }).catch(() => {});
    }
    setStep("upload");
    setApiData(null);
    setSessionId(null);
    setIsSample(false);
    setUploadedFiles([]);
    setFileName(null);
    setChatMessages([]);
  };

  const handleChat = async () => {
    if (!chatInput.trim()) return;
    const userMsg = { role: "user", text: chatInput };
    setChatMessages((m) => [...m, userMsg]);
    const q = chatInput;
    setChatInput("");
    setChatLoading(true);

    if (sessionId && !isSample) {
      try {
        const res = await fetch(`${API_BASE}/chat`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session_id: sessionId, question: q, target_lang: lang }),
        });
        const data = await res.json();
        setChatMessages((m) => [...m, { role: "assistant", text: data.answer }]);
      } catch {
        setChatMessages((m) => [...m, { role: "assistant", text: "Could not reach the server." }]);
      }
    } else {
      await new Promise((r) => setTimeout(r, 800 + Math.random() * 500));
      const reply = getChatResponse(lang, q);
      setChatMessages((m) => [...m, { role: "assistant", text: reply }]);
    }
    setChatLoading(false);
  };

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [chatMessages, chatLoading]);

  const synth = SYNTHETIC_DATA;
  const sections = t("sections");
  const ui = getUI(lang);

  // For multi-doc uploads, return the schema for a specific doc_type if available
  const getSchemaFor = (docType) => {
    if (!apiData) return null;
    if (apiData.schemas_by_type?.[docType]) return apiData.schemas_by_type[docType];
    if (apiData.doc_type === docType) return apiData.schema;
    return null;
  };

  // For KPIs, prefer income_statement for revenue/income, balance_sheet for assets, cash_flow for cash
  const primarySchema = apiData?.schema || null;
  const incomeSchema = apiData ? (getSchemaFor("income_statement") || primarySchema) : null;
  const balanceSchema = apiData ? (getSchemaFor("balance_sheet") || primarySchema) : null;
  const cashSchema = apiData ? (getSchemaFor("cash_flow_statement") || primarySchema) : null;

  const kpis = apiData
    ? (() => {
        const inc = incomeSchema;
        const bal = balanceSchema;
        const cf = cashSchema;
        const dt = apiData.doc_type;
        // Multi-doc: pull from best available schema for each KPI
        if (apiData.documents?.length > 1) {
          return {
            revenue: inc?.revenue?.total,
            netIncome: inc?.net_income,
            totalExpenses: ((inc?.cost_of_goods_sold || 0) + (inc?.operating_expenses?.total || 0)) || null,
            cash: cf?.ending_cash_balance ?? bal?.assets?.current?.cash ?? inc?.assets?.current?.cash,
            totalAssets: bal?.assets?.total_assets,
            totalEquity: bal?.equity?.total_equity,
            totalLiabilities: bal?.liabilities?.total_liabilities,
            operatingCash: cf?.operating_activities?.net_cash,
            netChange: cf?.net_change_in_cash,
          };
        }
        return extractKPIs(apiData.schema, dt);
      })()
    : { revenue: synth.revenue, netIncome: synth.netIncome, totalExpenses: synth.opex + synth.cogs, cash: synth.cash, totalAssets: null, totalEquity: null, totalLiabilities: null, operatingCash: null, netChange: null };

  const painPoints = apiData
    ? (apiData.pain_points || []).map((text) => ({ text }))
    : t("painpoints");

  const reportSub = apiData
    ? (apiData.schema?.source_file || fileName || "Uploaded document")
    : `${synth.business} · ${synth.period}`;

  return (
    <div className="app">
      {notification && <div className="notification" role="alert" aria-live="polite">{notification}</div>}

      {/* Header */}
      <header className="header">
        <div className="logo">
          <div className="logo-name">PocketFin</div>
          <div className="logo-sub">{t("tagline")}</div>
        </div>

        <div className="lang-selector">
          <button className="lang-btn" onClick={() => setShowLangMenu((v) => !v)}>
            {LANGUAGES.find((l) => l.code === lang)?.flag}{" "}
            {LANGUAGES.find((l) => l.code === lang)?.label}
            <span className="chevron">▾</span>
          </button>
          {showLangMenu && (
            <div className="lang-menu">
              {LANGUAGES.map((l) => (
                <button
                  key={l.code}
                  className={`lang-option ${lang === l.code ? "active" : ""}`}
                  onClick={() => { setLang(l.code); setShowLangMenu(false); }}
                >
                  {l.flag} {l.label}
                </button>
              ))}
            </div>
          )}
        </div>
      </header>

      <main className="main">

        {/* ── UPLOAD SCREEN ─────────────────────────────────────── */}
        {step === "upload" && (
          <div className="fade-in">
            <div className="hero">
              <div className="hero-badge">Free · Private · No Jargon</div>
              <h1 className="hero-title">{t("tagline")}</h1>
              <p className="hero-sub">{t("subtitle")}</p>
            </div>

            <div className="card">
              <div className="card-title">{t("uploadTitle")}</div>

              <div className="upload-zone" onClick={() => fileInputRef.current.click()}>
                <div className="upload-btn-label">{t("uploadBtn")}</div>
                <div className="upload-hint">PDF, image, or text · Max 10MB · Multiple files OK</div>
                {uploadedFiles.length > 0 && (
                  <div className="upload-success">
                    {uploadedFiles.map((f, i) => <div key={i}>Saved — {f.name}</div>)}
                  </div>
                )}
              </div>
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.png,.jpg,.jpeg,.txt"
                multiple
                style={{ display: "none" }}
                onChange={(e) => {
                  const files = Array.from(e.target.files);
                  if (files.length) { setUploadedFiles(files); setFileName(files.map(f => f.name).join(", ")); }
                }}
              />

              <div className="paste-label">{t("orPaste")}</div>
              <textarea
                className="paste-area"
                value={pasteText}
                onChange={(e) => setPasteText(e.target.value)}
                placeholder="Paste financial document text here..."
              />

              <button className="analyze-btn" onClick={handleAnalyze} disabled={analyzing} aria-label={analyzing ? "Analyzing document, please wait" : "Analyze document"}>
                {analyzing ? <><span className="spinner" /> {t("analyzing")}</> : t("analyze")}
              </button>
            </div>

            <button className="sample-btn" onClick={handleSample}>
              {t("useSample")}
            </button>

          </div>
        )}

        {/* ── REPORT SCREEN ─────────────────────────────────────── */}
        {step === "report" && (
          <div className="fade-in">
            <div className="report-header">
              <button className="back-btn" onClick={handleBack}>{ui.insightTpls.back}</button>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div className="report-title">{t("reportTitle")}</div>
                <div className="report-sub">{reportSub}</div>
              </div>
              <button className="dl-btn" onClick={downloadPDF}>
                {t("download")}
              </button>
            </div>

            {/* Tabs */}
            <div className="tabs" role="tablist" aria-label="Report sections">
              {Object.entries(sections).map(([key, label]) => (
                <button
                  key={key}
                  role="tab"
                  aria-selected={activeSection === key}
                  aria-controls={`tabpanel-${key}`}
                  id={`tab-${key}`}
                  className={`tab-btn ${activeSection === key ? "active" : ""}`}
                  onClick={() => setActiveSection(key)}
                >
                  {label}
                </button>
              ))}
            </div>

            {/* OVERVIEW */}
            {activeSection === "overview" && (
              <div className="fade-in">
                {(() => {
                  // Precompute sample monthly deltas for all 4 KPIs
                  const m = synth.monthly;
                  const janNet = m[0].revenue - m[0].expenses;
                  const decNet = m[11].revenue - m[11].expenses;
                  const sampleDeltas = {
                    revenue:       fmtDelta(m[11].revenue - m[0].revenue,       ((m[11].revenue - m[0].revenue) / m[0].revenue) * 100),
                    netIncome:     fmtDelta(decNet - janNet,                      ((decNet - janNet) / Math.abs(janNet)) * 100),
                    totalExpenses: fmtDelta(m[11].expenses - m[0].expenses,      ((m[11].expenses - m[0].expenses) / m[0].expenses) * 100),
                    cash:          fmtDelta(synth.cash - 32000,                  ((synth.cash - 32000) / 32000) * 100),
                  };
                  const trendPaths = {
                    totalAssets: "assets.total_assets", totalEquity: "equity.total_equity",
                    totalLiabilities: "liabilities.total_liabilities", cash: "assets.current.cash",
                    revenue: "revenue.total", netIncome: "net_income",
                  };
                  const kpiList = apiData ? kpiDefs(apiData.doc_type, ui) : [
                    { key: "revenue",       label: ui.revenue,        color: "#34d399" },
                    { key: "netIncome",     label: ui.netIncome,      color: "#a78bfa" },
                    { key: "totalExpenses", label: ui.totalExpenses,  color: "#f87171" },
                    { key: "cash",          label: ui.cash,           color: "#fbbf24" },
                  ];
                  return (
                    <div className="kpi-grid">
                      {kpiList.map((k) => {
                        const tr = apiData && trendPaths[k.key] ? fieldTrend(apiData.schema, trendPaths[k.key]) : null;
                        const delta = tr ? fmtDelta(tr.delta, tr.pct) : (isSample ? (sampleDeltas[k.key] || null) : null);
                        return (
                          <div key={k.key} className="kpi-card" style={{ "--kpi-color": k.color }}>
                            <div className="kpi-label">{k.label}</div>
                            <div className="kpi-value" style={{ color: k.color }}>{fmt(kpis?.[k.key])}</div>
                            {delta && (
                              <div className="kpi-delta" style={{ color: delta.positive ? "#34d399" : "#f87171" }}>
                                {delta.arrow} {delta.text}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  );
                })()}

                {/* Sample trend chart right after KPIs */}
                {isSample && (
                  <div className="card">
                    <div className="card-title">{ui.insightTpls.monthlyRevExp}</div>
                    <BarChart data={synth.monthly} />
                  </div>
                )}

                {/* Trend charts for multi-period documents */}
                {apiData?.schema?.periods?.[0]?.period && (() => {
                  const dt = apiData.doc_type;
                  const trendDefs = dt === "balance_sheet" ? [
                    { path: "assets.total_assets", label: ui.totalAssets, color: "#34d399" },
                    { path: "equity.total_equity", label: ui.totalEquity, color: "#a78bfa" },
                    { path: "liabilities.total_liabilities", label: ui.totalLiabilities, color: "#f87171" },
                    { path: "assets.current.cash", label: ui.cash, color: "#fbbf24" },
                  ] : dt === "income_statement" ? [
                    { path: "revenue.total", label: ui.revenue, color: "#34d399" },
                    { path: "net_income", label: ui.netIncome, color: "#a78bfa" },
                  ] : [];
                  const active = trendDefs.map(t => ({ ...t, tr: fieldTrend(apiData.schema, t.path) })).filter(t => t.tr);
                  if (!active.length) return null;
                  return (
                    <div className="card">
                      <div className="card-title">{ui.trends}</div>
                      <div className="trend-grid">
                        {active.map(t => (
                          <div key={t.label} className="trend-item">
                            <div className="chart-label">{t.label}</div>
                            <TrendChart labels={t.tr.labels} values={t.tr.vals} color={t.color} />
                          </div>
                        ))}
                      </div>
                    </div>
                  );
                })()}

                {/* Static ratio snapshot for single-period docs */}
                {apiData && (() => {
                  const staticInsights = generateStaticInsights(apiData.schema, apiData.doc_type, lang);
                  if (!staticInsights.length) return null;
                  const positives = staticInsights.filter(i => i.type === "positive");
                  const warnings = staticInsights.filter(i => i.type === "warning");
                  const infos = staticInsights.filter(i => i.type === "info");
                  return (
                    <div className="card">
                      <div className="card-title">{ui.financialHealth}</div>
                      {[...positives, ...warnings, ...infos].map((item, i) => (
                        <div key={i} className="advice-item advice-snapshot" style={{
                          borderLeft: `3px solid ${item.type === "positive" ? "#34d399" : item.type === "warning" ? "#fb923c" : "#60a5fa"}`,
                          paddingLeft: 12, marginBottom: 10, display: "flex", gap: 10, alignItems: "flex-start"
                        }}>
                          <span style={{ color: item.type === "positive" ? "#34d399" : item.type === "warning" ? "#fb923c" : "#60a5fa", fontWeight: 700, flexShrink: 0 }}>
                            {item.type === "positive" ? "✓" : item.type === "warning" ? "!" : "i"}
                          </span>
                          <p className="body-text" style={{ margin: 0, fontSize: 13 }}>{item.text}</p>
                        </div>
                      ))}
                    </div>
                  );
                })()}

                {/* Charts from document data */}
                {apiData?.viz_specs?.length > 0 && (
                  <div className="card">
                    <div className="card-title">Charts</div>
                    {apiData.viz_specs.map((spec, i) => (
                      <div key={i} style={{ marginBottom: i < apiData.viz_specs.length - 1 ? 28 : 0 }}>
                        <div className="chart-label">{spec.title}</div>
                        {spec.chart_type === "doughnut"
                          ? <VizDonutChart spec={spec} />
                          : <VizBarChart spec={spec} />}
                      </div>
                    ))}
                  </div>
                )}

                {/* Complete Your Picture */}
                {apiData && (
                  <div className="card">
                    <div className="card-title">{ui.completeYourPicture}</div>
                    <p className="body-text" style={{ marginBottom: 14 }}>
                      <strong>{ui.docTypes[apiData.doc_type] || apiData.doc_type}</strong>
                    </p>
                    {(ui.complementaryDocs[apiData.doc_type] || []).map((doc, i) => (
                      <div key={i} className="comp-doc-row">
                        <div className="comp-doc-icon">📄</div>
                        <div>
                          <div className="comp-doc-name">{doc.name}</div>
                          <div className="comp-doc-why">{doc.why}</div>
                        </div>
                      </div>
                    ))}
                    {apiData.missing_fields?.length > 0 && (
                      <div style={{ marginTop: 16 }}>
                        <div className="missing-fields-label">Fields not found in this document:</div>
                        <div className="missing-fields-list">
                          {apiData.missing_fields.map((f, i) => (
                            <span key={i} className="missing-field-tag">{f}</span>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {/* Strengths, Concerns, Advice — merged from Advice tab */}
                {apiData ? (() => {
                  const trendInsights = generateTrendInsights(apiData.schema, apiData.doc_type, lang);
                  const staticInsights = generateStaticInsights(apiData.schema, apiData.doc_type, lang);
                  const allInsights = [...trendInsights, ...staticInsights];
                  const positives = allInsights.filter(i => i.type === "positive");
                  const warnings = [
                    ...(apiData.pain_points || []).map(text => ({ text })),
                    ...allInsights.filter(i => i.type === "warning"),
                  ];
                  const infos = allInsights.filter(i => i.type === "info");
                  return (
                    <>
                      {positives.length > 0 && (
                        <div className="card advice-card">
                          <div className="advice-section-title advice-title-positive">{ui.strengths}</div>
                          {positives.map((item, i) => (
                            <div key={i} className="advice-item advice-positive">
                              <span className="advice-icon">✓</span>
                              <p className="advice-text">{item.text}</p>
                            </div>
                          ))}
                        </div>
                      )}
                      {warnings.length > 0 && (
                        <div className="card advice-card">
                          <div className="advice-section-title advice-title-warning">{ui.areasOfConcern}</div>
                          {warnings.map((item, i) => (
                            <div key={i} className="advice-item advice-warning">
                              <span className="advice-icon">!</span>
                              <p className="advice-text">{item.text}</p>
                            </div>
                          ))}
                        </div>
                      )}
                      {infos.length > 0 && (
                        <div className="card advice-card">
                          <div className="advice-section-title advice-title-info">{ui.thingsToMonitor}</div>
                          {infos.map((item, i) => (
                            <div key={i} className="advice-item advice-info">
                              <span className="advice-icon">i</span>
                              <p className="advice-text">{item.text}</p>
                            </div>
                          ))}
                        </div>
                      )}
                      <div className="card advice-card">
                        <div className="advice-section-title advice-title-info">{ui.askAccountant}</div>
                        {ui.accountantQs.map((q, i) => (
                          <div key={i} className="advice-item advice-info">
                            <span className="advice-icon">?</span>
                            <p className="advice-text">{q}</p>
                          </div>
                        ))}
                      </div>
                    </>
                  );
                })() : (
                  <>
                    <div className="card advice-card">
                      <div className="advice-section-title advice-title-warning">{ui.areasOfConcern}</div>
                      {t("painpoints").map((p, i) => (
                        <div key={i} className="advice-item advice-warning">
                          <span className="advice-icon">!</span>
                          <p className="advice-text">{p.text}</p>
                        </div>
                      ))}
                    </div>
                    <div className="card advice-card">
                      <div className="advice-section-title advice-title-info">{ui.askAccountant}</div>
                      {[
                        "Is my current debt level appropriate for my business size and stage?",
                        "Am I setting aside enough for taxes based on this period's performance?",
                        "Are there expenses I could reduce without hurting operations?",
                        "What financial ratios should I be tracking month to month?",
                      ].map((q, i) => (
                        <div key={i} className="advice-item advice-info">
                          <span className="advice-icon">?</span>
                          <p className="advice-text">{q}</p>
                        </div>
                      ))}
                    </div>
                  </>
                )}

              </div>
            )}

            {/* REVENUE / ASSETS */}
            {activeSection === "revenue" && (
              <div className="fade-in">
                {apiData ? (() => {
                  // For multi-doc: prefer balance_sheet for assets tab, income_statement for revenue
                  const isMulti = apiData.documents?.length > 1;
                  const s = isMulti
                    ? (getSchemaFor("income_statement") || getSchemaFor("balance_sheet") || apiData.schema)
                    : apiData.schema;
                  const dt = isMulti
                    ? (getSchemaFor("income_statement") ? "income_statement" : (getSchemaFor("balance_sheet") ? "balance_sheet" : apiData.doc_type))
                    : apiData.doc_type;
                  if (dt === "balance_sheet") {
                    const assetTrend = fieldTrend(apiData.schema, "assets.total_assets");
                    const cashTrend = fieldTrend(apiData.schema, "assets.current.cash");
                    const cur = s.assets?.current?.total_current;
                    const nonCur = s.assets?.non_current?.total_non_current;
                    const assetBreakdownSpec = (cur != null || nonCur != null) ? {
                      chart_type: "bar", title: ui.insightTpls.assetBreakdown,
                      data: { labels: [ui.insightTpls.currentAssets, ui.insightTpls.nonCurrentAssets], datasets: [{ label: ui.insightTpls.amountLabel, data: [cur || 0, nonCur || 0], backgroundColor: ["#34d399", "#60a5fa"] }] },
                      options: { responsive: true, plugins: { legend: { display: false } } }
                    } : null;
                    return (
                      <>
                        <div className="card">
                          <div className="card-title">{ui.assets}</div>
                          {s.assets?.total_assets != null && (
                            <p className="body-text">{ui.insightTpls.totalAssetsLabel}: <strong style={{ color: "#34d399" }}>{fmt(s.assets.total_assets)}</strong></p>
                          )}
                          <div className="exp-list" style={{ marginTop: 14 }}>
                            {s.assets?.current?.total_current != null && <div className="exp-row"><span className="exp-label">{ui.insightTpls.currentAssets}</span><span className="exp-val">{fmt(s.assets.current.total_current)}</span></div>}
                            {s.assets?.current?.cash != null && <div className="exp-row"><span className="exp-label" style={{paddingLeft:12}}>{ui.cash}</span><span className="exp-val">{fmt(s.assets.current.cash)}</span></div>}
                            {s.assets?.current?.accounts_receivable != null && <div className="exp-row"><span className="exp-label" style={{paddingLeft:12}}>{ui.insightTpls.accountsReceivable}</span><span className="exp-val">{fmt(s.assets.current.accounts_receivable)}</span></div>}
                            {s.assets?.current?.inventory != null && <div className="exp-row"><span className="exp-label" style={{paddingLeft:12}}>{ui.insightTpls.inventory}</span><span className="exp-val">{fmt(s.assets.current.inventory)}</span></div>}
                            {s.assets?.non_current?.total_non_current != null && <div className="exp-row"><span className="exp-label">{ui.insightTpls.nonCurrentAssets}</span><span className="exp-val">{fmt(s.assets.non_current.total_non_current)}</span></div>}
                          </div>
                          {assetBreakdownSpec && <div style={{ marginTop: 20 }}><VizBarChart spec={assetBreakdownSpec} /></div>}
                        </div>
                        {(assetTrend || cashTrend) && (
                          <div className="card">
                            <div className="card-title">{ui.trends}</div>
                            <div className="trend-grid">
                              {assetTrend && <div className="trend-item"><div className="chart-label">{ui.totalAssets}</div><TrendChart labels={assetTrend.labels} values={assetTrend.vals} color="#34d399" /></div>}
                              {cashTrend && <div className="trend-item"><div className="chart-label">{ui.cash}</div><TrendChart labels={cashTrend.labels} values={cashTrend.vals} color="#fbbf24" /></div>}
                            </div>
                          </div>
                        )}
                      </>
                    );
                  }
                  // income_statement / cash_flow revenue tab
                  const revTrend = fieldTrend(apiData.schema, "revenue.total");
                  const revSpec = apiData.viz_specs?.find(v => v.title?.toLowerCase().includes("revenue"));
                  return (
                    <>
                      <div className="card">
                        <div className="card-title">{ui.revenue}</div>
                        {s.revenue?.total != null ? (
                          <p className="body-text">{ui.insightTpls.totalRevenueLabel}: <strong style={{ color: "#34d399" }}>{fmt(s.revenue.total)}</strong></p>
                        ) : (
                          <p className="body-text" style={{ color: "#9ca3af" }}>{ui.insightTpls.revenueNotFound}</p>
                        )}
                        {s.revenue?.line_items?.length > 0 && (
                          <div className="exp-list" style={{ marginTop: 14 }}>
                            {s.revenue.line_items.map((item, i) => (
                              <div key={i} className="exp-row"><span className="exp-label" style={{paddingLeft:12}}>{item.label}</span><span className="exp-val">{fmt(item.amount)}</span></div>
                            ))}
                          </div>
                        )}
                      </div>
                      {revTrend && (
                        <div className="card">
                          <div className="card-title">{ui.revenueOverTime}</div>
                          <TrendChart labels={revTrend.labels} values={revTrend.vals} color="#34d399" />
                        </div>
                      )}
                      {revSpec && !revTrend && (
                        <div className="card">
                          <div className="chart-label">{revSpec.title}</div>
                          <VizBarChart spec={revSpec} />
                        </div>
                      )}
                    </>
                  );
                })() : (
                  <>
                    <div className="card">
                      <div className="card-title">{ui.insightTpls.summaryTitle}</div>
                      <p className="body-text">
                        Your business brought in <strong style={{ color: "#10b981" }}>{fmt(synth.revenue)}</strong> in total revenue.
                        Most came from product sales ({fmt(310000)}) and the rest from services ({fmt(110000)}).
                      </p>
                    </div>
                    <div className="card">
                      <div className="chart-label">{ui.insightTpls.revenueBreakdown}</div>
                      <div className="rev-bars">
                        {[{ label: ui.insightTpls.productSales, value: 310000, pct: 74 }, { label: ui.insightTpls.services, value: 110000, pct: 26 }].map((r) => (
                          <div key={r.label} className="rev-bar-card">
                            <div className="rev-value" style={{ color: "#10b981" }}>{fmt(r.value)}</div>
                            <div className="rev-label">{r.label} · {r.pct}%</div>
                            <div className="rev-track"><div className="rev-fill" style={{ width: r.pct + "%", background: "#10b981" }} /></div>
                          </div>
                        ))}
                      </div>
                    </div>
                  </>
                )}
              </div>
            )}

            {/* EXPENSES / LIABILITIES */}
            {activeSection === "expenses" && (
              <div className="fade-in">
                {apiData ? (() => {
                  const isMulti = apiData.documents?.length > 1;
                  const s = isMulti
                    ? (getSchemaFor("income_statement") || getSchemaFor("balance_sheet") || apiData.schema)
                    : apiData.schema;
                  const dt = isMulti
                    ? (getSchemaFor("income_statement") ? "income_statement" : (getSchemaFor("balance_sheet") ? "balance_sheet" : apiData.doc_type))
                    : apiData.doc_type;
                  if (dt === "balance_sheet") {
                    const liabTrend = fieldTrend(apiData.schema, "liabilities.total_liabilities");
                    const curLiab = s.liabilities?.current?.total_current;
                    const nonCurLiab = s.liabilities?.non_current?.total_non_current;
                    const liabBreakdownSpec = (curLiab != null || nonCurLiab != null) ? {
                      chart_type: "bar", title: ui.insightTpls.liabilityBreakdown,
                      data: { labels: [ui.insightTpls.currentLiabilities, ui.insightTpls.nonCurrentLiabilities], datasets: [{ label: ui.insightTpls.amountLabel, data: [curLiab || 0, nonCurLiab || 0], backgroundColor: ["#f87171", "#fb923c"] }] },
                      options: { responsive: true, plugins: { legend: { display: false } } }
                    } : null;
                    return (
                      <>
                        <div className="card">
                          <div className="card-title">{ui.insightTpls.liabilities}</div>
                          {s.liabilities?.total_liabilities != null && (
                            <p className="body-text">{ui.insightTpls.totalLiabilitiesLabel}: <strong style={{ color: "#f87171" }}>{fmt(s.liabilities.total_liabilities)}</strong></p>
                          )}
                          <div className="exp-list" style={{ marginTop: 14 }}>
                            {s.liabilities?.current?.total_current != null && <div className="exp-row"><span className="exp-label">{ui.insightTpls.currentLiabilities}</span><span className="exp-val">{fmt(s.liabilities.current.total_current)}</span></div>}
                            {s.liabilities?.current?.accounts_payable != null && <div className="exp-row"><span className="exp-label" style={{paddingLeft:12}}>{ui.insightTpls.accountsPayable}</span><span className="exp-val">{fmt(s.liabilities.current.accounts_payable)}</span></div>}
                            {s.liabilities?.current?.short_term_debt != null && <div className="exp-row"><span className="exp-label" style={{paddingLeft:12}}>{ui.insightTpls.shortTermDebt}</span><span className="exp-val">{fmt(s.liabilities.current.short_term_debt)}</span></div>}
                            {s.liabilities?.non_current?.total_non_current != null && <div className="exp-row"><span className="exp-label">{ui.insightTpls.nonCurrentLiabilities}</span><span className="exp-val">{fmt(s.liabilities.non_current.total_non_current)}</span></div>}
                          </div>
                          {liabBreakdownSpec && <div style={{ marginTop: 20 }}><VizBarChart spec={liabBreakdownSpec} /></div>}
                        </div>
                        {liabTrend && (
                          <div className="card">
                            <div className="card-title">{ui.insightTpls.liabilitiesOverTime}</div>
                            <TrendChart labels={liabTrend.labels} values={liabTrend.vals} color="#f87171" />
                          </div>
                        )}
                      </>
                    );
                  }
                  // income_statement expenses tab
                  const expTrend = fieldTrend(apiData.schema, "operating_expenses.total");
                  const expSpec = apiData.viz_specs?.find(v => v.title?.toLowerCase().includes("expense"));
                  return (
                    <>
                      <div className="card">
                        <div className="card-title">{ui.expenses}</div>
                        <p className="body-text">
                          {s.cost_of_goods_sold != null && <>{ui.insightTpls.costOfGoodsSold}: <strong style={{ color: "#ef4444" }}>{fmt(s.cost_of_goods_sold)}</strong><br /></>}
                          {s.operating_expenses?.total != null && <>{ui.insightTpls.totalOpex}: <strong style={{ color: "#f59e0b" }}>{fmt(s.operating_expenses.total)}</strong></>}
                          {s.cost_of_goods_sold == null && s.operating_expenses?.total == null && <span style={{ color: "#9ca3af" }}>{ui.insightTpls.expenseNotFound}</span>}
                        </p>
                        {s.operating_expenses?.line_items?.length > 0 && (
                          <div className="exp-list" style={{ marginTop: 14 }}>
                            {s.operating_expenses.line_items.map((item, i) => (
                              <div key={i} className="exp-row"><span className="exp-label" style={{paddingLeft:12}}>{item.label}</span><span className="exp-val">{fmt(item.amount)}</span></div>
                            ))}
                          </div>
                        )}
                      </div>
                      {expSpec && (
                        <div className="card">
                          <div className="chart-label">{expSpec.title}</div>
                          {expSpec.chart_type === "doughnut" ? <VizDonutChart spec={expSpec} /> : <VizBarChart spec={expSpec} />}
                        </div>
                      )}
                      {expTrend && (
                        <div className="card">
                          <div className="card-title">{ui.expenses} — {ui.trends}</div>
                          <TrendChart labels={expTrend.labels} values={expTrend.vals} color="#fb923c" />
                        </div>
                      )}
                    </>
                  );
                })() : (
                  <>
                    <div className="card">
                      <div className="card-title">{ui.insightTpls.summaryTitle}</div>
                      <p className="body-text">
                        It cost <strong style={{ color: "#ef4444" }}>{fmt(synth.cogs)}</strong> to make or source what you sold.
                        Running the business cost another <strong style={{ color: "#f59e0b" }}>{fmt(synth.opex)}</strong>.
                      </p>
                    </div>
                    <div className="card">
                      <div className="chart-label">{ui.insightTpls.expenseBreakdown}</div>
                      <DonutChart data={synth.expenses} />
                      <div className="exp-list">
                        {synth.expenses.map((e) => (
                          <div key={e.label} className="exp-row">
                            <span className="exp-label">{e.label}</span>
                            <span className="exp-val">{fmt(e.value)}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  </>
                )}
              </div>
            )}

            {/* PROFIT / EQUITY */}
            {activeSection === "profit" && (
              <div className="fade-in">
                {apiData ? (() => {
                  const isMulti = apiData.documents?.length > 1;
                  // Profit tab: prefer income_statement, fall back to cash_flow, then primary
                  const s = isMulti
                    ? (getSchemaFor("income_statement") || getSchemaFor("cash_flow_statement") || apiData.schema)
                    : apiData.schema;
                  const dt = isMulti
                    ? (getSchemaFor("income_statement") ? "income_statement" : (getSchemaFor("cash_flow_statement") ? "cash_flow_statement" : apiData.doc_type))
                    : apiData.doc_type;
                  if (dt === "balance_sheet") {
                    const equityTrend = fieldTrend(apiData.schema, "equity.total_equity");
                    return (
                      <>
                        <div className="card">
                          <div className="card-title">{ui.insightTpls.equity}</div>
                          {s.equity?.total_equity != null && (
                            <p className="body-text">{ui.insightTpls.totalEquityLabel}: <strong style={{ color: "#a78bfa" }}>{fmt(s.equity.total_equity)}</strong></p>
                          )}
                          <div className="exp-list" style={{ marginTop: 14 }}>
                            {s.equity?.retained_earnings != null && <div className="exp-row"><span className="exp-label">{ui.insightTpls.retainedEarnings}</span><span className="exp-val">{fmt(s.equity.retained_earnings)}</span></div>}
                            {s.equity?.common_stock != null && <div className="exp-row"><span className="exp-label">{ui.insightTpls.commonStock}</span><span className="exp-val">{fmt(s.equity.common_stock)}</span></div>}
                          </div>
                        </div>
                        {equityTrend && (
                          <div className="card">
                            <div className="card-title">{ui.insightTpls.equityOverTime}</div>
                            <TrendChart labels={equityTrend.labels} values={equityTrend.vals} color="#a78bfa" />
                          </div>
                        )}
                      </>
                    );
                  }
                  // income_statement / cash_flow profit tab
                  // For multi-doc, supplement income data with cash flow data
                  const cfSchema = isMulti ? (getSchemaFor("cash_flow_statement") || s) : s;
                  const niTrend = fieldTrend(apiData.schema, "net_income");
                  const waterfallSpec = apiData.viz_specs?.find(v => v.title?.toLowerCase().includes("waterfall") || v.title?.toLowerCase().includes("profit"));
                  const endingCash = cfSchema?.ending_cash_balance ?? s?.ending_cash_balance;
                  const opCash = cfSchema?.operating_activities?.net_cash ?? s?.operating_activities?.net_cash;
                  return (
                    <>
                      <div className="card">
                        <div className="card-title">{ui.profit}</div>
                        <p className="body-text">
                          {s.net_income != null && <>{ui.insightTpls.netIncomeLabel}: <strong style={{ color: "#4f46e5" }}>{fmt(s.net_income)}</strong><br /></>}
                          {s.gross_profit != null && <>{ui.insightTpls.grossProfit}: <strong style={{ color: "#10b981" }}>{fmt(s.gross_profit)}</strong><br /></>}
                          {endingCash != null && <>{ui.insightTpls.endingCash}: <strong style={{ color: "#f59e0b" }}>{fmt(endingCash)}</strong><br /></>}
                          {opCash != null && <>{ui.insightTpls.cashFromOps}: <strong style={{ color: "#34d399" }}>{fmt(opCash)}</strong></>}
                          {s.net_income == null && s.gross_profit == null && endingCash == null && <span style={{ color: "#9ca3af" }}>{ui.insightTpls.profitNotFound}</span>}
                        </p>
                      </div>
                      {waterfallSpec && (
                        <div className="card">
                          <div className="chart-label">{waterfallSpec.title}</div>
                          <VizBarChart spec={waterfallSpec} />
                        </div>
                      )}
                      {niTrend && (
                        <div className="card">
                          <div className="card-title">{ui.netIncomeOverTime}</div>
                          <TrendChart labels={niTrend.labels} values={niTrend.vals} color="#a78bfa" />
                        </div>
                      )}
                    </>
                  );
                })() : (
                  <>
                    <div className="card">
                      <div className="card-title">{ui.insightTpls.summaryTitle}</div>
                      <p className="body-text" style={{ marginBottom: 10 }}>
                        After all costs, your business kept <strong style={{ color: "#4f46e5" }}>{fmt(synth.netIncome)}</strong>.
                        That means about 19 cents of every dollar earned was profit.
                      </p>
                      <p className="body-text">
                        You ended the period with <strong style={{ color: "#f59e0b" }}>{fmt(synth.cash)}</strong> in cash.
                      </p>
                    </div>
                    <div className="card">
                      <div className="chart-label">{ui.insightTpls.revenueToProfitTitle}</div>
                      <WaterfallChart revenue={synth.revenue} cogs={synth.cogs} opex={synth.opex} net={synth.netIncome} />
                    </div>
                  </>
                )}
              </div>
            )}

            {/* SOURCES TAB */}
            {activeSection === "sources" && (
              <div className="fade-in" id="tabpanel-sources" role="tabpanel" aria-labelledby="tab-sources">
                {apiData ? (() => {
                  const isMulti = apiData.documents?.length > 1;
                  const s = apiData.schema;
                  const dt = apiData.doc_type;
                  const { citations } = parseReport(apiData.report || "");
                  // For multi-doc: build docs list from documents array; for single-doc use primary
                  const allDocs = isMulti
                    ? apiData.documents
                    : [{ doc_type: dt, schema: s, source_file: s?.source_file, ocr_method: apiData.ocr_method, confidence: apiData.extraction_confidence }];

                  const FieldRow = ({ label, value, cited }) => (
                    <div className={`src-field-row ${cited ? "src-field-cited" : ""} ${value == null ? "src-field-missing" : ""}`}>
                      <span className="src-field-label">{label}</span>
                      <span className={`src-field-val ${value == null ? "src-field-null" : ""}`}>
                        {value != null ? fmt(value) : "—"}
                      </span>
                      {cited && <span className="src-cited-badge">cited</span>}
                    </div>
                  );

                  const isCited = (path) => citations.some(c => c.includes(path));

                  const ss = ui.srcSections;
                  const t = ui.insightTpls;
                  const buildSections = (sch, docType) => {
                    if (docType === "income_statement") return [
                      { title: ss.revenue, color: "#34d399", fields: [
                        { label: ss.revenue, value: sch.revenue?.total, path: "revenue.total" },
                        ...(sch.revenue?.line_items || []).map(li => ({ label: `  ${li.label}`, value: li.amount, path: "revenue.line_items" })),
                      ]},
                      { title: ss.costGross, color: "#f87171", fields: [
                        { label: t.costOfGoodsSold, value: sch.cost_of_goods_sold, path: "cost_of_goods_sold" },
                        { label: t.grossProfit, value: sch.gross_profit, path: "gross_profit" },
                      ]},
                      { title: ss.opex, color: "#fb923c", fields: [
                        { label: t.totalOpex, value: sch.operating_expenses?.total, path: "operating_expenses.total" },
                        ...(sch.operating_expenses?.line_items || []).map(li => ({ label: `  ${li.label}`, value: li.amount, path: "operating_expenses.line_items" })),
                        { label: t.operatingIncome, value: sch.operating_income, path: "operating_income" },
                        { label: t.interestExpense, value: sch.interest_expense, path: "interest_expense" },
                        { label: t.incomeBeforeTax, value: sch.income_before_tax, path: "income_before_tax" },
                        { label: t.incomeTaxExpense, value: sch.income_tax_expense, path: "income_tax_expense" },
                      ]},
                      { title: ss.bottomLine, color: "#a78bfa", fields: [
                        { label: t.netIncomeLabel, value: sch.net_income, path: "net_income" },
                      ]},
                    ];
                    if (docType === "balance_sheet") return [
                      { title: ss.currentAssets, color: "#34d399", fields: [
                        { label: ui.cash, value: sch.assets?.current?.cash, path: "assets.current.cash" },
                        { label: t.accountsReceivable, value: sch.assets?.current?.accounts_receivable, path: "assets.current.accounts_receivable" },
                        { label: t.inventory, value: sch.assets?.current?.inventory, path: "assets.current.inventory" },
                        { label: "Prepaid Expenses", value: sch.assets?.current?.prepaid_expenses, path: "assets.current.prepaid_expenses" },
                        { label: "Other Current", value: sch.assets?.current?.other_current, path: "assets.current.other_current" },
                        { label: t.currentAssets, value: sch.assets?.current?.total_current, path: "assets.current.total_current" },
                      ]},
                      { title: ss.nonCurrentAssets, color: "#34d399", fields: [
                        { label: "Equipment", value: sch.assets?.non_current?.equipment, path: "assets.non_current.equipment" },
                        { label: "Accumulated Depreciation", value: sch.assets?.non_current?.accumulated_depreciation, path: "assets.non_current.accumulated_depreciation" },
                        { label: "Property", value: sch.assets?.non_current?.property, path: "assets.non_current.property" },
                        { label: "Intangibles", value: sch.assets?.non_current?.intangibles, path: "assets.non_current.intangibles" },
                        { label: t.nonCurrentAssets, value: sch.assets?.non_current?.total_non_current, path: "assets.non_current.total_non_current" },
                        { label: t.totalAssetsLabel, value: sch.assets?.total_assets, path: "assets.total_assets" },
                      ]},
                      { title: ss.currentLiab, color: "#f87171", fields: [
                        { label: t.accountsPayable, value: sch.liabilities?.current?.accounts_payable, path: "liabilities.current.accounts_payable" },
                        { label: t.shortTermDebt, value: sch.liabilities?.current?.short_term_debt, path: "liabilities.current.short_term_debt" },
                        { label: "Accrued Liabilities", value: sch.liabilities?.current?.accrued_liabilities, path: "liabilities.current.accrued_liabilities" },
                        { label: t.currentLiabilities, value: sch.liabilities?.current?.total_current, path: "liabilities.current.total_current" },
                      ]},
                      { title: ss.nonCurrentLiab, color: "#f87171", fields: [
                        { label: "Long-term Debt", value: sch.liabilities?.non_current?.long_term_debt, path: "liabilities.non_current.long_term_debt" },
                        { label: "Other Non-Current", value: sch.liabilities?.non_current?.other_non_current, path: "liabilities.non_current.other_non_current" },
                        { label: t.totalLiabilitiesLabel, value: sch.liabilities?.total_liabilities, path: "liabilities.total_liabilities" },
                      ]},
                      { title: ss.equity, color: "#a78bfa", fields: [
                        { label: "Owner Capital", value: sch.equity?.owner_capital, path: "equity.owner_capital" },
                        { label: t.retainedEarnings, value: sch.equity?.retained_earnings, path: "equity.retained_earnings" },
                        { label: t.netIncomeLabel, value: sch.equity?.net_income_current_year, path: "equity.net_income_current_year" },
                        { label: "Owner Draws", value: sch.equity?.owner_draws, path: "equity.owner_draws" },
                        { label: t.commonStock, value: sch.equity?.common_stock, path: "equity.common_stock" },
                        { label: "Additional Paid-in Capital", value: sch.equity?.additional_paid_in_capital, path: "equity.additional_paid_in_capital" },
                        { label: "Owner Equity", value: sch.equity?.owner_equity, path: "equity.owner_equity" },
                        { label: t.totalEquityLabel, value: sch.equity?.total_equity, path: "equity.total_equity" },
                      ]},
                    ];
                    if (docType === "cash_flow_statement") return [
                      { title: ss.operating, color: "#34d399", fields: [
                        { label: t.netIncomeLabel, value: sch.operating_activities?.net_income, path: "operating_activities.net_income" },
                        ...(sch.operating_activities?.adjustments || []).map(li => ({ label: `  ${li.label}`, value: li.amount, path: "operating_activities.adjustments" })),
                        { label: t.cashFromOps, value: sch.operating_activities?.net_cash, path: "operating_activities.net_cash" },
                      ]},
                      { title: ss.investing, color: "#fbbf24", fields: [
                        ...(sch.investing_activities?.line_items || []).map(li => ({ label: `  ${li.label}`, value: li.amount, path: "investing_activities.line_items" })),
                        { label: "Net Cash from Investing", value: sch.investing_activities?.net_cash, path: "investing_activities.net_cash" },
                      ]},
                      { title: ss.financing, color: "#60a5fa", fields: [
                        ...(sch.financing_activities?.line_items || []).map(li => ({ label: `  ${li.label}`, value: li.amount, path: "financing_activities.line_items" })),
                        { label: "Net Cash from Financing", value: sch.financing_activities?.net_cash, path: "financing_activities.net_cash" },
                      ]},
                      { title: ss.cashSummary, color: "#a78bfa", fields: [
                        { label: t.netChange, value: sch.net_change_in_cash, path: "net_change_in_cash" },
                        { label: "Beginning Cash", value: sch.beginning_cash_balance, path: "beginning_cash_balance" },
                        { label: t.endingCash, value: sch.ending_cash_balance, path: "ending_cash_balance" },
                      ]},
                    ];
                    if (docType === "tax_summary") return [
                      { title: ss.taxSummary, color: "#a78bfa", fields: [
                        { label: "Tax Year", value: sch.tax_year, path: "tax_year" },
                        { label: "Gross Receipts", value: sch.gross_receipts, path: "gross_receipts" },
                        { label: t.costOfGoodsSold, value: sch.cost_of_goods_sold, path: "cost_of_goods_sold" },
                        { label: t.grossProfit, value: sch.gross_profit, path: "gross_profit" },
                        { label: "Total Deductions", value: sch.total_deductions, path: "total_deductions" },
                        { label: "Taxable Income", value: sch.taxable_income, path: "taxable_income" },
                        { label: "Net Profit", value: sch.net_profit, path: "net_profit" },
                        { label: "Tax Owed", value: sch.tax_owed, path: "tax_owed" },
                      ]},
                      ...(sch.schedule_items?.length ? [{ title: ss.scheduleItems, color: "#60a5fa", fields: sch.schedule_items.map(li => ({ label: li.label, value: li.amount, path: "schedule_items" })) }] : []),
                    ];
                    return [];
                  };

                  const DocCard = ({ doc, idx }) => {
                    const sch = doc.schema;
                    const docType = doc.doc_type;
                    const sections = buildSections(sch, docType);
                    return (
                      <>
                        <div className="card src-doc-card" style={isMulti ? { borderLeft: "3px solid #4f46e5" } : {}}>
                          <div className="src-doc-row">
                            <div className="src-doc-block">
                              <div className="src-doc-label">{ui.docLabel}</div>
                              <div className="src-doc-val">{doc.source_file || sch.source_file || "Uploaded document"}</div>
                            </div>
                            <div className="src-doc-block">
                              <div className="src-doc-label">{ui.typeLabel}</div>
                              <span className={`doc-type-badge doc-type-${docType}`}>{ui.docTypes[docType] || docType}</span>
                            </div>
                            <div className="src-doc-block">
                              <div className="src-doc-label">{ui.readVia}</div>
                              <div className="src-doc-val">{doc.ocr_method || apiData.ocr_method || "text extraction"}</div>
                            </div>
                            {sch.period_start && <div className="src-doc-block"><div className="src-doc-label">{ui.period}</div><div className="src-doc-val">{sch.period_start}{sch.period_end ? ` → ${sch.period_end}` : ""}</div></div>}
                            {sch.as_of_date && <div className="src-doc-block"><div className="src-doc-label">{ui.asOf}</div><div className="src-doc-val">{sch.as_of_date}</div></div>}
                            {sch.currency && <div className="src-doc-block"><div className="src-doc-label">{ui.currency}</div><div className="src-doc-val">{sch.currency}</div></div>}
                          </div>
                          {doc.confidence != null && (
                            <div className="src-confidence">
                              <span className="src-doc-label">{ui.confidence}</span>
                              <div className="confidence-bar-wrap" style={{ flex: 1 }}>
                                <div className="confidence-track">
                                  <div className="confidence-fill" style={{ width: `${Math.round(doc.confidence * 100)}%` }} />
                                </div>
                                <span className="confidence-pct">{Math.round(doc.confidence * 100)}%</span>
                              </div>
                            </div>
                          )}
                        </div>
                        {sections.map((sec, si) => {
                          const visible = sec.fields.filter(f => f.value != null);
                          return (
                            <div key={si} className="card src-section-card">
                              <div className="src-section-header" style={{ "--sec-color": sec.color }}>
                                <span className="src-section-dot" style={{ background: sec.color }} />
                                <span className="src-section-title">{sec.title}</span>
                                <span className="src-section-count">{visible.length}/{sec.fields.length} fields found</span>
                              </div>
                              <div className="src-fields">
                                {sec.fields.map((f, fi) => (
                                  <FieldRow key={fi} label={f.label} value={f.value} cited={isCited(f.path)} />
                                ))}
                              </div>
                            </div>
                          );
                        })}
                      </>
                    );
                  };

                  return (
                    <>
                      {allDocs.map((doc, idx) => <DocCard key={idx} doc={doc} idx={idx} />)}
                      {apiData.missing_fields?.length > 0 && (
                        <div className="card">
                          <div className="card-title">{ui.fieldsNotFound}</div>
                          <p className="body-text" style={{ marginBottom: 12, fontSize: 13 }}>{ui.fieldsNotFoundDesc}</p>
                          <div className="missing-fields-list">
                            {apiData.missing_fields.map((f, i) => <span key={i} className="missing-field-tag">{f}</span>)}
                          </div>
                        </div>
                      )}
                    </>
                  );
                })() : (
                  <div className="card">
                    <p className="body-text" style={{ color: "#9ca3af" }}>Upload a document to see its sources.</p>
                  </div>
                )}
              </div>
            )}

            <div className="disclaimer">{t("disclaimer")}</div>

            {/* Chat */}
            <div className="chat-box">
              <div className="chat-header">{t("chat")}</div>
              <div className="chat-messages">
                {chatMessages.length === 0 && (
                  <div className="chat-empty">{t("chatPlaceholder")}</div>
                )}
                {chatMessages.map((msg, i) => (
                  <div key={i} className={`chat-bubble-wrap ${msg.role}`}>
                    <div className={`chat-bubble ${msg.role}`}>
                      {msg.role === "user"
                        ? msg.text
                        : renderChatText(msg.text)}
                    </div>
                  </div>
                ))}
                {chatLoading && (
                  <div className="chat-bubble-wrap assistant">
                    <div className="chat-bubble assistant">
                      <span className="dot" style={{ animationDelay: "0s" }} />
                      <span className="dot" style={{ animationDelay: "0.2s" }} />
                      <span className="dot" style={{ animationDelay: "0.4s" }} />
                    </div>
                  </div>
                )}
                <div ref={chatEndRef} />
              </div>
              <div className="chat-input-row">
                <input
                  className="chat-input"
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && handleChat()}
                  placeholder={t("chatPlaceholder")}
                />
                <button className="chat-send" onClick={handleChat}>{t("send")}</button>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
