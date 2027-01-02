(() => {
  "use strict";

  const ZOOM_COMPLETE = "complete";
  const DEFAULT_LIVE_WINDOW = 60 * 60 * 1000;
  const MAX_CHART_POINTS = 10000;
  const MAX_SEEN_IDS = 25000;
  const STALE_AFTER_MS = 10000;

  const parseTime = (value) => new Date(value).getTime();
  const localTime = (value) => new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    timeZoneName: "short"
  }).format(new Date(value));
  const shortTime = (value) => new Intl.DateTimeFormat(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit"
  }).format(new Date(value));
  const clamp = (value, minimum, maximum) => Math.min(Math.max(value, minimum), maximum);
  const $ = (selector) => document.querySelector(selector);
  const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;"
  })[character]);

  class ChartView {
    constructor({ api, onError }) {
      this.api = api;
      this.onError = onError;
      this.graphs = [];
      this.tags = [];
      this.sessions = [];
      this.logger = null;
      this.charts = new Map();
      this.pointsByTag = new Map();
      this.seenIds = new Set();
      this.socket = null;
      this.reconnectTimer = null;
      this.reconnectAttempt = 0;
      this.requestToken = 0;
      this.currentSessionId = null;
      this.lastMeasurementAt = 0;
      this.lastCursor = 0;
      this.mode = "history";
      this.configurationSignature = "";
      this.sessionsSignature = "";
      this.historyStart = 0;
      this.historyEnd = 0;
      this.activeZoom = ZOOM_COMPLETE;
      this.liveWindowMs = DEFAULT_LIVE_WINDOW;
      this.loadTimer = null;
      this.updateQueued = false;

      this.bindControls();
      window.setInterval(() => this.updateFreshness(), 1000);
    }

    bindControls() {
      $("#live-window").addEventListener("change", (event) => {
        this.liveWindowMs = Number(event.target.value);
        this.loadRealtimeWindow();
      });
      $("#chart-session").addEventListener("change", (event) => {
        this.selectHistorySession(event.target.value);
      });
      document.querySelectorAll("[data-zoom]").forEach((button) => {
        button.addEventListener("click", () => {
          this.applyZoom(button.dataset.zoom);
        });
      });
      $("#range-start").addEventListener("input", (event) => {
        this.historyStart = clamp(
          Number(event.target.value),
          this.sessionStart(),
          this.historyEnd
        );
        this.updateHistoryControls();
        this.scheduleHistoryLoad();
      });
      $("#range-end").addEventListener("input", (event) => {
        this.historyEnd = clamp(
          Number(event.target.value),
          this.historyStart,
          this.sessionEnd()
        );
        this.updateHistoryControls();
        this.scheduleHistoryLoad();
      });
      $("#history-scroll input").addEventListener("input", (event) => {
        const duration = this.historyEnd - this.historyStart;
        this.historyStart = this.sessionStart() + Number(event.target.value);
        this.historyEnd = Math.min(this.historyStart + duration, this.sessionEnd());
        this.updateHistoryControls();
        this.scheduleHistoryLoad();
      });
      document.addEventListener("visibilitychange", () => {
        if (document.hidden) {
          this.closeRealtime();
        } else if (this.mode === "live") {
          this.connectRealtime();
        }
      });
    }

    setConfiguration({ graphs, tags, sessions }) {
      this.graphs = [...graphs].sort((left, right) =>
        left.sort_order - right.sort_order || left.name.localeCompare(right.name)
      );
      this.tags = [...tags];
      this.sessions = [...sessions].sort((left, right) =>
        parseTime(right.started_at) - parseTime(left.started_at)
      );
      const nextConfiguration = JSON.stringify({ graphs: this.graphs, tags: this.tags });
      const nextSessions = JSON.stringify(this.sessions);
      this.renderSessionOptions();
      if (nextConfiguration !== this.configurationSignature) {
        this.configurationSignature = nextConfiguration;
        this.renderCharts();
        this.refreshForMode();
      } else if (nextSessions !== this.sessionsSignature && this.mode === "history") {
        this.selectHistorySession($("#chart-session").value || this.sessions[0]?.id, false);
      }
      this.sessionsSignature = nextSessions;
    }

    setLoggerStatus(logger) {
      const nextMode = logger.active_session || logger.desired_state === "RUNNING"
        ? "live"
        : "history";
      const enteredLive = nextMode === "live" && this.mode !== "live";
      const changed = nextMode !== this.mode
        || logger.active_session?.id !== this.logger?.active_session?.id;
      this.logger = logger;
      this.mode = nextMode;
      if (changed) this.refreshForMode(enteredLive);
    }

    refreshForMode(reloadLive = false) {
      if (this.mode === "live") {
        $("#realtime-controls").classList.remove("hidden");
        $("#history-controls").classList.add("hidden");
        $("#chart-mode-label").textContent = this.logger?.active_session
          ? `RUN session started ${localTime(this.logger.active_session.started_at)}`
          : "RUN requested; waiting for the poller to create a session.";
        if (this.logger?.active_session) {
          const id = this.logger.active_session.id;
          if (reloadLive || id !== this.currentSessionId) {
            this.loadRealtimeWindow();
          } else {
            this.connectRealtime();
          }
        }
        return;
      }

      this.closeRealtime();
      $("#realtime-controls").classList.add("hidden");
      $("#history-controls").classList.remove("hidden");
      const selected = $("#chart-session").value;
      if (selected || this.sessions.length) {
        this.selectHistorySession(selected || this.sessions[0].id, false);
      } else {
        $("#chart-mode-label").textContent = "No logging sessions are available.";
        this.clearMeasurements();
      }
    }

    renderSessionOptions() {
      const sessionSelect = $("#chart-session");
      const previous = sessionSelect.value;
      sessionSelect.innerHTML = this.sessions.map((session) =>
        `<option value="${session.id}">${escapeHtml(localTime(session.started_at))} — `
        + `${escapeHtml(session.status)}</option>`
      ).join("");
      if (this.sessions.some((session) => session.id === previous)) {
        sessionSelect.value = previous;
      }
    }

    renderCharts() {
      for (const chart of this.charts.values()) {
        chart.destroy();
      }
      this.charts.clear();

      const grid = $("#chart-grid");
      grid.innerHTML = this.graphs.length
        ? this.graphs.map((graph) => `<article class="card chart-card">
            <div class="topbar">
              <div><h3>${escapeHtml(graph.name)}</h3>
              <p class="muted">${escapeHtml(graph.description || "")}</p></div>
            </div>
            <div class="chart-frame"><canvas data-chart-id="${graph.id}"></canvas></div>
          </article>`).join("")
        : '<div class="card"><p class="muted">No graphs configured.</p></div>';

      for (const graph of this.graphs) {
        const canvas = grid.querySelector(`[data-chart-id="${graph.id}"]`);
        const datasets = [...graph.series]
          .sort((left, right) => left.sort_order - right.sort_order)
          .map((series) => {
            const tag = this.tags.find((item) => item.id === series.tag_id);
            if (!tag) return null;
            return {
              label: `${tag.name} (${tag.data_type})`,
              tagId: tag.id,
              data: this.pointsByTag.get(tag.id)?.map((point) => point.chartPoint) || [],
              borderColor: series.color,
              backgroundColor: series.color,
              pointRadius: 0,
              borderWidth: 1.5,
              decimals: ["REAL", "LREAL"].includes(tag.data_type) ? 9 : 0,
              stepped: tag.data_type === "BOOL" ? "before" : false,
              spanGaps: false,
              parsing: false,
              normalized: true
            };
          })
          .filter(Boolean);
        const chart = new window.Chart(canvas, {
          type: "line",
          data: { datasets },
          options: {
            animation: false,
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: "nearest", intersect: false },
            scales: {
              x: {
                type: "linear",
                ticks: {
                  color: "#aabac4",
                  maxTicksLimit: 8,
                  callback: (value) => shortTime(Number(value))
                },
                grid: { color: "#29404d" }
              },
              y: {
                grid: { color: "#29404d" },
                ticks: { color: "#aabac4" }
              }
            },
            plugins: {
              legend: {
                labels: { color: "#eef4f7", usePointStyle: true }
              },
              tooltip: {
                callbacks: {
                  title: (items) => items.length ? localTime(items[0].parsed.x) : "",
                  label: (context) => {
                    const point = context.raw;
                    const value = point?.isBool
                      ? (point.y === 1 ? "TRUE" : "FALSE")
                      : Number(context.parsed.y).toLocaleString(undefined, {
                          maximumFractionDigits: context.dataset.decimals
                        });
                    return `${context.dataset.label}: ${value}`;
                  },
                  afterLabel: (context) => {
                    const point = context.raw;
                    const details = [`Quality: ${point?.quality || "GOOD"}`];
                    if (point?.diagnostic) details.push(point.diagnostic);
                    return details;
                  }
                }
              }
            }
          }
        });
        this.charts.set(graph.id, chart);
      }
    }

    async loadRealtimeWindow() {
      const session = this.logger?.active_session;
      if (!session) return;
      this.currentSessionId = session.id;
      this.mode = "live";
      this.clearMeasurements();
      const tagIds = this.graphTagIds();
      if (!tagIds.length) {
        $("#chart-freshness").textContent = "No graph series configured";
        return;
      }
      const end = Date.now();
      const start = Math.max(parseTime(session.started_at), end - this.liveWindowMs);
      const token = ++this.requestToken;
      try {
        const page = await this.api(
          this.measurementUrl(session.id, start, end, tagIds, MAX_CHART_POINTS)
        );
        if (token !== this.requestToken) return;
        this.ingest(page.measurements);
        this.lastMeasurementAt = page.measurements.length
          ? parseTime(page.measurements.at(-1).observed_at)
          : parseTime(session.started_at);
        this.lastCursor = page.measurements.reduce(
          (maximum, point) => Math.max(maximum, point.id),
          0
        );
        this.setAxisWindow(start, end);
        this.connectRealtime();
      } catch (error) {
        this.onError(error);
      }
    }

    async selectHistorySession(sessionId, keepRange = true) {
      const session = this.sessions.find((item) => item.id === sessionId);
      if (!session) return;
      const changed = sessionId !== this.currentSessionId;
      $("#chart-session").value = sessionId;
      this.currentSessionId = sessionId;
      this.mode = "history";
      this.closeRealtime();
      if (changed || !keepRange) {
        this.activeZoom = ZOOM_COMPLETE;
        this.historyStart = parseTime(session.started_at);
        this.historyEnd = session.ended_at
          ? parseTime(session.ended_at)
          : Date.now();
      }
      this.updateHistoryControls();
      if (this.graphTagIds().length) {
        await this.loadHistory();
      } else {
        this.clearMeasurements();
      }
    }

    applyZoom(zoom) {
      this.activeZoom = zoom;
      if (zoom === ZOOM_COMPLETE) {
        this.historyStart = this.sessionStart();
        this.historyEnd = this.sessionEnd();
      } else {
        const duration = Number(zoom);
        this.historyEnd = this.sessionEnd() < this.historyEnd
          ? this.sessionEnd()
          : this.historyEnd;
        this.historyStart = Math.max(this.sessionStart(), this.historyEnd - duration);
      }
      this.updateHistoryControls();
      this.scheduleHistoryLoad(0);
    }

    scheduleHistoryLoad(delay = 300) {
      window.clearTimeout(this.loadTimer);
      this.loadTimer = window.setTimeout(() => this.loadHistory(), delay);
    }

    async loadHistory() {
      const sessionId = this.currentSessionId;
      if (this.mode !== "history" || !sessionId) return;
      const token = ++this.requestToken;
      try {
        const page = await this.api(
          this.measurementUrl(
            sessionId,
            this.historyStart,
            this.historyEnd,
            this.graphTagIds(),
            MAX_CHART_POINTS
          )
        );
        if (token !== this.requestToken) return;
        this.clearMeasurements();
        this.ingest(page.measurements);
        this.setAxisWindow(this.historyStart, this.historyEnd);
        const session = page.session;
        $("#chart-mode-label").textContent =
          `STOP session ${localTime(session.started_at)} — ${page.sampled
            ? "sampled for chart readability"
            : "all measurements in range"}`;
      } catch (error) {
        this.onError(error);
      }
    }

    measurementUrl(sessionId, start, end, tagIds, maxPoints) {
      const params = new URLSearchParams({
        start: new Date(start).toISOString(),
        end: new Date(end).toISOString(),
        max_points: String(maxPoints)
      });
      tagIds.forEach((tagId) => params.append("tag_ids", tagId));
      return `/api/log-sessions/${sessionId}/measurements?${params}`;
    }

    connectRealtime() {
      const session = this.logger?.active_session;
      if (!session || this.mode !== "live" || document.hidden) {
        this.closeRealtime();
        return;
      }
      if (this.socket && [WebSocket.OPEN, WebSocket.CONNECTING].includes(this.socket.readyState)) {
        return;
      }
      const scheme = window.location.protocol === "https:" ? "wss" : "ws";
      const params = new URLSearchParams({
        after_id: String(this.lastCursor),
        tag_ids: this.graphTagIds().join(",")
      });
      this.socket = new WebSocket(
        `${scheme}://${window.location.host}/api/log-sessions/${session.id}/measurements/ws`
        + `?${params}`
      );
      this.socket.onopen = () => {
        this.reconnectAttempt = 0;
        $("#chart-freshness").textContent = "Realtime connected";
        $("#chart-freshness").classList.remove("stale");
      };
      this.socket.onmessage = (event) => {
        const message = JSON.parse(event.data);
        if (message.type !== "measurements") return;
        this.ingest(message.measurements);
        this.lastCursor = Math.max(this.lastCursor, message.cursor);
        if (message.measurements.length) {
          this.lastMeasurementAt = Date.now();
        }
        this.trimLiveWindow();
        const now = Date.now();
        this.setAxisWindow(Math.max(parseTime(session.started_at), now - this.liveWindowMs), now);
        this.scheduleChartUpdate();
      };
      this.socket.onerror = () => this.socket?.close();
      this.socket.onclose = (event) => {
        this.socket = null;
        if (this.mode !== "live" || event.code === 4401 || event.code === 4428) return;
        const delay = Math.min(1000 * 2 ** this.reconnectAttempt, 15000);
        this.reconnectAttempt += 1;
        $("#chart-freshness").textContent = `Realtime reconnecting in ${Math.ceil(delay / 1000)}s`;
        $("#chart-freshness").classList.add("stale");
        window.clearTimeout(this.reconnectTimer);
        this.reconnectTimer = window.setTimeout(() => this.connectRealtime(), delay);
      };
    }

    closeRealtime() {
      window.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
      if (this.socket) {
        this.socket.onclose = null;
        this.socket.close();
        this.socket = null;
      }
    }

    ingest(measurements) {
      const tagTypes = new Map(this.tags.map((tag) => [tag.id, tag.data_type]));
      for (const measurement of measurements) {
        if (this.seenIds.has(measurement.id)) continue;
        this.seenIds.add(measurement.id);
        const points = this.pointsByTag.get(measurement.tag_id) || [];
        points.push({
          id: measurement.id,
          time: parseTime(measurement.observed_at),
          chartPoint: {
            x: parseTime(measurement.observed_at),
            y: measurement.quality === "GOOD" ? measurement.value : null,
            isBool: tagTypes.get(measurement.tag_id) === "BOOL",
            quality: measurement.quality,
            diagnostic: measurement.diagnostic_code || measurement.diagnostic_detail
          }
        });
        this.pointsByTag.set(measurement.tag_id, points);
      }
      if (this.seenIds.size > MAX_SEEN_IDS) {
        this.seenIds = new Set(
          [...this.pointsByTag.values()].flat().map((point) => point.id)
        );
      }
      this.compactPointSets();
      this.scheduleChartUpdate();
    }

    compactPointSets() {
      const configuredTags = new Set(this.graphTagIds());
      const perTagLimit = Math.max(
        20,
        Math.floor(MAX_CHART_POINTS / Math.max(configuredTags.size, 1))
      );
      for (const [tagId, points] of this.pointsByTag) {
        if (points.length <= perTagLimit) continue;
        const compacted = [];
        const step = Math.ceil(points.length / (perTagLimit - 1));
        let previous = null;
        for (let index = 0; index < points.length; index += 1) {
          const point = points[index];
          const significant = !previous
            || point.chartPoint.quality !== previous.chartPoint.quality
            || point.chartPoint.isBool
              && point.chartPoint.y !== previous.chartPoint.y;
          if (index % step === 0 || significant) compacted.push(point);
          previous = point;
        }
        if (compacted.at(-1)?.id !== points.at(-1)?.id) compacted.push(points.at(-1));
        this.pointsByTag.set(
          tagId,
          compacted.length <= perTagLimit
            ? compacted
            : this._downsamplePoints(compacted, perTagLimit)
        );
      }
    }

    _downsamplePoints(points, limit) {
      const step = Math.ceil(points.length / limit);
      const compacted = points.filter((_, index) => index % step === 0);
      if (compacted.at(-1)?.id !== points.at(-1)?.id) compacted.push(points.at(-1));
      return compacted;
    }

    trimLiveWindow() {
      const cutoff = Date.now() - this.liveWindowMs;
      for (const [tagId, points] of this.pointsByTag) {
        const firstVisible = points.findIndex((point) => point.time >= cutoff);
        if (firstVisible > 0) this.pointsByTag.set(tagId, points.slice(firstVisible));
      }
    }

    scheduleChartUpdate() {
      if (this.updateQueued) return;
      this.updateQueued = true;
      window.requestAnimationFrame(() => {
        this.updateQueued = false;
        for (const chart of this.charts.values()) {
          for (const dataset of chart.data.datasets) {
            dataset.data = (this.pointsByTag.get(dataset.tagId) || [])
              .map((point) => point.chartPoint);
          }
          chart.update("none");
        }
      });
    }

    setAxisWindow(start, end) {
      for (const chart of this.charts.values()) {
        chart.options.scales.x.min = start;
        chart.options.scales.x.max = end;
      }
      this.scheduleChartUpdate();
    }

    updateHistoryControls() {
      const start = this.sessionStart();
      const end = this.sessionEnd();
      const startInput = $("#range-start");
      const endInput = $("#range-end");
      for (const input of [startInput, endInput]) {
        input.min = String(start);
        input.max = String(Math.max(start, end));
        input.step = "1000";
      }
      startInput.value = String(this.historyStart);
      endInput.value = String(this.historyEnd);
      $("#range-start-label").textContent = localTime(this.historyStart);
      $("#range-end-label").textContent = localTime(this.historyEnd);

      const duration = Math.max(this.historyEnd - this.historyStart, 0);
      const total = Math.max(end - start, 0);
      const complete = this.activeZoom === ZOOM_COMPLETE;
      const scroll = $("#history-scroll");
      scroll.classList.toggle("hidden", complete || duration >= total);
      scroll.querySelector("input").max = String(Math.max(total - duration, 0));
      scroll.querySelector("input").value = String(Math.max(this.historyStart - start, 0));
      scroll.querySelector("input").step = "1000";
      document.querySelectorAll("[data-zoom]").forEach((button) => {
        button.classList.toggle("primary", button.dataset.zoom === String(this.activeZoom));
      });
      this.setAxisWindow(this.historyStart, this.historyEnd);
    }

    sessionStart() {
      const session = this.sessions.find((item) => item.id === this.currentSessionId);
      return session ? parseTime(session.started_at) : 0;
    }

    sessionEnd() {
      const session = this.sessions.find((item) => item.id === this.currentSessionId);
      if (!session) return 0;
      return session.ended_at ? parseTime(session.ended_at) : Date.now();
    }

    graphTagIds() {
      return [...new Set(this.graphs.flatMap((graph) =>
        graph.series.map((series) => series.tag_id)
      ))];
    }

    clearMeasurements() {
      this.pointsByTag.clear();
      this.seenIds.clear();
      this.lastCursor = 0;
      this.lastMeasurementAt = 0;
      for (const chart of this.charts.values()) {
        chart.data.datasets.forEach((dataset) => { dataset.data = []; });
        chart.update("none");
      }
    }

    updateFreshness() {
      const element = $("#chart-freshness");
      if (this.mode !== "live") {
        element.textContent = "Historical view";
        element.classList.remove("stale");
        return;
      }
      if (!this.logger?.active_session) {
        element.textContent = "Waiting for acquisition";
        element.classList.add("stale");
        return;
      }
      const stale = this.lastMeasurementAt
        && Date.now() - this.lastMeasurementAt > STALE_AFTER_MS;
      if (stale) {
        element.textContent = `Data stale: no update for ${Math.round(
          (Date.now() - this.lastMeasurementAt) / 1000
        )}s`;
        element.classList.add("stale");
      } else if (this.socket?.readyState === WebSocket.OPEN) {
        element.textContent = "Realtime connected";
        element.classList.remove("stale");
      }
    }
  }

  window.ChartVisualization = {
    initialize(options) {
      return new ChartView(options);
    }
  };
})();
