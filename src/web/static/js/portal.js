/* ==========================================================================
   VQuant XAU/USD AI Quant & Multi-MT5 Portal — Frontend Controller
   100% SQLite-backed config | Session Auth | Multi-MT5 | Realistic Backtest
   ========================================================================== */

(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  const state = {
    currentUser: null,
    activeTab: "overview",
    timeframe: "M15",
    chartData: null,
    gateways: [],
    selectedGatewayId: null,
    providers: [],
    activeProviderId: null,
    editingProviderId: null,
    editingModels: [],
    telegramChannels: [],
    lastBacktest: null,
    lastTrades: [],
    tradingFormDirty: false,
    charts: {
      price: null,
      candleSeries: null,
      volumeSeries: null,
      stSeries: null,
      ema20Series: null,
      ema50Series: null,
      btSig: null,
      btCandleSeries: null,
      btStSeries: null,
      equity: null,
      eqLine: null,
      balLine: null,
    },
  };

  function esc(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  let toastTimer = null;
  function showToast(msg, isError = false) {
    const el = $("toast");
    if (!el) return;
    el.textContent = msg;
    el.className = "toast show" + (isError ? " error" : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), 3600);
  }

  async function api(url, opts = {}) {
    const cfg = { credentials: "same-origin", ...opts };
    if (cfg.body && typeof cfg.body === "object" && !(cfg.body instanceof FormData)) {
      cfg.headers = { "Content-Type": "application/json", ...(cfg.headers || {}) };
      cfg.body = JSON.stringify(cfg.body);
    }
    const res = await fetch(url, cfg);
    if (res.status === 401) {
      window.location.href = "/login";
      throw new Error("Phiên đăng nhập đã hết hạn.");
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || data.message || `HTTP ${res.status}`);
    }
    return data;
  }

  function fmtMoney(v) {
    const n = Number(v || 0);
    return (n < 0 ? "-$" : "$") + Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function fmtSigned(v) {
    const n = Number(v || 0);
    return (n >= 0 ? "+$" : "-$") + Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  // =========================================================================
  // NAVIGATION & AUTH
  // =========================================================================
  function switchTab(tabId) {
    state.activeTab = tabId;
    $$(".nav-btn").forEach((b) => {
      const act = b.dataset.tab === tabId;
      b.classList.toggle("active", act);
      b.setAttribute("aria-selected", act ? "true" : "false");
    });
    $$(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tabId}`));

    if (tabId === "overview") {
      loadCandles();
      loadAuditLog();
      resizeChart(state.charts.price, "price-chart");
    } else if (tabId === "trading") {
      loadTradingStatus();
    } else if (tabId === "mt5") {
      loadGateways();
    } else if (tabId === "backtest") {
      loadLatestBacktest();
      setTimeout(() => {
        resizeChart(state.charts.btSig, "bt-signal-chart");
        resizeChart(state.charts.equity, "equity-chart");
      }, 60);
    } else if (tabId === "ai-lab") {
      loadProviders();
      loadBenchmark();
    } else if (tabId === "settings") {
      loadTelegramChannels();
      loadNewsKeys();
      loadCalendar();
      loadUsers();
    }
  }

  function resizeChart(chart, containerId) {
    const box = $(containerId);
    if (chart && box && box.clientWidth > 0) {
      chart.applyOptions({ width: box.clientWidth });
    }
  }

  async function initAuth() {
    try {
      const me = await api("/api/auth/me");
      state.currentUser = me.user;
      $("hdr-user").textContent = `${me.user.username} (${me.user.role})`;
      if (me.user.role !== "ADMIN") {
        $("users-admin-card").style.display = "none";
      }
    } catch {
      window.location.href = "/login";
    }
  }

  // =========================================================================
  // CHARTS (TradingView Lightweight Charts)
  // =========================================================================
  function chartOpts(containerId, height = 380) {
    const el = $(containerId);
    return {
      width: el ? el.clientWidth || 720 : 720,
      height,
      layout: { background: { color: "#020617" }, textColor: "#94A3B8", fontFamily: "Fira Code, monospace", fontSize: 11 },
      grid: { vertLines: { color: "rgba(51,65,85,0.28)" }, horzLines: { color: "rgba(51,65,85,0.28)" } },
      rightPriceScale: { borderColor: "rgba(51,65,85,0.5)" },
      timeScale: { borderColor: "rgba(51,65,85,0.5)", timeVisible: true },
      crosshair: { mode: 1 },
    };
  }

  function initPriceChart() {
    const el = $("price-chart");
    if (!el || typeof LightweightCharts === "undefined" || state.charts.price) return;
    const ch = LightweightCharts.createChart(el, chartOpts("price-chart", 380));
    state.charts.price = ch;
    state.charts.candleSeries = ch.addCandlestickSeries({
      upColor: "#26A69A", downColor: "#EF5350", borderVisible: false, wickUpColor: "#26A69A", wickDownColor: "#EF5350",
    });
    state.charts.volumeSeries = ch.addHistogramSeries({
      priceFormat: { type: "volume" }, priceScaleId: "",
    });
    state.charts.volumeSeries.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    state.charts.stSeries = ch.addLineSeries({ lineWidth: 2, priceLineVisible: false, lastValueVisible: true });
    state.charts.ema20Series = ch.addLineSeries({ color: "#38BDF8", lineWidth: 1, priceLineVisible: false });
    state.charts.ema50Series = ch.addLineSeries({ color: "#F59E0B", lineWidth: 1, priceLineVisible: false });
  }

  function applyPriceChartOverlays() {
    const d = state.chartData;
    if (!d || !state.charts.candleSeries) return;
    state.charts.candleSeries.setData(d.candles || []);
    state.charts.volumeSeries.setData(d.volume || []);
    state.charts.stSeries.setData($("ov-st").checked ? (d.supertrend || []) : []);
    state.charts.ema20Series.setData($("ov-ema").checked ? (d.ema20 || []) : []);
    state.charts.ema50Series.setData($("ov-ema").checked ? (d.ema50 || []) : []);
    state.charts.candleSeries.setMarkers($("ov-markers").checked ? (d.markers || []) : []);
    state.charts.price.timeScale().fitContent();
  }

  async function loadCandles() {
    initPriceChart();
    try {
      const data = await api(`/api/candles?timeframe=${state.timeframe}&limit=220`);
      state.chartData = data;
      applyPriceChartOverlays();
      const s = data.summary || {};
      $("chart-footer-stats").innerHTML =
        `<span>Range (${state.timeframe}): <strong>$${Number(s.period_low || 0).toFixed(2)} – $${Number(s.period_high || 0).toFixed(2)}</strong> (${s.change_pct >= 0 ? "+" : ""}${s.change_pct || 0}%)</span>` +
        `<span>SuperTrend: <strong class="${s.last_st_direction === "BULLISH" ? "text-accent" : "text-danger"}">${s.last_st_direction || "--"}</strong> (${s.signal_count || 0} flips)</span>`;
    } catch (e) {
      showToast("Lỗi tải nến XAU/USD: " + e.message, true);
    }
  }

  // =========================================================================
  // TELEMETRY & OVERVIEW
  // =========================================================================
  async function loadTelemetry() {
    try {
      const t = await api("/api/telemetry");
      const priceStr = "$" + Number(t.price || 0).toFixed(2);
      $("hdr-price").textContent = priceStr;
      $("hdr-spread").textContent = `Spread ${Number(t.spread_points || 0).toFixed(1)} pts`;
      $("kpi-price").textContent = priceStr;
      $("kpi-price-sub").textContent = `Ask $${Number(t.ask || 0).toFixed(2)} | ${t.quote_source || "CACHE"}`;

      const isMt5 = String(t.mt5_status || "").startsWith("MT5");
      $("hdr-mt5").className = "pill " + (isMt5 ? "pill-green" : "pill-blue");
      $("hdr-mt5").innerHTML = `<span class="dot"></span>${esc(isMt5 ? t.mt5_status : "CSV CACHE")}`;

      const st = t.supertrend || {};
      const stBull = st.direction === "BULLISH";
      $("hdr-st").className = "pill " + (stBull ? "pill-green" : "pill-red");
      $("hdr-st").innerHTML = `<span class="dot"></span>ST: ${esc(st.direction || "--")}`;
      $("kpi-st").textContent = st.direction || "--";
      $("kpi-st").className = "kpi-value " + (stBull ? "text-accent" : "text-danger");
      $("kpi-st-sub").textContent = `Line: $${Number(st.value || 0).toFixed(2)} (${st.signal || "HOLD"})`;

      const ai = t.ai_prediction || {};
      const sig = ai.signal || "NEUTRAL";
      const sigCls = sig.includes("BUY") ? "pill-green" : sig.includes("SELL") ? "pill-red" : "";
      $("hdr-signal").className = "pill " + sigCls;
      $("hdr-signal").innerHTML = `<span class="dot"></span>${esc(sig)}`;
      $("kpi-signal").textContent = sig;
      $("kpi-signal").className = "kpi-value " + (sig.includes("BUY") ? "text-accent" : sig.includes("SELL") ? "text-danger" : "");
      $("kpi-conf").textContent = `Confidence: ${ai.confidence_pct || 0}%`;

      $("p-buy").textContent = `${ai.prob_buy_pct || 0}%`;
      $("p-hold").textContent = `${ai.prob_hold_pct || 0}%`;
      $("p-sell").textContent = `${ai.prob_sell_pct || 0}%`;
      $("bar-buy").style.width = `${ai.prob_buy_pct || 0}%`;
      $("bar-hold").style.width = `${ai.prob_hold_pct || 0}%`;
      $("bar-sell").style.width = `${ai.prob_sell_pct || 0}%`;
      $("ai-reason").textContent = ai.reason || "Chờ dữ liệu phân tích...";
      $("ind-rsi").textContent = `${Number(ai.rsi || 50).toFixed(1)} / ${(Number(ai.ema_spread_pct || 0) * 100).toFixed(2)}%`;
      $("ind-macd").textContent = `${Number(ai.macd_diff || 0).toFixed(3)} / ${(Number(ai.atr_norm || 0) * 100).toFixed(2)}%`;

      const acc = t.account_summary || {};
      $("kpi-equity").textContent = fmtMoney(acc.equity);
      $("kpi-pnl").textContent = `Float: ${fmtSigned(acc.floating_pnl)} | Margin: ${fmtMoney(acc.margin_used)}`;

      const prov = t.ai_provider || {};
      $("sb-ai-provider").textContent = prov.name || "Local Quant";
      const rc = t.risk_config || {};
      $("sb-autotrade").textContent = rc.enabled ? "ACTIVE" : "PAUSED";
      $("sb-autotrade").className = "mono " + (rc.enabled ? "text-accent" : "text-warning");

      if (t.llm_analysis) renderLlmAnalysis(t.llm_analysis);
    } catch (e) {
      console.warn("Telemetry error:", e.message);
    }
  }

  function renderLlmAnalysis(a) {
    if (!a) return;
    const bias = String(a.direction || a.bias || a.verdict || "NEUTRAL").toUpperCase();
    const confPct = Math.round((Number(a.confidence || 0.5)) * 100);
    const summaryText = a.summary_vi || a.summary || a.analysis || "Chưa có nhận định.";
    const sup = a.support ?? a.key_support;
    const res = a.resistance ?? a.key_resistance;
    const provLabel = `${a.provider || "Local Quant"} (${a.model || "quant"})`;

    $("kpi-llm-verdict").textContent = bias;
    $("kpi-llm-verdict").className = "kpi-value " + (bias === "BUY" ? "text-accent" : bias === "SELL" ? "text-danger" : "text-info");
    $("kpi-llm-sub").textContent = provLabel;
    $("ov-llm-provider").textContent = provLabel;
    $("ov-llm-time").textContent = a.timestamp || "--";
    $("ov-llm-summary").textContent = summaryText;
    $("ov-llm-levels").textContent = `Support: $${sup || "--"} | Resistance: $${res || "--"}${a.risk_note ? " · " + a.risk_note : ""}`;

    $("llm-live-badge").textContent = provLabel;
    $("llm-live-badge").className = "pill " + (a.used_external_llm ? "pill-green" : "pill-blue");
    $("llm-out-verdict").textContent = `${bias} (${confPct}%)`;
    $("llm-out-verdict").className = "mono " + (bias === "BUY" ? "text-accent" : bias === "SELL" ? "text-danger" : "text-info");
    $("llm-out-meta").textContent = `${a.latency_ms ? a.latency_ms + "ms | " : ""}${a.timestamp || ""}`;

    const warnEl = $("llm-out-warning");
    if (warnEl) {
      if (a.fallback_notice) {
        warnEl.className = "test-result-banner err";
        warnEl.textContent = a.fallback_notice + " (Đã tự động chuyển sang Local Quant để đảm bảo không gián đoạn)";
      } else {
        warnEl.className = "test-result-banner";
        warnEl.textContent = "";
      }
    }

    $("llm-out-summary").textContent = summaryText;
    const bullets = Array.isArray(a.key_factors) ? a.key_factors : [];
    $("llm-out-bullets").innerHTML = bullets.map((b) => `<li>${esc(b)}</li>`).join("");
    if ($("llm-out-risk")) {
      $("llm-out-risk").textContent = a.risk_note ? `Quản trị rủi ro: ${a.risk_note}` : "";
    }
    $("llm-out-sup").textContent = sup ? `$${Number(sup).toFixed(2)}` : "--";
    $("llm-out-res").textContent = res ? `$${Number(res).toFixed(2)}` : "--";
  }

  function renderChatHistory(items) {
    const box = $("llm-chat-feed");
    if (!box) return;
    if (!items || !items.length) {
      box.innerHTML = "";
      return;
    }
    box.innerHTML = items.slice().reverse().map((c) => `
      <div class="feed-item">
        <div class="feed-meta">
          <strong style="color:var(--color-foreground);">Bạn: ${esc(c.question)}</strong>
          <span class="mono">${esc(c.time)}</span>
        </div>
        <div style="font-size:12.5px;color:#E2E8F0;white-space:pre-line;margin-top:4px;">
          <span class="pill ${c.direction === "BUY" ? "pill-green" : c.direction === "SELL" ? "pill-red" : "pill-blue"}" style="margin-right:6px;">${esc(c.direction)}</span>
          ${esc(c.answer)}
        </div>
        <div class="mono muted" style="font-size:11px;margin-top:5px;">
          ${esc(c.provider)} / ${esc(c.model)} (${c.latency_ms || 0}ms) · S: $${c.support || "--"} · R: $${c.resistance || "--"}
          ${c.fallback_notice ? `<span class="text-danger"> · ${esc(c.fallback_notice)}</span>` : ""}
        </div>
      </div>`).join("");
  }

  async function loadAuditLog() {
    try {
      const data = await api("/api/audit-log?limit=20");
      const rows = data.items || [];
      $("audit-tbody").innerHTML = rows.length
        ? rows.map((r) => `
          <tr>
            <td class="mono">${esc(r.Timestamp)}</td>
            <td class="mono">$${esc(r.Close_Price)}</td>
            <td class="mono muted">${esc(r.Prev_Signal)}</td>
            <td class="mono ${String(r.New_Signal).includes("BUY") ? "text-accent" : String(r.New_Signal).includes("SELL") ? "text-danger" : ""}">${esc(r.New_Signal)}</td>
            <td class="mono">${(Number(r.Confidence || 0) * 100).toFixed(1)}%</td>
            <td class="mono">${esc(r.RSI_14)}</td>
            <td>${esc(r.Reason)}</td>
          </tr>`).join("")
        : `<tr><td colspan="7" class="muted">Chưa có bản ghi tín hiệu.</td></tr>`;
    } catch {}
  }

  // =========================================================================
  // TAB 2: AI TRADE DESK
  // =========================================================================
  function populateGatewayDropdowns() {
    const gws = state.gateways || [];
    const optsHtml = gws.map((g) => `<option value="${esc(g.id)}">${esc(g.name)} (${esc(g.bridge_state)})</option>`).join("");

    const rcGw = $("rc-gateway");
    if (rcGw) {
      const cur = rcGw.value || "ALL_ACTIVE";
      rcGw.innerHTML = `<option value="ALL_ACTIVE">ALL_ACTIVE (Tất cả MT5 đang bật)</option>` + optsHtml;
      rcGw.value = cur;
    }

    const manGw = $("manual-target-gw");
    if (manGw) {
      const saved = localStorage.getItem("vquant_manual_gw");
      const cur = saved || manGw.value || "PAPER";
      manGw.innerHTML = `<option value="PAPER">Paper Broker (SQLite)</option><option value="ALL_ACTIVE">Tất cả MT5 Gateways Active</option>` + optsHtml;
      if ([...manGw.options].some((o) => o.value === cur)) {
        manGw.value = cur;
      } else {
        manGw.value = "PAPER";
      }
      if (!manGw.dataset.persistBound) {
        manGw.dataset.persistBound = "1";
        manGw.addEventListener("change", () => {
          localStorage.setItem("vquant_manual_gw", manGw.value);
        });
      }
    }

    const btSrc = $("bt-source");
    if (btSrc) {
      const cur = btSrc.value || "local";
      btSrc.innerHTML =
        `<option value="local">Local XAUUSD CSV Cache</option><option value="mt5:primary">Primary MT5 Gateway (Live)</option>` +
        gws.map((g) => `<option value="mt5:${esc(g.id)}">MT5: ${esc(g.name)}</option>`).join("");
      btSrc.value = cur;
    }
  }

  function renderTradingStatus(s, forceSyncForm = false) {
    const acc = s.account || {};
    const cfg = s.config || {};
    $("tr-balance").textContent = fmtMoney(acc.balance);
    $("tr-realized").textContent = `Realized: ${fmtSigned(acc.realized_pnl)}`;
    $("tr-equity").textContent = fmtMoney(acc.equity);
    $("tr-floating").textContent = `Floating: ${fmtSigned(acc.floating_pnl)}`;
    $("tr-margin").textContent = fmtMoney(acc.margin_used);
    $("tr-free-margin").textContent = `Free: ${fmtMoney(acc.free_margin)}`;
    $("tr-open-cnt").textContent = acc.open_positions_count || 0;
    $("tr-open-lots").textContent = `Total: ${Number(acc.total_open_lots || 0).toFixed(2)} lot`;
    $("tr-winrate").textContent = `${Number(acc.win_rate_pct || 0).toFixed(1)}%`;
    $("tr-dd").textContent = `DD: ${Number(acc.drawdown_pct || 0).toFixed(2)}%`;

    $("toggle-autotrade").checked = Boolean(cfg.enabled);
    $("tr-mode-badge").textContent = cfg.execution_mode === "MT5_GATEWAY" ? `MT5: ${cfg.target_gateway_id}` : cfg.execution_mode;
    $("tr-mode-badge").className = "pill " + (cfg.execution_mode === "MT5_GATEWAY" ? "pill-green" : "pill-blue");

    const rt = s.engine_runtime || {};
    if ($("tr-runtime-sub")) {
      $("tr-runtime-sub").textContent = cfg.enabled
        ? `ĐANG CHẠY TỰ ĐỘNG mỗi 15s · Chu kỳ #${rt.cycle_count || 0} (${rt.last_cycle_at || "--"}) · Chiến lược: ${cfg.signal_strategy || "supertrend_ai"} (${cfg.signal_timeframe || "M15"})`
        : `Đang tạm dừng · Nhấn "Run AI Step" để test chạy 1 chu kỳ ngay hoặc bật công tắc để chạy tự động`;
    }
    if ($("tr-signal-banner")) {
      const ld = s.last_decision || {};
      $("tr-signal-banner").innerHTML = `<strong>[${esc(ld.action || "IDLE")}]</strong> ${esc(rt.last_signal_summary || ld.reason || "Sẵn sàng")}`;
    }

    if (forceSyncForm || !state.tradingFormDirty) {
      $("rc-strategy").value = cfg.signal_strategy || "supertrend_ai";
      $("rc-signal-tf").value = cfg.signal_timeframe || "M15";
      $("rc-exec").value = cfg.execution_mode || "PAPER";
      $("rc-gateway").value = cfg.target_gateway_id || "ALL_ACTIVE";
      $("rc-mode").value = cfg.trading_mode || "BOTH";
      $("rc-lot").value = cfg.base_lot ?? 0.02;
      $("rc-lev").value = cfg.leverage ?? 500;
      $("rc-conf").value = cfg.min_confidence ?? 0.50;
      $("rc-tp").value = cfg.take_profit_points ?? 800;
      $("rc-sl").value = cfg.stop_loss_points ?? 1200;
      $("rc-max-pos").value = cfg.max_open_positions ?? 6;
      $("rc-dd").value = cfg.max_drawdown_pct ?? 20;
      $("rc-auto-flip").checked = cfg.auto_flip_on_reverse !== false;
      $("rc-use-llm").checked = Boolean(cfg.use_llm_confirmation);
      $("rc-dca").checked = Boolean(cfg.enable_grid_dca);
      $("rc-news").checked = Boolean(cfg.respect_news_shield);
    }

    const openPos = s.open_positions || [];
    $("open-pos-tbody").innerHTML = openPos.length
      ? openPos.map((p) => `
        <tr>
          <td class="mono">#${p.ticket}</td>
          <td>${esc(p.gateway_name || "Paper")}</td>
          <td class="mono ${p.side === "BUY" ? "text-accent" : "text-danger"}">${esc(p.side)}</td>
          <td class="mono">${Number(p.lot).toFixed(2)}</td>
          <td class="mono">$${Number(p.open_price).toFixed(2)}</td>
          <td class="mono">${p.tp_price ? "$" + p.tp_price : "--"} / ${p.sl_price ? "$" + p.sl_price : "--"}</td>
          <td class="mono ${p.floating_pnl >= 0 ? "text-accent" : "text-danger"}">${fmtSigned(p.floating_pnl)}</td>
          <td>${esc(p.comment)}</td>
          <td><button class="btn btn-danger btn-sm" onclick="window._closePos(${p.ticket})">Close</button></td>
        </tr>`).join("")
      : `<tr><td colspan="9" class="muted">Không có lệnh đang mở.</td></tr>`;

    const closed = s.closed_trades || [];
    $("closed-pos-tbody").innerHTML = closed.length
      ? closed.map((c) => `
        <tr>
          <td class="mono">#${c.ticket}</td>
          <td class="mono ${c.type === "BUY" ? "text-accent" : "text-danger"}">${esc(c.type)}</td>
          <td class="mono">${Number(c.lot).toFixed(2)}</td>
          <td class="mono">$${Number(c.open_price).toFixed(2)}</td>
          <td class="mono">$${Number(c.close_price).toFixed(2)}</td>
          <td class="mono ${c.pnl >= 0 ? "text-accent" : "text-danger"}">${fmtSigned(c.pnl)}</td>
          <td>${esc(c.reason)}</td>
          <td class="mono muted">${esc(c.close_time)}</td>
        </tr>`).join("")
      : `<tr><td colspan="8" class="muted">Chưa có lệnh đóng.</td></tr>`;

    const logs = s.decision_log || [];
    $("decision-feed").innerHTML = logs.length
      ? logs.map((d) => `<div class="feed-item"><div class="feed-meta"><strong class="mono text-info">${esc(d.action)}</strong><span class="mono">${esc(d.time)}</span></div><div style="font-size:12px;">${esc(d.reason)}</div></div>`).join("")
      : `<div class="muted" style="font-size:12px;">Chưa có nhật ký quyết định.</div>`;
  }

  async function loadTradingStatus() {
    try {
      renderTradingStatus(await api("/api/trading/status"));
    } catch (e) {
      showToast(e.message, true);
    }
  }

  window._closePos = async (ticket) => {
    try {
      const res = await api(`/api/trading/close/${ticket}`, { method: "POST" });
      renderTradingStatus(res.status);
      showToast(`Đã đóng lệnh #${ticket}`);
    } catch (e) {
      showToast(e.message, true);
    }
  };

  // =========================================================================
  // TAB 3: MULTI-MT5 GATEWAYS
  // =========================================================================
  async function loadGateways() {
    try {
      const data = await api("/api/mt5/gateways");
      state.gateways = data.gateways || [];
      renderGateways();
      populateGatewayDropdowns();
    } catch (e) {
      showToast("Lỗi tải MT5 Gateways: " + e.message, true);
    }
  }

  function renderGateways() {
    const grid = $("mt5-gateway-grid");
    if (!state.gateways.length) {
      grid.innerHTML = `<div class="muted">Chưa có MT5 Gateway nào. Nhấn "+ Thêm MT5 Nội bộ (Local)" hoặc "+ Thêm HTTP Bridge".</div>`;
      return;
    }
    grid.innerHTML = state.gateways.map((g) => {
      const isLocal = g.gateway_type === "LOCAL_MT5";
      const isOk = String(g.bridge_state || "").toLowerCase().includes("connect") && !g.last_error;
      const badgeCls = isOk ? "pill-green" : g.last_error ? "pill-red" : "pill-amber";
      const endpointLabel = isLocal ? (g.terminal_path || "local://mt5 (Internal API)") : g.base_url;
      return `
        <div class="gateway-card ${g.is_primary ? "is-primary" : ""}">
          <div class="gateway-card-head">
            <div>
              <div style="font-weight:700;font-size:14px;display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                <span>${esc(g.name)}</span>
                <span class="pill ${isLocal ? "pill-blue" : "pill-amber"}">${isLocal ? "LOCAL API" : "HTTP BRIDGE"}</span>
                ${g.is_primary ? '<span class="pill pill-green">PRIMARY</span>' : ""}
              </div>
              <div class="mono muted" style="font-size:11.5px;word-break:break-all;margin-top:3px;">${esc(endpointLabel)}</div>
            </div>
            <span class="pill ${badgeCls}"><span class="dot"></span>${esc(g.bridge_state || "Idle")}</span>
          </div>
          <div class="gateway-kv mono">
            <div><span class="muted">Symbol:</span> <strong>${esc(g.default_symbol)}</strong></div>
            <div><span class="muted">Mode:</span> ${isLocal ? "Internal MT5" : esc(g.auth_mode)}</div>
            <div><span class="muted">Login:</span> ${esc(g.account_login || g.username || "--")}</div>
            <div><span class="muted">Server:</span> ${esc(g.account_server || g.mt5_server || "--")}</div>
            <div><span class="muted">Balance:</span> <strong class="text-accent">${g.last_balance != null ? fmtMoney(g.last_balance) : "--"}</strong></div>
            <div><span class="muted">Equity:</span> <strong>${g.last_equity != null ? fmtMoney(g.last_equity) : "--"}</strong></div>
          </div>
          ${g.last_error ? `<div style="font-size:11.5px;color:#FCA5A5;">${esc(g.last_error)}</div>` : ""}
          <div class="gateway-actions">
            <button class="btn btn-primary btn-sm" onclick="window._mt5Test('${esc(g.id)}')">Test</button>
            <button class="btn btn-sm" onclick="window._mt5Edit('${esc(g.id)}')">Sửa</button>
            <button class="btn btn-sm" onclick="window._mt5Inspect('${esc(g.id)}')">Accounts / Positions</button>
            ${!g.is_primary ? `<button class="btn btn-sm" onclick="window._mt5Primary('${esc(g.id)}')">Set Primary</button>` : ""}
            <button class="btn btn-sm" onclick="window._mt5Reconnect('${esc(g.id)}')">Reconnect</button>
          </div>
        </div>`;
    }).join("");
  }

  function syncMt5TypeFields() {
    const isLocal = $("mt5-type").value === "LOCAL_MT5";
    $("mt5-local-fields").style.display = isLocal ? "block" : "none";
    $("mt5-http-fields").style.display = isLocal ? "none" : "block";
    $("mt5-url").required = !isLocal;
    $("mt5-user-label").textContent = isLocal ? "MT5 Login ID (tùy chọn)" : "Username";
  }

  function resetMt5Form(defaultType = "LOCAL_MT5") {
    state.selectedGatewayId = null;
    $("mt5-id").value = "";
    $("mt5-type").value = defaultType;
    $("mt5-form-title").textContent = defaultType === "LOCAL_MT5" ? "Thêm MT5 Nội bộ (Local API)" : "Thêm MT5 HTTP Bridge";
    $("btn-mt5-delete").style.display = "none";
    $("mt5-name").value = defaultType === "LOCAL_MT5" ? "MT5 Nội bộ (Local Terminal)" : "";
    $("mt5-url").value = "";
    $("mt5-terminal-path").value = "C:\\Program Files\\MetaTrader 5\\terminal64.exe";
    $("mt5-server").value = "";
    $("mt5-symbol").value = "XAUUSD";
    $("mt5-auth-mode").value = "ACCOUNT";
    $("mt5-username").value = "";
    $("mt5-password").value = "";
    $("mt5-apikey").value = "";
    $("mt5-pw-hint").textContent = "";
    $("mt5-ak-hint").textContent = "";
    $("mt5-active").checked = true;
    $("mt5-primary").checked = false;
    $("mt5-test-banner").className = "test-result-banner";
    syncMt5TypeFields();
  }

  window._mt5Edit = (id) => {
    const g = state.gateways.find((x) => x.id === id);
    if (!g) return;
    state.selectedGatewayId = id;
    $("mt5-id").value = g.id;
    $("mt5-type").value = g.gateway_type || "HTTP_BRIDGE";
    $("mt5-form-title").textContent = `Chỉnh sửa: ${g.name}`;
    $("btn-mt5-delete").style.display = "inline-flex";
    $("mt5-name").value = g.name;
    $("mt5-url").value = g.gateway_type === "LOCAL_MT5" ? "" : (g.base_url || "");
    $("mt5-terminal-path").value = g.terminal_path || "C:\\Program Files\\MetaTrader 5\\terminal64.exe";
    $("mt5-server").value = g.mt5_server || "";
    $("mt5-symbol").value = g.default_symbol || "XAUUSD";
    $("mt5-auth-mode").value = g.auth_mode === "API_KEY" ? "API_KEY" : "ACCOUNT";
    $("mt5-username").value = g.username || "";
    $("mt5-password").value = "";
    $("mt5-apikey").value = "";
    $("mt5-pw-hint").textContent = g.has_password ? "(đã lưu mật khẩu)" : "(chưa có)";
    $("mt5-ak-hint").textContent = g.has_api_key ? `(${g.api_key_masked})` : "(chưa có)";
    $("mt5-active").checked = Boolean(g.is_active);
    $("mt5-primary").checked = Boolean(g.is_primary);
    $("mt5-test-banner").className = "test-result-banner";
    syncMt5TypeFields();
  };

  window._mt5Test = async (id) => {
    showToast("Đang test kết nối MT5 Bridge...");
    try {
      const data = await api(`/api/mt5/gateways/${id}/test`, { method: "POST" });
      state.gateways = data.gateways || [];
      renderGateways();
      populateGatewayDropdowns();
      const r = data.result || {};
      const banner = $("mt5-test-banner");
      banner.className = "test-result-banner " + (r.ok ? "ok" : "err");
      banner.textContent = r.message || (r.ok ? "Kết nối thành công!" : "Kết nối thất bại.");
      showToast(r.message || "Hoàn tất kiểm tra MT5", !r.ok);
    } catch (e) {
      showToast(e.message, true);
    }
  };

  window._mt5Primary = async (id) => {
    try {
      const data = await api(`/api/mt5/gateways/${id}/primary`, { method: "POST" });
      state.gateways = data.gateways || [];
      renderGateways();
      populateGatewayDropdowns();
      showToast("Đã đặt làm Primary MT5 Data Feed.");
    } catch (e) {
      showToast(e.message, true);
    }
  };

  window._mt5Reconnect = async (id) => {
    try {
      const data = await api(`/api/mt5/gateways/${id}/reconnect`, { method: "POST" });
      state.gateways = data.gateways || [];
      renderGateways();
      showToast("Đã gửi lệnh Reconnect tới MT5 Bridge.");
    } catch (e) {
      showToast(e.message, true);
    }
  };

  window._mt5Inspect = async (id) => {
    const g = state.gateways.find((x) => x.id === id);
    $("mt5-inspect-title").textContent = `MT5 Live: ${g ? g.name : id}`;
    $("mt5-accounts-box").innerHTML = `<span class="muted">Đang tải tài khoản &amp; lệnh...</span>`;
    try {
      const [accRes, posRes] = await Promise.allSettled([
        api(`/api/mt5/gateways/${id}/accounts`),
        api(`/api/mt5/gateways/${id}/positions`),
      ]);
      if (accRes.status === "fulfilled" && Array.isArray(accRes.value.accounts)) {
        const accs = accRes.value.accounts;
        $("mt5-accounts-box").innerHTML = accs.length
          ? `<div class="provider-list">${accs.map((a) => `
              <div class="provider-row ${a.isActive ? "is-active" : ""}">
                <div>
                  <strong class="mono">${esc(a.login || a.name || a.id)}</strong>
                  <div class="muted" style="font-size:11.5px;">${esc(a.server || "")}</div>
                </div>
                ${a.isActive ? `<span class="pill pill-green">ACTIVE</span>` : `<button class="btn btn-sm" onclick="window._mt5ActivateAcc('${esc(id)}','${esc(a.id)}')">Activate</button>`}
              </div>`).join("")}</div>`
          : `<p class="muted" style="font-size:12px;">Gateway trả về 0 tài khoản phụ.</p>`;
      } else {
        $("mt5-accounts-box").innerHTML = `<div style="font-size:12px;color:#FCA5A5;">Không lấy được danh sách tài khoản (hãy nhập đúng Username/Password hoặc API Key trước).</div>`;
      }

      const positions = posRes.status === "fulfilled" ? (posRes.value.positions || []) : [];
      $("mt5-pos-tbody").innerHTML = positions.length
        ? positions.map((p) => `
          <tr>
            <td class="mono">#${esc(p.ticket)}</td>
            <td class="mono">${esc(p.side || p.type)}</td>
            <td class="mono">${esc(p.volume)}</td>
            <td class="mono">$${esc(p.priceOpen || p.openPrice)}</td>
            <td class="mono">${esc(p.stopLoss || "--")} / ${esc(p.takeProfit || "--")}</td>
            <td class="mono ${Number(p.profit || 0) >= 0 ? "text-accent" : "text-danger"}">${fmtSigned(p.profit || 0)}</td>
          </tr>`).join("")
        : `<tr><td colspan="6" class="muted">Không có lệnh XAUUSD đang mở trên MT5 Gateway này.</td></tr>`;
    } catch (e) {
      showToast(e.message, true);
    }
  };

  window._mt5ActivateAcc = async (gwId, accId) => {
    try {
      const data = await api(`/api/mt5/gateways/${gwId}/accounts/${accId}/activate`, { method: "POST" });
      state.gateways = data.gateways || [];
      renderGateways();
      window._mt5Inspect(gwId);
      showToast("Đã chuyển tài khoản MT5 active.");
    } catch (e) {
      showToast(e.message, true);
    }
  };

  // =========================================================================
  // TAB 4: REALISTIC BACKTEST LAB
  // =========================================================================
  function getBacktestPayload() {
    const lotMode = $("bt-lot-mode").value;
    const lotVal = Number($("bt-lot").value || 0.05);
    return {
      strategy: $("bt-strategy").value,
      timeframe: $("bt-tf").value,
      data_source: $("bt-source").value,
      initial_balance: Number($("bt-balance").value || 10000),
      leverage: Number($("bt-lev").value || 500),
      lot_mode: lotMode,
      fixed_lot: lotMode === "FIXED_LOT" ? lotVal : 0.05,
      risk_pct: lotMode === "RISK_PCT" ? lotVal : 1.0,
      risk_usd: lotMode === "RISK_USD" ? lotVal : 100.0,
      session_filter: $("bt-session").value,
      tp_points: Number($("bt-tp").value || 0),
      sl_points: Number($("bt-sl").value || 0),
      spread_points: Number($("bt-spread").value || 18),
      commission_per_lot: Number($("bt-comm").value || 7),
      simulate_swap: $("bt-swap").checked,
      move_sl_to_be: $("bt-be").checked,
      trailing_atr_mult: Number($("bt-trail").value || 0),
      supertrend_period: Number($("bt-st-period").value || 10),
      supertrend_multiplier: Number($("bt-st-mult").value || 3.0),
      max_bars: Number($("bt-bars").value || 1500),
      out_of_sample_only: $("bt-oos").checked,
    };
  }

  function renderBacktestResult(res) {
    if (!res) return;
    state.lastBacktest = res;
    state.lastTrades = res.recent_trades || [];
    const m = res.metrics || {};

    const ret = Number(m.return_pct ?? m.total_return_pct ?? 0);
    $("bt-ret").textContent = `${ret >= 0 ? "+" : ""}${ret.toFixed(2)}%`;
    $("bt-ret").className = "kpi-value " + (ret >= 0 ? "text-accent" : "text-danger");
    $("bt-net").textContent = `Net: ${fmtSigned(m.net_profit)} (${m.stopped_out ? "STOPPED OUT!" : "1:" + (m.leverage || 500)})`;

    $("bt-sharpe").textContent = Number(m.sharpe_ratio || 0).toFixed(2);
    $("bt-pf").textContent = `PF: ${Number(m.profit_factor || 0).toFixed(2)}`;
    $("bt-dd").textContent = `${Number(m.max_drawdown_pct || 0).toFixed(2)}%`;
    $("bt-margin").textContent = `Peak Margin: ${fmtMoney(m.peak_margin_usd || 0)}`;
    $("bt-trades").textContent = m.total_trades || 0;
    $("bt-winrate").textContent = `Win: ${Number(m.win_rate_pct || 0).toFixed(1)}%`;

    const totalCost = Number(m.total_commission_usd || 0) - Number(m.total_swap_usd || 0);
    $("bt-costs").textContent = fmtMoney(totalCost);
    $("bt-source-used").textContent = `${m.data_source_used || "Local"} | ${m.session_filter || "ALL"}`;
    $("bt-signal-badge").textContent = `${res.total_signals || 0} BUY/SELL signals`;

    // Monthly Breakdown Table
    const months = res.monthly_stats || [];
    $("bt-monthly-tbody").innerHTML = months.length
      ? months.map((x) => `
        <tr>
          <td class="mono"><strong>${esc(x.month)}</strong></td>
          <td class="mono">${x.trades} (${x.wins}W/${x.losses}L)</td>
          <td class="mono">${x.win_rate_pct}%</td>
          <td class="mono">${fmtSigned(x.gross_pnl)}</td>
          <td class="mono text-warning">${fmtMoney(x.fees_usd)}</td>
          <td class="mono ${x.net_pnl >= 0 ? "text-accent" : "text-danger"}">${fmtSigned(x.net_pnl)}</td>
          <td class="mono ${x.return_pct >= 0 ? "text-accent" : "text-danger"}">${x.return_pct >= 0 ? "+" : ""}${x.return_pct}%</td>
        </tr>`).join("")
      : `<tr><td colspan="7" class="muted">Không có dữ liệu giao dịch theo tháng.</td></tr>`;

    // Signal Chart
    if (typeof LightweightCharts !== "undefined") {
      if (!state.charts.btSig) {
        const ch = LightweightCharts.createChart($("bt-signal-chart"), chartOpts("bt-signal-chart", 380));
        state.charts.btSig = ch;
        state.charts.btCandleSeries = ch.addCandlestickSeries({
          upColor: "#26A69A", downColor: "#EF5350", borderVisible: false, wickUpColor: "#26A69A", wickDownColor: "#EF5350",
        });
        state.charts.btStSeries = ch.addLineSeries({ lineWidth: 2, priceLineVisible: false });
      }
      state.charts.btCandleSeries.setData(res.chart_candles || []);
      state.charts.btStSeries.setData(res.supertrend_line || []);
      state.charts.btCandleSeries.setMarkers(res.trade_markers || []);
      state.charts.btSig.timeScale().fitContent();

      if (!state.charts.equity) {
        const eq = LightweightCharts.createChart($("equity-chart"), chartOpts("equity-chart", 310));
        state.charts.equity = eq;
        state.charts.eqLine = eq.addAreaSeries({
          lineColor: "#22C55E", topColor: "rgba(34,197,94,0.28)", bottomColor: "rgba(34,197,94,0.02)", lineWidth: 2,
        });
        state.charts.balLine = eq.addLineSeries({ color: "#38BDF8", lineWidth: 1.5, lineStyle: 2 });
      }
      const seen = new Set();
      const eqPts = [];
      const balPts = [];
      for (const pt of (res.equity_curve || [])) {
        const t = Math.floor(new Date(pt.time.replace(" ", "T") + "Z").getTime() / 1000);
        if (!Number.isFinite(t) || seen.has(t)) continue;
        seen.add(t);
        eqPts.push({ time: t, value: pt.equity });
        balPts.push({ time: t, value: pt.balance });
      }
      state.charts.eqLine.setData(eqPts);
      state.charts.balLine.setData(balPts);
      state.charts.equity.timeScale().fitContent();
    }

    renderTradeLedger();
  }

  function renderTradeLedger() {
    const f = $("bt-filter-side").value;
    const rows = (state.lastTrades || []).filter((t) => f === "ALL" || t.type === f);
    $("bt-ledger-count").textContent = `${rows.length} trades`;
    $("bt-trades-tbody").innerHTML = rows.length
      ? rows.map((t) => `
        <tr>
          <td class="mono">#${t.ticket}</td>
          <td class="mono ${t.type === "BUY" ? "text-accent" : "text-danger"}">${esc(t.type)}</td>
          <td class="mono">${Number(t.lot).toFixed(2)}</td>
          <td class="mono">$${Number(t.open_price).toFixed(2)}</td>
          <td class="mono">$${Number(t.close_price).toFixed(2)}</td>
          <td class="mono text-warning">${fmtMoney(t.commission || 0)} / ${fmtSigned(t.swap || 0)}</td>
          <td class="mono ${t.pnl >= 0 ? "text-accent" : "text-danger"}">${fmtSigned(t.pnl)}</td>
          <td>${esc(t.reason)}</td>
          <td class="mono muted">${esc(t.close_time)}</td>
        </tr>`).join("")
      : `<tr><td colspan="9" class="muted">Không có giao dịch khớp bộ lọc.</td></tr>`;
  }

  async function loadLatestBacktest() {
    try {
      const data = await api("/api/backtest/latest");
      if (data.latest_run) renderBacktestResult(data.latest_run);
    } catch {}
  }

  // =========================================================================
  // TAB 5: DYNAMIC AI PROVIDERS (SQLite) & ML BENCHMARK
  // =========================================================================
  async function loadProviders() {
    try {
      const s = await api("/api/ai/providers");
      state.providers = s.providers || [];
      state.activeProviderId = s.active_provider_id;
      if (s.last_analysis) renderLlmAnalysis(s.last_analysis);
      if (s.chat_history) renderChatHistory(s.chat_history);
      renderProviderList();
      if (!state.editingProviderId && state.providers.length) {
        selectProviderForEdit(state.activeProviderId || state.providers[0].id);
      }
    } catch (e) {
      showToast(e.message, true);
    }
  }

  function renderProviderList() {
    const list = $("provider-list");
    if (!state.providers.length) {
      list.innerHTML = `<div class="muted" style="font-size:12.5px;">Chưa có AI Provider nào trong SQLite. Thêm provider bất kỳ (OpenRouter, Groq, OpenAI, Gemini, Anthropic, Ollama...) bên dưới.</div>`;
      return;
    }
    list.innerHTML = state.providers.map((p) => `
      <div class="provider-row ${p.id === state.editingProviderId ? "selected" : ""} ${p.is_active ? "is-active" : ""}" onclick="window._editProvider('${esc(p.id)}')">
        <div>
          <strong style="font-size:13px;">${esc(p.name)}</strong>
          <div class="mono muted" style="font-size:11px;">${esc(p.api_format)} · ${esc(p.active_model || "chưa chọn model")}</div>
        </div>
        <div style="display:flex;gap:6px;align-items:center;">
          ${p.is_active ? `<span class="pill pill-green">ACTIVE</span>` : `<button class="btn btn-sm" onclick="event.stopPropagation();window._activateProvider('${esc(p.id)}')">Activate</button>`}
        </div>
      </div>`).join("");
  }

  function renderModelChips() {
    const sel = $("llm-model-select");
    const active = sel.value;
    sel.innerHTML = `<option value="">-- Chọn hoặc nhập model --</option>` +
      state.editingModels.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join("");
    if (active && state.editingModels.includes(active)) sel.value = active;

    $("llm-model-chips").innerHTML = state.editingModels.map((m) => `
      <span class="model-chip ${sel.value === m ? "active" : ""}" onclick="window._pickModel('${esc(m)}')">
        ${esc(m)}
        <button type="button" class="model-chip-del" onclick="event.stopPropagation();window._delModel('${esc(m)}')">&times;</button>
      </span>`).join("");
  }

  window._pickModel = (m) => {
    $("llm-model-select").value = m;
    renderModelChips();
  };

  window._delModel = (m) => {
    state.editingModels = state.editingModels.filter((x) => x !== m);
    renderModelChips();
  };

  function selectProviderForEdit(id) {
    const p = state.providers.find((x) => x.id === id);
    if (!p) return;
    state.editingProviderId = p.id;
    $("llm-id").value = p.id;
    $("provider-form-title").textContent = `Sửa Provider: ${p.name}`;
    $("btn-provider-delete").style.display = "inline-flex";
    $("llm-name").value = p.name;
    $("llm-format").value = p.api_format;
    $("llm-baseurl").value = p.base_url;
    $("llm-apikey").value = "";
    $("llm-key-hint").textContent = p.has_api_key ? `(${p.api_key_masked})` : "(chưa có key)";
    $("llm-temp").value = p.temperature ?? 0.2;
    $("llm-weight").value = p.ensemble_weight ?? 0.2;
    $("llm-set-active").checked = Boolean(p.is_active);
    state.editingModels = [...(p.models || [])];
    if (p.active_model && !state.editingModels.includes(p.active_model)) state.editingModels.unshift(p.active_model);
    renderModelChips();
    $("llm-model-select").value = p.active_model || "";
    renderModelChips();
    renderProviderList();
  }

  window._editProvider = selectProviderForEdit;

  window._activateProvider = async (id) => {
    try {
      const s = await api("/api/ai/providers/active", { method: "POST", body: { provider_id: id, enabled: true } });
      state.providers = s.providers || [];
      state.activeProviderId = s.active_provider_id;
      renderProviderList();
      loadTelemetry();
      showToast("Đã kích hoạt AI Provider.");
    } catch (e) {
      showToast(e.message, true);
    }
  };

  async function loadBenchmark() {
    try {
      const d = await api("/api/ai/benchmark");
      const rows = d.rows || [];
      if (!rows.length) return;
      $("benchmark-tbody").innerHTML = rows.map((r) => `
        <tr>
          <td><strong>${esc(r.Model)}</strong></td>
          <td class="mono">${Number(r.Accuracy || 0).toFixed(4)}</td>
          <td class="mono">${Number(r.Macro_F1 || 0).toFixed(4)}</td>
          <td class="mono">${Number(r.ROC_AUC || 0).toFixed(4)}</td>
        </tr>`).join("");
    } catch {}
  }

  // =========================================================================
  // TAB 6: SETTINGS & ALERTS (SQLite Telegram, News Keys, Users)
  // =========================================================================
  async function loadTelegramChannels() {
    try {
      const d = await api("/api/settings/telegram");
      state.telegramChannels = d.channels || [];
      const box = $("tg-list");
      box.innerHTML = state.telegramChannels.length
        ? state.telegramChannels.map((c) => `
          <div class="provider-row ${c.is_active ? "is-active" : ""}" onclick="window._editTg('${esc(c.id)}')">
            <div>
              <strong>${esc(c.name)}</strong>
              <div class="mono muted" style="font-size:11px;">Chat: ${esc(c.chat_id)} · Token: ${esc(c.bot_token_masked)}</div>
            </div>
            <div style="display:flex;gap:6px;">
              <button class="btn btn-sm" onclick="event.stopPropagation();window._testTg('${esc(c.id)}')">Test</button>
              <button class="btn btn-danger btn-sm" onclick="event.stopPropagation();window._delTg('${esc(c.id)}')">Xóa</button>
            </div>
          </div>`).join("")
        : `<div class="muted" style="font-size:12px;">Chưa có kênh Telegram nào. Thêm bot token &amp; chat ID bên dưới.</div>`;
    } catch {}
  }

  window._editTg = (id) => {
    const c = state.telegramChannels.find((x) => x.id === id);
    if (!c) return;
    $("tg-id").value = c.id;
    $("tg-name").value = c.name;
    $("tg-chat").value = c.chat_id;
    $("tg-token").value = "";
    $("tg-token-hint").textContent = c.has_token ? `(${c.bot_token_masked})` : "";
    $("tg-sig").checked = c.notify_signals;
    $("tg-trd").checked = c.notify_trades;
    $("tg-nws").checked = c.notify_news;
    $("tg-active").checked = c.is_active;
  };

  window._delTg = async (id) => {
    try {
      await api(`/api/settings/telegram/${id}`, { method: "DELETE" });
      loadTelegramChannels();
      showToast("Đã xóa kênh Telegram.");
    } catch (e) {
      showToast(e.message, true);
    }
  };

  window._testTg = async (id) => {
    try {
      const r = await api("/api/settings/telegram/test", { method: "POST", body: { channel_id: id } });
      const b = $("tg-test-banner");
      b.className = "test-result-banner " + (r.ok ? "ok" : "err");
      b.textContent = r.message;
      showToast(r.message, !r.ok);
    } catch (e) {
      showToast(e.message, true);
    }
  };

  async function loadNewsKeys() {
    try {
      const d = await api("/api/settings/news-keys");
      $("nk-fh-hint").textContent = d.has_finnhub ? `(${d.finnhub_masked})` : "(chưa cài)";
      $("nk-na-hint").textContent = d.has_newsapi ? `(${d.newsapi_masked})` : "(chưa cài)";
    } catch {}
  }

  async function loadCalendar() {
    try {
      const d = await api("/api/hft-sentiment");
      const evs = d.calendar_events || [];
      $("calendar-tbody").innerHTML = evs.length
        ? evs.map((e) => `
          <tr>
            <td>${esc(e.title)}</td>
            <td><span class="pill ${e.impact === "High" ? "pill-red" : "pill-amber"}">${esc(e.impact)}</span></td>
            <td class="mono">${esc(e.time)}</td>
            <td class="mono">${esc(e.actual || "--")} / ${esc(e.forecast || "--")}</td>
          </tr>`).join("")
        : `<tr><td colspan="4" class="muted">Không có lịch tin USD gần đây.</td></tr>`;
    } catch {}
  }

  async function loadUsers() {
    if (!state.currentUser || state.currentUser.role !== "ADMIN") return;
    try {
      const d = await api("/api/auth/users");
      $("users-tbody").innerHTML = (d.users || []).map((u) => `
        <tr>
          <td class="mono"><strong>${esc(u.username)}</strong></td>
          <td>${esc(u.display_name)}</td>
          <td><span class="pill ${u.role === "ADMIN" ? "pill-green" : "pill-blue"}">${esc(u.role)}</span></td>
          <td>${u.id !== state.currentUser.id ? `<button class="btn btn-danger btn-sm" onclick="window._delUser('${esc(u.id)}')">Xóa</button>` : `<span class="muted">Current</span>`}</td>
        </tr>`).join("");
    } catch {}
  }

  window._delUser = async (id) => {
    try {
      await api(`/api/auth/users/${id}`, { method: "DELETE" });
      loadUsers();
      showToast("Đã xóa tài khoản.");
    } catch (e) {
      showToast(e.message, true);
    }
  };

  // =========================================================================
  // EVENT BINDINGS
  // =========================================================================
  function bindEvents() {
    $$(".nav-btn").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));

    $$("[data-tf]").forEach((b) => {
      b.addEventListener("click", () => {
        state.timeframe = b.dataset.tf;
        $$("[data-tf]").forEach((x) => x.classList.toggle("active", x === b));
        loadCandles();
      });
    });

    ["ov-st", "ov-ema", "ov-markers"].forEach((id) => $(id).addEventListener("change", applyPriceChartOverlays));

    $("btn-logout").addEventListener("click", async () => {
      await fetch("/api/auth/logout", { method: "POST" });
      window.location.href = "/login";
    });

    $("btn-run-predict").addEventListener("click", async () => {
      try {
        await api("/api/ai/predict", { method: "POST" });
        await loadTelemetry();
        await loadAuditLog();
        showToast("Đã hoàn tất chu kỳ phân tích AI XAU/USD.");
      } catch (e) {
        showToast(e.message, true);
      }
    });

    async function runAskAi(question) {
      const btnAsk = $("btn-llm-ask");
      const btnQuick = $("btn-ask-llm-quick");
      if (btnAsk) { btnAsk.disabled = true; btnAsk.textContent = "Đang phân tích..."; }
      if (btnQuick) { btnQuick.disabled = true; btnQuick.textContent = "Đang hỏi AI..."; }
      $("llm-out-summary").textContent = "Đang gửi dữ liệu XAU/USD thời gian thực tới AI Analyst...";
      $("ov-llm-summary").textContent = "Đang phân tích thị trường XAU/USD...";
      try {
        const res = await api("/api/ai/analyze", { method: "POST", body: { question: question || null } });
        if (res.analysis) renderLlmAnalysis(res.analysis);
        if (res.chat_history) renderChatHistory(res.chat_history);
        if (question && $("llm-question")) $("llm-question").value = "";
        showToast(
          res.analysis?.fallback_notice
            ? `Fallback Local Quant: ${res.analysis.fallback_notice}`
            : `AI đã trả lời (${res.analysis?.provider || "Local Quant"} · ${res.analysis?.direction || "NEUTRAL"})`,
          Boolean(res.analysis?.fallback_notice)
        );
      } catch (e) {
        $("llm-out-summary").textContent = "Lỗi gọi AI Analyst: " + e.message;
        showToast(e.message, true);
      } finally {
        if (btnAsk) { btnAsk.disabled = false; btnAsk.textContent = "Phân tích"; }
        if (btnQuick) { btnQuick.disabled = false; btnQuick.textContent = "Ask AI"; }
      }
    }

    $("btn-ask-llm-quick").addEventListener("click", () => runAskAi("Nhận định nhanh xu hướng XAU/USD hiện tại và vùng SL/TP."));
    $("btn-llm-ask").addEventListener("click", () => runAskAi($("llm-question").value.trim() || "Phân tích xu hướng XAU/USD hiện tại."));
    $("llm-question").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        runAskAi($("llm-question").value.trim() || "Phân tích xu hướng XAU/USD hiện tại.");
      }
    });
    $$(".preset-chip").forEach((c) => c.addEventListener("click", () => {
      $("llm-question").value = c.dataset.q;
      runAskAi(c.dataset.q);
    }));

    // Trading Console
    $("toggle-autotrade").addEventListener("change", async (e) => {
      try {
        const st = await api("/api/trading/toggle", { method: "POST", body: { enabled: e.target.checked } });
        renderTradingStatus(st);
        loadTelemetry();
        showToast(e.target.checked ? `Đã BẬT AI Auto-Trading (${st.last_decision?.action || "ACTIVE"})` : "Đã TẠM DỪNG Auto-Trading");
      } catch (err) {
        showToast(err.message, true);
      }
    });

    [
      "rc-strategy", "rc-signal-tf", "rc-exec", "rc-gateway", "rc-mode",
      "rc-lot", "rc-lev", "rc-conf", "rc-tp", "rc-sl", "rc-max-pos",
      "rc-dd", "rc-auto-flip", "rc-use-llm", "rc-dca", "rc-news"
    ].forEach((id) => {
      const el = $(id);
      if (el) {
        el.addEventListener("change", () => { state.tradingFormDirty = true; });
        el.addEventListener("input", () => { state.tradingFormDirty = true; });
      }
    });

    $("btn-save-risk").addEventListener("click", async () => {
      try {
        const payload = {
          signal_strategy: $("rc-strategy").value,
          signal_timeframe: $("rc-signal-tf").value,
          auto_flip_on_reverse: $("rc-auto-flip").checked,
          use_llm_confirmation: $("rc-use-llm").checked,
          execution_mode: $("rc-exec").value,
          target_gateway_id: $("rc-gateway").value,
          trading_mode: $("rc-mode").value,
          base_lot: Number($("rc-lot").value),
          leverage: Number($("rc-lev").value),
          min_confidence: Number($("rc-conf").value),
          take_profit_points: Number($("rc-tp").value),
          stop_loss_points: Number($("rc-sl").value),
          max_open_positions: Number($("rc-max-pos").value),
          max_drawdown_pct: Number($("rc-dd").value),
          enable_grid_dca: $("rc-dca").checked,
          respect_news_shield: $("rc-news").checked,
        };
        const saved = await api("/api/trading/config", { method: "POST", body: payload });
        state.tradingFormDirty = false;
        renderTradingStatus(saved, true);
        showToast("Đã lưu chiến lược AI Trade & MT5 Routing vào SQLite.");
      } catch (e) {
        showToast(e.message, true);
      }
    });

    async function manualOrder(side) {
      try {
        const lot = Number($("manual-lot").value || 0.05);
        const gw = $("manual-target-gw").value;
        const res = await api("/api/trading/manual-order", {
          method: "POST",
          body: { side, lot, gateway_id: gw, comment: `Manual ${side} (${gw})` },
        });
        renderTradingStatus(res.status);
        showToast(`Đã mở lệnh ${side} ${lot} lot XAUUSD (${gw}).`);
      } catch (e) {
        showToast(e.message, true);
      }
    }

    $("btn-manual-buy").addEventListener("click", () => manualOrder("BUY"));
    $("btn-manual-sell").addEventListener("click", () => manualOrder("SELL"));
    $("btn-trade-step").addEventListener("click", async () => {
      const btn = $("btn-trade-step");
      btn.disabled = true;
      btn.textContent = "Đang chạy AI...";
      try {
        const r = await api("/api/trading/step", { method: "POST" });
        if (r.trader) renderTradingStatus(r.trader);
        loadTelemetry();
        showToast(`AI Trade Step [${r.action || r.status}]: ${r.signal_summary || r.trader?.last_decision?.reason || ""}`);
      } catch (e) {
        showToast(e.message, true);
      } finally {
        btn.disabled = false;
        btn.textContent = "Run AI Step";
      }
    });
    $("btn-sim-st").addEventListener("click", async () => {
      try {
        const r = await api("/api/trading/simulate-signal", { method: "POST" });
        renderTradingStatus(r.status);
        showToast(`Đã vào lệnh theo SuperTrend: ${r.side}`);
      } catch (e) {
        showToast(e.message, true);
      }
    });
    $("btn-close-all").addEventListener("click", async () => {
      const r = await api("/api/trading/close-all", { method: "POST" });
      renderTradingStatus(r.status);
      showToast(`Đã đóng ${r.closed_count} lệnh.`);
    });
    $("btn-reset-paper").addEventListener("click", async () => {
      renderTradingStatus(await api("/api/trading/reset-paper", { method: "POST", body: { initial_balance: 10000 } }));
      showToast("Đã reset tài khoản Paper SQLite về $10,000.");
    });

    // Multi-MT5 Gateways (Local Internal API + Remote HTTP Bridge)
    $("mt5-type").addEventListener("change", syncMt5TypeFields);
    $("btn-mt5-new-local").addEventListener("click", () => resetMt5Form("LOCAL_MT5"));
    $("btn-mt5-new").addEventListener("click", () => resetMt5Form("HTTP_BRIDGE"));
    $("btn-mt5-refresh").addEventListener("click", loadGateways);
    syncMt5TypeFields();

    $("mt5-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const gType = $("mt5-type").value;
        const payload = {
          id: $("mt5-id").value || null,
          name: $("mt5-name").value.trim(),
          gateway_type: gType,
          base_url: gType === "LOCAL_MT5" ? "local://mt5" : $("mt5-url").value.trim(),
          terminal_path: $("mt5-terminal-path").value.trim(),
          mt5_server: $("mt5-server").value.trim(),
          auth_mode: gType === "LOCAL_MT5" ? "LOCAL" : $("mt5-auth-mode").value,
          username: $("mt5-username").value.trim(),
          password: $("mt5-password").value || null,
          api_key: gType === "LOCAL_MT5" ? null : ($("mt5-apikey").value || null),
          default_symbol: $("mt5-symbol").value.trim() || "XAUUSD",
          is_active: $("mt5-active").checked,
          is_primary: $("mt5-primary").checked,
        };
        const res = await api("/api/mt5/gateways", { method: "POST", body: payload });
        state.gateways = res.gateways || [];
        renderGateways();
        populateGatewayDropdowns();
        window._mt5Edit(res.gateway.id);
        showToast(`Đã lưu MT5 Gateway "${res.gateway.name}" vào SQLite.`);
      } catch (err) {
        showToast(err.message, true);
      }
    });
    $("btn-mt5-delete").addEventListener("click", async () => {
      const id = $("mt5-id").value;
      if (!id) return;
      try {
        const res = await api(`/api/mt5/gateways/${id}`, { method: "DELETE" });
        state.gateways = res.gateways || [];
        renderGateways();
        populateGatewayDropdowns();
        resetMt5Form();
        showToast("Đã xóa MT5 Gateway.");
      } catch (e) {
        showToast(e.message, true);
      }
    });
    $("btn-mt5-test-cur").addEventListener("click", () => {
      const id = $("mt5-id").value;
      if (!id) return showToast("Hãy lưu MT5 Gateway trước khi Test.", true);
      window._mt5Test(id);
    });

    // Backtest Lab
    $("btn-bt-run").addEventListener("click", async () => {
      const btn = $("btn-bt-run");
      btn.disabled = true;
      btn.textContent = "Đang mô phỏng...";
      try {
        $("bt-compare-card").style.display = "none";
        const res = await api("/api/backtest/run", { method: "POST", body: getBacktestPayload() });
        renderBacktestResult(res);
        const rPct = res.metrics.return_pct ?? res.metrics.total_return_pct ?? 0;
        showToast(`Backtest xong: ${res.metrics.total_trades} lệnh, Return ${rPct}%`);
      } catch (e) {
        showToast("Lỗi Backtest: " + e.message, true);
      } finally {
        btn.disabled = false;
        btn.textContent = "Run Backtest";
      }
    });

    $("btn-bt-compare").addEventListener("click", async () => {
      const btn = $("btn-bt-compare");
      btn.disabled = true;
      btn.textContent = "Đang so sánh...";
      try {
        const res = await api("/api/backtest/compare", { method: "POST", body: getBacktestPayload() });
        const strats = Object.values(res.strategies || {});
        $("compare-tbody").innerHTML = strats.map((s) => `
          <tr>
            <td><strong>${esc(s.strategy_display)}</strong></td>
            <td class="mono ${(s.metrics.return_pct ?? s.metrics.total_return_pct ?? 0) >= 0 ? "text-accent" : "text-danger"}">${(s.metrics.return_pct ?? s.metrics.total_return_pct ?? 0) >= 0 ? "+" : ""}${s.metrics.return_pct ?? s.metrics.total_return_pct ?? 0}%</td>
            <td class="mono">${s.metrics.sharpe_ratio}</td>
            <td class="mono text-danger">${s.metrics.max_drawdown_pct}%</td>
            <td class="mono">${s.metrics.profit_factor}</td>
            <td class="mono">${s.metrics.win_rate_pct}%</td>
            <td class="mono">${s.metrics.total_trades}</td>
          </tr>`).join("");
        $("bt-compare-card").style.display = "block";
        if (res.strategies.supertrend_ai) renderBacktestResult(res.strategies.supertrend_ai);
        showToast("Đã hoàn tất so sánh A/B/C.");
      } catch (e) {
        showToast(e.message, true);
      } finally {
        btn.disabled = false;
        btn.textContent = "Compare A/B/C";
      }
    });

    $("bt-filter-side").addEventListener("change", renderTradeLedger);
    $("btn-bt-csv").addEventListener("click", () => {
      if (!state.lastTrades.length) return showToast("Chưa có dữ liệu giao dịch để xuất CSV.", true);
      const header = "Ticket,Type,Lot,OpenPrice,ClosePrice,Commission,Swap,NetPnL,Reason,OpenTime,CloseTime\n";
      const csv = header + state.lastTrades.map((t) =>
        [t.ticket, t.type, t.lot, t.open_price, t.close_price, t.commission || 0, t.swap || 0, t.pnl, `"${t.reason}"`, t.open_time, t.close_time].join(",")
      ).join("\n");
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `vquant_xauusd_backtest_${Date.now()}.csv`;
      a.click();
    });

    // AI Providers (SQLite Dynamic CRUD)
    $("btn-provider-new").addEventListener("click", () => {
      state.editingProviderId = null;
      state.editingModels = [];
      $("llm-id").value = "";
      $("provider-form-title").textContent = "Thêm AI Provider mới";
      $("btn-provider-delete").style.display = "none";
      $("llm-name").value = "";
      $("llm-format").value = "openai_compatible";
      $("llm-baseurl").value = "";
      $("llm-apikey").value = "";
      $("llm-key-hint").textContent = "";
      renderModelChips();
      renderProviderList();
    });

    $("btn-provider-local").addEventListener("click", async () => {
      const s = await api("/api/ai/providers/active", { method: "POST", body: { provider_id: null, enabled: false } });
      state.providers = s.providers || [];
      state.activeProviderId = null;
      renderProviderList();
      loadTelemetry();
      showToast("Đã chuyển sang chế độ Local Quant.");
    });

    $("btn-toggle-key").addEventListener("click", () => {
      const inp = $("llm-apikey");
      inp.type = inp.type === "password" ? "text" : "password";
      $("btn-toggle-key").textContent = inp.type === "password" ? "Hiện" : "Ẩn";
    });

    $("btn-add-model").addEventListener("click", () => {
      const m = $("llm-model-custom").value.trim();
      if (!m) return;
      if (!state.editingModels.includes(m)) state.editingModels.unshift(m);
      $("llm-model-custom").value = "";
      renderModelChips();
      $("llm-model-select").value = m;
      renderModelChips();
    });

    $("btn-load-models").addEventListener("click", async () => {
      const btn = $("btn-load-models");
      btn.disabled = true;
      btn.textContent = "Loading...";
      try {
        const res = await api("/api/ai/providers/models", {
          method: "POST",
          body: {
            provider_id: $("llm-id").value || null,
            api_format: $("llm-format").value,
            base_url: $("llm-baseurl").value.trim(),
            api_key: $("llm-apikey").value.trim() || null,
          },
        });
        const banner = $("llm-test-banner");
        banner.className = "test-result-banner " + (res.ok ? "ok" : "err");
        banner.textContent = res.message || `Loaded ${(res.models || []).length} models`;
        if (res.ok && Array.isArray(res.models)) {
          state.editingModels = Array.from(new Set([...res.models, ...state.editingModels]));
          renderModelChips();
          if (!$("llm-model-select").value && res.models[0]) {
            $("llm-model-select").value = res.models[0];
            renderModelChips();
          }
        }
      } catch (e) {
        showToast(e.message, true);
      } finally {
        btn.disabled = false;
        btn.textContent = "Load Models";
      }
    });

    $("btn-llm-test").addEventListener("click", async () => {
      const btn = $("btn-llm-test");
      btn.disabled = true;
      btn.textContent = "Testing...";
      try {
        const model = $("llm-model-select").value || $("llm-model-custom").value.trim();
        const res = await api("/api/ai/providers/test", {
          method: "POST",
          body: {
            provider_id: $("llm-id").value || null,
            api_format: $("llm-format").value,
            base_url: $("llm-baseurl").value.trim(),
            api_key: $("llm-apikey").value.trim() || null,
            model,
          },
        });
        const banner = $("llm-test-banner");
        banner.className = "test-result-banner " + (res.ok ? "ok" : "err");
        banner.textContent = res.message || (res.ok ? "Test OK!" : "Test failed.");
      } catch (e) {
        showToast(e.message, true);
      } finally {
        btn.disabled = false;
        btn.textContent = "Test Connect";
      }
    });

    $("provider-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const custom = $("llm-model-custom").value.trim();
      if (custom && !state.editingModels.includes(custom)) state.editingModels.unshift(custom);
      const activeModel = $("llm-model-select").value || custom || state.editingModels[0] || "";
      try {
        const res = await api("/api/ai/providers", {
          method: "POST",
          body: {
            id: $("llm-id").value || null,
            name: $("llm-name").value.trim(),
            api_format: $("llm-format").value,
            base_url: $("llm-baseurl").value.trim(),
            api_key: $("llm-apikey").value.trim() || null,
            models: state.editingModels,
            active_model: activeModel,
            temperature: Number($("llm-temp").value || 0.2),
            ensemble_weight: Number($("llm-weight").value || 0.2),
            set_active: $("llm-set-active").checked,
          },
        });
        state.providers = res.state.providers || [];
        state.activeProviderId = res.state.active_provider_id;
        selectProviderForEdit(res.provider.id);
        loadTelemetry();
        showToast(`Đã lưu AI Provider "${res.provider.name}" vào SQLite.`);
      } catch (err) {
        showToast(err.message, true);
      }
    });

    $("btn-provider-delete").addEventListener("click", async () => {
      const id = $("llm-id").value;
      if (!id) return;
      const res = await api(`/api/ai/providers/${id}`, { method: "DELETE" });
      state.providers = res.state.providers || [];
      state.editingProviderId = null;
      $("btn-provider-new").click();
      renderProviderList();
      showToast("Đã xóa AI Provider.");
    });

    $("btn-train").addEventListener("click", async () => {
      const r = await api("/api/ai/train", { method: "POST", body: { prefer_dl: false, epochs: 35 } });
      showToast(r.message);
    });

    $("btn-benchmark").addEventListener("click", async () => {
      const r = await api("/api/ai/benchmark", { method: "POST" });
      showToast(r.message);
      setTimeout(loadBenchmark, 5000);
    });

    // Settings: Telegram, News Keys, NLP, Password, Users
    $("btn-tg-new").addEventListener("click", () => {
      $("tg-id").value = "";
      $("tg-name").value = "";
      $("tg-chat").value = "";
      $("tg-token").value = "";
      $("tg-token-hint").textContent = "";
      $("tg-sig").checked = true;
      $("tg-trd").checked = true;
      $("tg-nws").checked = true;
      $("tg-active").checked = true;
    });

    $("tg-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/settings/telegram", {
          method: "POST",
          body: {
            id: $("tg-id").value || null,
            name: $("tg-name").value.trim(),
            chat_id: $("tg-chat").value.trim(),
            bot_token: $("tg-token").value.trim(),
            notify_signals: $("tg-sig").checked,
            notify_trades: $("tg-trd").checked,
            notify_news: $("tg-nws").checked,
            is_active: $("tg-active").checked,
          },
        });
        loadTelegramChannels();
        showToast("Đã lưu kênh Telegram vào SQLite.");
      } catch (err) {
        showToast(err.message, true);
      }
    });

    $("btn-tg-test").addEventListener("click", async () => {
      try {
        const r = await api("/api/settings/telegram/test", {
          method: "POST",
          body: {
            channel_id: $("tg-id").value || null,
            bot_token: $("tg-token").value.trim() || null,
            chat_id: $("tg-chat").value.trim() || null,
          },
        });
        const b = $("tg-test-banner");
        b.className = "test-result-banner " + (r.ok ? "ok" : "err");
        b.textContent = r.message;
        showToast(r.message, !r.ok);
      } catch (e) {
        showToast(e.message, true);
      }
    });

    $("news-keys-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/settings/news-keys", {
          method: "POST",
          body: {
            finnhub_api_key: $("nk-finnhub").value.trim() || null,
            newsapi_api_key: $("nk-newsapi").value.trim() || null,
          },
        });
        $("nk-finnhub").value = "";
        $("nk-newsapi").value = "";
        loadNewsKeys();
        showToast("Đã lưu News API Keys vào SQLite.");
      } catch (err) {
        showToast(err.message, true);
      }
    });

    $("btn-nlp-score").addEventListener("click", async () => {
      const text = $("nlp-input").value.trim();
      if (!text) return;
      try {
        const r = await api("/api/nlp/analyze", { method: "POST", body: { headline: text, inject: false } });
        $("nlp-result").innerHTML = `Score: <strong class="${r.sentiment_value >= 0 ? "text-accent" : "text-danger"}">${Number(r.sentiment_value).toFixed(3)}</strong> (${esc(r.label)}) — Engine: ${esc(r.engine)}`;
      } catch (e) {
        showToast(e.message, true);
      }
    });

    $("pw-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/auth/change-password", {
          method: "POST",
          body: { old_password: $("pw-old").value, new_password: $("pw-new").value },
        });
        $("pw-old").value = "";
        $("pw-new").value = "";
        showToast("Đổi mật khẩu thành công.");
      } catch (err) {
        showToast(err.message, true);
      }
    });

    $("user-create-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/auth/users", {
          method: "POST",
          body: { username: $("u-name").value.trim(), password: $("u-pass").value, role: $("u-role").value },
        });
        $("u-name").value = "";
        $("u-pass").value = "";
        loadUsers();
        showToast("Đã tạo tài khoản Portal mới.");
      } catch (err) {
        showToast(err.message, true);
      }
    });

    window.addEventListener("resize", () => {
      resizeChart(state.charts.price, "price-chart");
      resizeChart(state.charts.btSig, "bt-signal-chart");
      resizeChart(state.charts.equity, "equity-chart");
    });
  }

  // =========================================================================
  // BOOTSTRAP
  // =========================================================================
  document.addEventListener("DOMContentLoaded", async () => {
    bindEvents();
    await initAuth();
    await Promise.allSettled([loadGateways(), loadTelemetry(), loadCandles(), loadAuditLog()]);
    setInterval(() => {
      if (document.visibilityState === "visible") {
        if (state.activeTab === "trading") loadTradingStatus();
      }
    }, 2000);
    setInterval(() => {
      if (document.visibilityState === "visible") {
        loadTelemetry();
        if (state.activeTab === "mt5") loadGateways();
      }
    }, 6000);
  });
})();
