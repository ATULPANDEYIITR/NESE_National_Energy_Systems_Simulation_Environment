(() => {
  "use strict";

  const $ = (selector) => document.querySelector(selector);
  const state = {
    scenario: null,
    result: null,
    currentScenarioId: null,
    scenarioDirty: false,
    runs: [],
    toastTimer: null
  };
  const number = (value, digits = 1) =>
    Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: digits });
  const formatMwh = (value) => number(value, 1) + " MWh";
  const safeText = (value) => String(value ?? "");
  const palette = {
    renewable: "#67e2bc",
    thermal: "#6eaeff",
    grid: "#aa91ff",
    storage: "#f0bd69",
    unserved: "#ff837f"
  };

  function notify(message, isError = false) {
    const toast = $("#toast");
    toast.textContent = message;
    toast.classList.toggle("error", isError);
    toast.hidden = false;
    window.clearTimeout(state.toastTimer);
    state.toastTimer = window.setTimeout(() => { toast.hidden = true; }, 3600);
  }

  function setStatus(message, type = "") {
    $("#run-status").textContent = message.toUpperCase();
    $("#editor-message").textContent = message;
    $("#editor-message").className = "editor-message" + (type ? " " + type : "");
  }

  function setBusy(busy) {
    $("#run-simulation").disabled = busy;
    $("#validate-scenario").disabled = busy;
    $("#run-simulation").innerHTML = busy
      ? '<span class="button-play">◌</span> Simulating…'
      : '<span class="button-play">▶</span> Run simulation';
  }

  async function readResponse(response) {
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(payload.error || "Request failed with status " + response.status);
    }
    return payload;
  }

  async function loadDemo(run = true) {
    try {
      const response = await fetch("/api/demo", { headers: { Accept: "application/json" } });
      const demo = await readResponse(response);
      $("#scenario-json").value = JSON.stringify(demo, null, 2);
      state.scenario = demo;
      state.currentScenarioId = null;
      state.scenarioDirty = false;
      $("#scenario-description").value = "";
      $("#scenario-name").textContent = demo.name;
      setStatus("Demo scenario loaded", "success");
      if (run) await runSimulation();
    } catch (error) {
      setStatus(error.message, "error");
      notify(error.message, true);
    }
  }

  async function runSimulation() {
    let scenario;
    try {
      scenario = JSON.parse($("#scenario-json").value);
    } catch (error) {
      setStatus("Invalid JSON: " + error.message, "error");
      notify("Fix the JSON syntax before running the model.", true);
      return;
    }

    setBusy(true);
    setStatus("Simulation running");
    try {
      const headers = { "Content-Type": "application/json", Accept: "application/json" };
      if (state.currentScenarioId && !state.scenarioDirty) {
        headers["X-NESE-Scenario-Id"] = state.currentScenarioId;
      }
      const response = await fetch("/api/simulate", {
        method: "POST",
        headers,
        body: JSON.stringify(scenario)
      });
      const result = await readResponse(response);
      state.scenario = scenario;
      state.result = result;
      $("#scenario-name").textContent = result.scenario_name;
      renderResult(result);
      setStatus("Simulation complete · saved run " + result.run_id.slice(0, 8), "success");
      notify("Simulation completed and saved to run history.");
      await loadRunHistory();
    } catch (error) {
      setStatus(error.message, "error");
      notify(error.message, true);
    } finally {
      setBusy(false);
    }
  }

  function setMetric(id, value, suffix = "") {
    const node = $(id);
    node.replaceChildren(document.createTextNode(value));
    if (suffix) {
      const small = document.createElement("small");
      small.textContent = suffix;
      node.append(small);
    }
  }

  function renderResult(result) {
    const s = result.summary;
    setMetric("#metric-reliability", number(s.reliability_pct, 2), "%");
    setMetric("#metric-demand", number(s.demand_mwh, 1), "MWh");
    setMetric("#metric-renewable", number(s.renewable_share_of_served_load_pct, 1), "%");
    setMetric("#metric-cost", number(s.operating_cost, 0));
    setMetric("#metric-emissions", number(s.emissions_t, 1), "t");
    $("#metric-unserved").textContent = formatMwh(s.unserved_energy_mwh) + " unserved";
    $("#metric-renewable-energy").textContent =
      formatMwh(s.renewable_energy_to_load_mwh) + " delivered to load";
    $("#reliability-bar").style.width =
      Math.max(0, Math.min(100, s.reliability_pct)) + "%";

    $("#mix-renewable").textContent = formatMwh(s.renewable_energy_to_load_mwh);
    $("#mix-thermal").textContent = formatMwh(s.thermal_generation_mwh);
    $("#mix-grid").textContent = formatMwh(s.grid_import_mwh);
    $("#mix-storage").textContent = formatMwh(s.unattributed_storage_discharge_mwh);
    $("#mix-curtailed").textContent = formatMwh(s.curtailed_energy_mwh);
    $("#mix-unserved").textContent = formatMwh(s.unserved_energy_mwh);

    const supplied = Math.max(0, s.served_energy_mwh);
    const mix = [
      ["Renewables", s.renewable_energy_to_load_mwh, palette.renewable],
      ["Thermal", s.thermal_generation_mwh, palette.thermal],
      ["Grid", s.grid_import_mwh, palette.grid],
      ["Unattributed battery", s.unattributed_storage_discharge_mwh, palette.storage]
    ];
    const visual = $("#mix-visual");
    visual.replaceChildren();
    mix.forEach(([label, value, color]) => {
      const wrap = document.createElement("div");
      const title = document.createElement("div");
      title.className = "mix-bar-label";
      const labelSpan = document.createElement("span");
      labelSpan.textContent = label;
      const valueSpan = document.createElement("strong");
      valueSpan.textContent = formatMwh(value);
      title.append(labelSpan, valueSpan);
      const track = document.createElement("div");
      track.className = "mix-track";
      const segment = document.createElement("span");
      segment.className = "mix-segment";
      segment.style.width = (supplied > 0 ? Math.max(0, value / supplied * 100) : 0) + "%";
      segment.style.background = color;
      track.append(segment);
      wrap.append(title, track);
      visual.append(wrap);
    });

    $("#insight-balance").textContent =
      Number(s.maximum_absolute_balance_error_mw).toExponential(2) + " MW";
    $("#insight-soc").textContent = formatMwh(s.final_storage_soc_mwh);
    $("#insight-served").textContent = formatMwh(s.served_energy_mwh);
    $("#insight-intensity").textContent =
      number(s.served_energy_mwh > 0 ? s.emissions_t / s.served_energy_mwh : 0, 3) + " t/MWh";
    $("#insight-peak-shortfall").textContent = number(s.peak_unserved_mw, 1) + " MW";
    $("#insight-shortage-hours").textContent = s.hours_with_unserved_load + " / " + s.intervals;
    $("#insight-grid-share").textContent = number(s.grid_share_of_served_load_pct, 1) + "%";
    $("#insight-curtailment").textContent = number(s.renewable_curtailment_pct, 1) + "%";

    renderChart(result.hours);
    renderTable(result.hours);
    $("#table-count").textContent = result.hours.length + " INTERVALS";
    $("#export-json").disabled = false;
    $("#export-csv").disabled = false;
  }

  function renderChart(hours) {
    const container = $("#dispatch-chart");
    if (!hours.length) {
      container.textContent = "No intervals to display.";
      return;
    }
    const width = 760;
    const height = 235;
    const left = 42;
    const right = 12;
    const top = 13;
    const bottom = 28;
    const plotWidth = width - left - right;
    const plotHeight = height - top - bottom;
    const maximum = Math.max(1, ...hours.map((hour) =>
      hour.load_mw + hour.unserved_mw
    ));
    const y = (value) => top + plotHeight - value / maximum * plotHeight;
    const x = (index) => left + (hours.length === 1 ? plotWidth / 2 :
      index / (hours.length - 1) * plotWidth);
    const create = (name, attributes = {}) => {
      const element = document.createElementNS("http://www.w3.org/2000/svg", name);
      Object.entries(attributes).forEach(([key, value]) => element.setAttribute(key, String(value)));
      return element;
    };
    const svg = create("svg", {
      viewBox: "0 0 " + width + " " + height,
      class: "chart-svg",
      role: "img",
      "aria-label": "Hourly supply: renewable energy delivered to load, thermal generation, grid imports and unserved demand."
    });

    for (let step = 0; step <= 4; step += 1) {
      const value = maximum * step / 4;
      const lineY = y(value);
      svg.append(create("line", {
        x1: left, x2: width - right, y1: lineY, y2: lineY, class: "chart-grid-line"
      }));
      const label = create("text", {
        x: left - 9, y: lineY + 3, "text-anchor": "end", class: "chart-axis-label"
      });
      label.textContent = number(value, 0);
      svg.append(label);
    }

    const series = [
      ["renewable_to_load_mw", palette.renewable],
      ["thermal_generation_mw", palette.thermal],
      ["grid_import_mw", palette.grid],
      ["unattributed_storage_discharge_mw", palette.storage],
      ["unserved_mw", palette.unserved]
    ];
    series.forEach(([key, color]) => {
      const path = hours.map((hour, index) =>
        (index === 0 ? "M" : "L") + x(index).toFixed(2) + " " + y(hour[key]).toFixed(2)
      ).join(" ");
      svg.append(create("path", { d: path, class: "chart-line", stroke: color }));
      if (hours.length <= 30) {
        hours.forEach((hour, index) => {
          svg.append(create("circle", {
            cx: x(index), cy: y(hour[key]), r: 2.4, fill: color, class: "chart-point"
          }));
        });
      }
    });

    const labelIndexes = [...new Set([0, Math.floor((hours.length - 1) / 2), hours.length - 1])];
    labelIndexes.forEach((index) => {
      const label = create("text", {
        x: x(index), y: height - 7, "text-anchor": "middle", class: "chart-axis-label"
      });
      label.textContent = safeText(hours[index].label).slice(0, 12);
      svg.append(label);
    });
    container.replaceChildren(svg);
  }

  function renderTable(hours) {
    const body = $("#dispatch-rows");
    body.replaceChildren();
    hours.forEach((hour) => {
      const row = document.createElement("tr");
      const storageNet = hour.storage_discharge_mw - hour.storage_charge_mw;
      const values = [
        [hour.label, ""],
        [number(hour.load_mw), ""],
        [number(hour.renewable_to_load_mw), "positive"],
        [number(hour.thermal_generation_mw), ""],
        [number(hour.grid_import_mw), ""],
        [(storageNet > 0 ? "+" : "") + number(storageNet), storageNet > 0 ? "positive" : ""],
        [number(hour.curtailed_mw), ""],
        [number(hour.unserved_mw), hour.unserved_mw > 0 ? "warning" : ""],
        [number(hour.operating_cost, 0), ""]
      ];
      values.forEach(([value, className]) => {
        const cell = document.createElement("td");
        cell.textContent = safeText(value);
        if (className) cell.className = className;
        row.append(cell);
      });
      body.append(row);
    });
  }

  async function apiJson(url, options = {}) {
    const response = await fetch(url, options);
    return readResponse(response);
  }

  function jsonRequest(method, payload) {
    return {
      method,
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(payload)
    };
  }

  function timestampLabel(value) {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? String(value || "") : date.toLocaleString();
  }

  function actionButton(label, action, id, variant = "button-secondary") {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "button button-small " + variant;
    button.textContent = label;
    button.dataset.action = action;
    button.dataset.id = id;
    return button;
  }

  async function saveCurrentScenario() {
    let scenario;
    try {
      scenario = JSON.parse($("#scenario-json").value);
    } catch (error) {
      setStatus("Invalid JSON: " + error.message, "error");
      return;
    }
    const payload = {
      name: scenario.name || "NESE scenario",
      description: $("#scenario-description").value,
      scenario
    };
    const button = $("#save-scenario");
    button.disabled = true;
    try {
      const record = await apiJson(
        state.currentScenarioId ? "/api/scenarios/" + encodeURIComponent(state.currentScenarioId) : "/api/scenarios",
        jsonRequest(state.currentScenarioId ? "PUT" : "POST", payload)
      );
      state.currentScenarioId = record.id;
      state.scenarioDirty = false;
      state.scenario = scenario;
      $("#scenario-name").textContent = record.name;
      setStatus("Scenario saved to the local library", "success");
      notify("Scenario saved.");
      await loadScenarioLibrary();
    } catch (error) {
      setStatus(error.message, "error");
      notify(error.message, true);
    } finally {
      button.disabled = false;
    }
  }

  function renderScenarioLibrary(items) {
    const container = $("#scenario-library-list");
    container.replaceChildren();
    if (!items.length) {
      const empty = document.createElement("p");
      empty.className = "record-empty";
      empty.textContent = "No saved scenarios match this search.";
      container.append(empty);
      return;
    }
    items.forEach((item) => {
      const card = document.createElement("article");
      card.className = "record-item";
      const copy = document.createElement("div");
      copy.className = "record-copy";
      const title = document.createElement("strong");
      title.textContent = item.name;
      const description = document.createElement("p");
      description.textContent = item.description || "No notes supplied.";
      const meta = document.createElement("small");
      meta.textContent = "Updated " + timestampLabel(item.updated_at);
      copy.append(title, description, meta);
      const actions = document.createElement("div");
      actions.className = "record-actions";
      actions.append(
        actionButton("Load", "load-scenario", item.id, "button-primary"),
        actionButton("Delete", "delete-scenario", item.id)
      );
      card.append(copy, actions);
      container.append(card);
    });
  }

  async function loadScenarioLibrary() {
    const query = $("#scenario-search").value.trim();
    try {
      const result = await apiJson("/api/scenarios?q=" + encodeURIComponent(query) + "&limit=100");
      renderScenarioLibrary(result.items);
    } catch (error) {
      const container = $("#scenario-library-list");
      container.replaceChildren();
      const message = document.createElement("p");
      message.className = "record-empty error";
      message.textContent = error.message;
      container.append(message);
    }
  }

  async function loadSavedScenario(id) {
    try {
      const record = await apiJson("/api/scenarios/" + encodeURIComponent(id));
      $("#scenario-json").value = JSON.stringify(record.scenario, null, 2);
      $("#scenario-description").value = record.description || "";
      state.scenario = record.scenario;
      state.currentScenarioId = record.id;
      state.scenarioDirty = false;
      $("#scenario-name").textContent = record.name;
      setStatus("Loaded saved scenario", "success");
      await runSimulation();
      document.querySelector("#scenario").scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (error) {
      notify(error.message, true);
    }
  }

  async function deleteSavedScenario(id) {
    if (!window.confirm("Delete this saved scenario? Existing simulation runs will be retained.")) return;
    try {
      await apiJson("/api/scenarios/" + encodeURIComponent(id), { method: "DELETE" });
      if (state.currentScenarioId === id) {
        state.currentScenarioId = null;
        state.scenarioDirty = true;
      }
      notify("Saved scenario deleted. Existing runs were retained.");
      await loadScenarioLibrary();
      await loadRunHistory();
    } catch (error) {
      notify(error.message, true);
    }
  }

  function populateRunSelectors(items) {
    const first = $("#compare-run-a");
    const second = $("#compare-run-b");
    const previousFirst = first.value;
    const previousSecond = second.value;
    [first, second].forEach((select) => {
      select.replaceChildren();
      const placeholder = document.createElement("option");
      placeholder.value = "";
      placeholder.textContent = "Choose a saved run";
      select.append(placeholder);
      items.forEach((item) => {
        const option = document.createElement("option");
        option.value = item.id;
        option.textContent = item.scenario_name + " · " + timestampLabel(item.created_at);
        select.append(option);
      });
    });
    first.value = items.some((item) => item.id === previousFirst) ? previousFirst : (items[0]?.id || "");
    second.value = items.some((item) => item.id === previousSecond) ? previousSecond : (items[1]?.id || "");
    $("#compare-runs").disabled = items.length < 2 || !first.value || !second.value || first.value === second.value;
  }

  function renderRunHistory(items) {
    const container = $("#run-history-list");
    container.replaceChildren();
    if (!items.length) {
      const empty = document.createElement("p");
      empty.className = "record-empty";
      empty.textContent = "No simulation runs have been saved yet.";
      container.append(empty);
    } else {
      items.forEach((item) => {
        const card = document.createElement("article");
        card.className = "record-item";
        const copy = document.createElement("div");
        copy.className = "record-copy";
        const title = document.createElement("strong");
        title.textContent = item.scenario_name;
        const summary = document.createElement("p");
        summary.textContent = "Reliability " + number(item.summary.reliability_pct, 2) +
          "% · Cost " + number(item.summary.operating_cost, 0) +
          " · " + item.summary.intervals + " intervals";
        const meta = document.createElement("small");
        meta.textContent = timestampLabel(item.created_at) + " · " + item.id.slice(0, 8);
        copy.append(title, summary, meta);
        const actions = document.createElement("div");
        actions.className = "record-actions";
        actions.append(actionButton("View", "view-run", item.id));
        card.append(copy, actions);
        container.append(card);
      });
    }
    populateRunSelectors(items);
  }

  async function loadRunHistory() {
    const query = $("#run-search").value.trim();
    try {
      const result = await apiJson("/api/runs?q=" + encodeURIComponent(query) + "&limit=100");
      state.runs = result.items;
      renderRunHistory(result.items);
    } catch (error) {
      const container = $("#run-history-list");
      container.replaceChildren();
      const message = document.createElement("p");
      message.className = "record-empty error";
      message.textContent = error.message;
      container.append(message);
    }
  }

  async function viewSavedRun(id) {
    try {
      const record = await apiJson("/api/runs/" + encodeURIComponent(id));
      state.scenario = record.scenario;
      state.currentScenarioId = record.scenario_id;
      state.scenarioDirty = false;
      state.result = record.result;
      $("#scenario-json").value = JSON.stringify(record.scenario, null, 2);
      $("#scenario-description").value = "";
      $("#scenario-name").textContent = record.scenario_name;
      renderResult(record.result);
      setStatus("Loaded saved simulation run", "success");
      document.querySelector("#overview").scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (error) {
      notify(error.message, true);
    }
  }

  function renderComparison(result) {
    const container = $("#compare-results");
    container.replaceChildren();
    const heading = document.createElement("p");
    heading.className = "compare-heading";
    heading.textContent = result.runs[0].scenario_name + " compared with " + result.runs[1].scenario_name;
    container.append(heading);
    const table = document.createElement("table");
    table.className = "compare-table";
    const thead = document.createElement("thead");
    const header = document.createElement("tr");
    ["Metric", "Run A", "Run B", "Change (B − A)"].forEach((label) => {
      const cell = document.createElement("th");
      cell.textContent = label;
      header.append(cell);
    });
    thead.append(header);
    const tbody = document.createElement("tbody");
    result.metrics.forEach((metric) => {
      const row = document.createElement("tr");
      [metric.label, number(metric.first, 2) + " " + metric.unit,
        number(metric.second, 2) + " " + metric.unit,
        (metric.delta > 0 ? "+" : "") + number(metric.delta, 2) + " " + metric.unit
      ].forEach((value) => {
        const cell = document.createElement("td");
        cell.textContent = value;
        row.append(cell);
      });
      tbody.append(row);
    });
    table.append(thead, tbody);
    const note = document.createElement("small");
    note.className = "compare-note";
    note.textContent = "Positive and negative changes are arithmetic differences; interpret them according to each metric.";
    container.append(table, note);
  }

  async function compareSelectedRuns() {
    const first = $("#compare-run-a").value;
    const second = $("#compare-run-b").value;
    if (!first || !second || first === second) {
      notify("Choose two different simulation runs.", true);
      return;
    }
    try {
      const result = await apiJson("/api/compare", jsonRequest("POST", { run_ids: [first, second] }));
      renderComparison(result);
    } catch (error) {
      notify(error.message, true);
    }
  }

  function downloadFile(content, filename, type) {
    const url = URL.createObjectURL(new Blob([content], { type }));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    document.body.append(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function exportCsv() {
    if (!state.result) return;
    const rows = state.result.hours;
    const headings = ["label", "load_mw", "solar_mw", "wind_mw",
      "renewable_generation_mw", "renewable_to_load_mw", "generator_dispatch_mw",
      "thermal_generation_mw", "grid_import_mw", "storage_charge_mw",
      "storage_discharge_mw", "unattributed_storage_discharge_mw", "storage_soc_mwh", "curtailed_mw",
      "unserved_mw", "operating_cost", "emissions_t", "balance_error_mw"];
    const quote = (value) => '"' + String(value ?? "").replaceAll('"', '""') + '"' ;
    const csv = [headings.join(","), ...rows.map((row) =>
      headings.map((key) => quote(key === "generator_dispatch_mw"
        ? JSON.stringify(row[key]) : row[key])).join(","))].join("\n");
    downloadFile(csv, "nese-dispatch.csv", "text/csv;charset=utf-8");
  }

  $("#run-simulation").addEventListener("click", runSimulation);
  $("#save-scenario").addEventListener("click", saveCurrentScenario);
  $("#refresh-scenarios").addEventListener("click", loadScenarioLibrary);
  $("#refresh-runs").addEventListener("click", loadRunHistory);
  $("#scenario-search").addEventListener("input", loadScenarioLibrary);
  $("#run-search").addEventListener("input", loadRunHistory);
  $("#compare-run-a").addEventListener("change", () => {
    $("#compare-runs").disabled = !$("#compare-run-a").value ||
      !$("#compare-run-b").value || $("#compare-run-a").value === $("#compare-run-b").value;
  });
  $("#compare-run-b").addEventListener("change", () => {
    $("#compare-runs").disabled = !$("#compare-run-a").value ||
      !$("#compare-run-b").value || $("#compare-run-a").value === $("#compare-run-b").value;
  });
  $("#compare-runs").addEventListener("click", compareSelectedRuns);
  $("#scenario-library-list").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action]");
    if (!button) return;
    if (button.dataset.action === "load-scenario") loadSavedScenario(button.dataset.id);
    if (button.dataset.action === "delete-scenario") deleteSavedScenario(button.dataset.id);
  });
  $("#run-history-list").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action='view-run']");
    if (button) viewSavedRun(button.dataset.id);
  });
  $("#validate-scenario").addEventListener("click", runSimulation);
  $("#reset-demo").addEventListener("click", () => loadDemo(true));
  $("#format-json").addEventListener("click", () => {
    try {
      $("#scenario-json").value = JSON.stringify(JSON.parse($("#scenario-json").value), null, 2);
      setStatus("JSON formatted", "success");
    } catch (error) {
      setStatus("Invalid JSON: " + error.message, "error");
    }
  });
  $("#export-json").addEventListener("click", () => {
    if (state.result) downloadFile(JSON.stringify(state.result, null, 2), "nese-result.json", "application/json");
  });
  $("#export-csv").addEventListener("click", exportCsv);
  $("#scenario-json").addEventListener("input", () => {
    state.result = null;
    state.scenarioDirty = true;
    $("#export-json").disabled = true;
    $("#export-csv").disabled = true;
    $("#editor-message").textContent = "Input changed. Run the simulation to refresh results.";
    $("#editor-message").className = "editor-message";
  });

  loadDemo(true);
  loadScenarioLibrary();
  loadRunHistory();
})();
