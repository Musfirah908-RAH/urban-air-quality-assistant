(function () {
  "use strict";

  const SECTION_META = {
    routines: {
      title: "Low-Emission Daily Routines",
      subtitle: "Ventilation windows, outdoor timing, commute adjustments, and low-smoke cooking",
    },
    indoor: {
      title: "Indoor Air Quality Hacks",
      subtitle: "Practical room-level steps, sealing drafts, exhaust habits, and DIY filtration",
    },
    sustainable: {
      title: "Sustainable Alternatives",
      subtitle: "Cleaner transport, household energy choices, and community smog prevention",
    },
  };

  const STORAGE_KEY = "uaqa_completed_actions_v1";

  const state = {
    kb: null,
    activeFilter: "all",
    currentPlanResponse: null,
    completedIds: loadCompletedIds(),
  };

  const els = {
    form: document.getElementById("assistant-form"),
    locationInput: document.getElementById("location-input"),
    locationError: document.getElementById("location-error"),
    presetChips: document.getElementById("city-presets"),
    scenarioPresets: document.getElementById("scenario-presets"),
    sensitiveCheckbox: document.getElementById("sensitive-checkbox"),
    generateBtn: document.getElementById("generate-btn"),
    engineStatusPill: document.getElementById("engine-status-pill"),
    engineStatusText: document.getElementById("engine-status-text"),
    resultsSection: document.getElementById("results-section"),
    resultSeverityBadge: document.getElementById("result-severity-badge"),
    resultModeBadge: document.getElementById("result-mode-badge"),
    resultModeNote: document.getElementById("result-mode-note"),
    resultsHeadline: document.getElementById("results-heading"),
    resultSummaryText: document.getElementById("result-summary-text"),
    resultVentilation: document.getElementById("result-ventilation"),
    resultLocationContext: document.getElementById("result-location-context"),
    sectionsContainer: document.getElementById("sections-container"),
    progressText: document.getElementById("checklist-progress-text"),
    progressFill: document.getElementById("checklist-progress-fill"),
    copyPlanBtn: document.getElementById("copy-plan-btn"),
    printPlanBtn: document.getElementById("print-plan-btn"),
    actionFeedback: document.getElementById("action-feedback"),
    tabButtons: Array.from(document.querySelectorAll(".tab-btn")),
  };

  function loadCompletedIds() {
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      return new Set(Array.isArray(parsed) ? parsed : []);
    } catch {
      return new Set();
    }
  }

  function saveCompletedIds() {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(Array.from(state.completedIds)));
    } catch {
      // Ignore storage quota or private-mode errors
    }
  }

  function announce(message) {
    if (!els.actionFeedback) return;
    els.actionFeedback.textContent = message;
  }

  async function loadKnowledgeBase() {
    if (state.kb) return state.kb;
    const response = await fetch("./data/recommendations.json");
    if (!response.ok) {
      throw new Error("Could not load local recommendations dataset.");
    }
    state.kb = await response.json();
    return state.kb;
  }

  async function checkBackendHealth() {
    try {
      const response = await fetch("/api/health", { cache: "no-store" });
      if (!response.ok) throw new Error("Health check failed");
      const health = await response.json();
      els.engineStatusPill.dataset.mode = health.mode || "fallback";
      if (health.genaiConfigured) {
        els.engineStatusText.textContent = `Live GenAI Mode (${health.model || "Gemini"})`;
      } else {
        els.engineStatusText.textContent = "Demo / Fallback Mode";
      }
    } catch {
      els.engineStatusPill.dataset.mode = "fallback";
      els.engineStatusText.textContent = "Demo / Fallback Mode";
    }
  }

  function getFormValues() {
    const profileInput = els.form.querySelector('input[name="profile"]:checked');
    const severityInput = els.form.querySelector('input[name="severity"]:checked');
    return {
      location: els.locationInput.value.trim(),
      profile: profileInput ? profileInput.value : "family",
      severity: severityInput ? severityInput.value : "poor",
      sensitiveGroup: els.sensitiveCheckbox.checked,
    };
  }

  function syncPresetChips(locationText) {
    const normalized = locationText.trim().toLowerCase();
    const buttons = els.presetChips.querySelectorAll(".chip-btn");
    buttons.forEach((btn) => {
      const city = (btn.dataset.city || "").toLowerCase();
      btn.setAttribute("aria-pressed", normalized === city ? "true" : "false");
    });
  }

  function syncScenarioButtons(values) {
    if (!els.scenarioPresets) return;
    const buttons = els.scenarioPresets.querySelectorAll(".scenario-btn");
    buttons.forEach((btn) => {
      const matches =
        values.location.toLowerCase() === (btn.dataset.location || "").toLowerCase() &&
        values.profile === btn.dataset.profile &&
        values.severity === btn.dataset.severity &&
        String(values.sensitiveGroup) === btn.dataset.sensitive;
      btn.setAttribute("aria-pressed", matches ? "true" : "false");
    });
  }

  function showLocationError(message) {
    els.locationError.textContent = message;
    els.locationError.hidden = false;
    els.locationInput.setAttribute("aria-invalid", "true");
    els.locationInput.focus();
  }

  function clearLocationError() {
    els.locationError.textContent = "";
    els.locationError.hidden = true;
    els.locationInput.removeAttribute("aria-invalid");
  }

  function validateLocation(location) {
    try {
      window.UrbanAirEngine.sanitizeLocation(location);
      clearLocationError();
      return true;
    } catch (err) {
      showLocationError(err.message || "Please enter a valid city or neighborhood name.");
      return false;
    }
  }

  async function fetchPlan(requestPayload) {
    try {
      const response = await fetch("/api/recommendations", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(requestPayload),
      });
      if (response.ok) {
        return await response.json();
      }
      if (response.status === 400) {
        const errBody = await response.json().catch(() => ({}));
        const err = new Error(errBody.error || "Invalid input.");
        err.isValidationError = true;
        throw err;
      }
    } catch (err) {
      if (err && err.isValidationError) {
        throw err;
      }
      // Fall back to client-side demo engine when backend is absent
    }
    const kb = await loadKnowledgeBase();
    return window.UrbanAirEngine.generateClientFallbackPlan(requestPayload, kb);
  }

  function updateChecklistProgress() {
    const response = state.currentPlanResponse;
    if (!response) return;
    const allItems = [
      ...response.data.sections.routines,
      ...response.data.sections.indoor,
      ...response.data.sections.sustainable,
    ];
    const total = allItems.length;
    const completed = allItems.filter((item) => state.completedIds.has(item.id)).length;
    const pct = total > 0 ? Math.round((completed / total) * 100) : 0;

    els.progressText.textContent = `${completed} of ${total} actions completed today`;
    els.progressFill.style.width = `${pct}%`;
    return { completed, total };
  }

  function createRecommendationCard(item) {
    const card = document.createElement("article");
    const isDone = state.completedIds.has(item.id);
    card.className = "rec-card" + (item.priority === "high" ? " is-priority" : "") + (isDone ? " is-done" : "");

    const topRow = document.createElement("div");
    topRow.className = "rec-card-top";

    const label = document.createElement("label");
    label.className = "rec-check-label";

    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = isDone;
    checkbox.setAttribute("aria-label", `Mark "${item.title}" as completed`);
    checkbox.addEventListener("change", () => {
      if (checkbox.checked) {
        state.completedIds.add(item.id);
        card.classList.add("is-done");
      } else {
        state.completedIds.delete(item.id);
        card.classList.remove("is-done");
      }
      saveCompletedIds();
      const counts = updateChecklistProgress();
      if (counts) {
        const verb = checkbox.checked ? "Completed" : "Unchecked";
        announce(`${verb} "${item.title}". ${counts.completed} of ${counts.total} actions completed today.`);
      }
    });

    const titleSpan = document.createElement("span");
    titleSpan.className = "rec-title";
    titleSpan.textContent = item.title;

    label.appendChild(checkbox);
    label.appendChild(titleSpan);

    const meta = document.createElement("div");
    meta.className = "rec-meta";

    if (item.priority === "high") {
      const priorityBadge = document.createElement("span");
      priorityBadge.className = "priority-badge";
      priorityBadge.textContent = "Priority Protection";
      meta.appendChild(priorityBadge);
    }

    if (item.timingOrEffort) {
      const timingBadge = document.createElement("span");
      timingBadge.className = "timing-badge";
      timingBadge.textContent = item.timingOrEffort;
      meta.appendChild(timingBadge);
    }

    topRow.appendChild(label);
    topRow.appendChild(meta);

    const actionPara = document.createElement("p");
    actionPara.className = "rec-action";
    actionPara.textContent = item.action;

    const whyBox = document.createElement("div");
    whyBox.className = "why-box";
    const whyStrong = document.createElement("strong");
    whyStrong.textContent = "Why This Helps: ";
    whyBox.appendChild(whyStrong);
    whyBox.appendChild(document.createTextNode(item.whyThisHelps));

    card.appendChild(topRow);
    card.appendChild(actionPara);
    card.appendChild(whyBox);
    return card;
  }

  function renderPlan(planResponse) {
    state.currentPlanResponse = planResponse;
    const { mode, modeLabel, model, fallbackReason, data } = planResponse;

    els.resultSeverityBadge.dataset.severity = data.severity.id;
    els.resultSeverityBadge.textContent = `${data.severity.label} • ${data.severity.aqiRange}`;

    els.resultModeBadge.dataset.mode = mode;
    els.resultModeBadge.textContent =
      mode === "gemini"
        ? `${modeLabel || "Live GenAI Mode"} (${model || "Gemini"})`
        : (modeLabel || "Demo / Fallback Mode");

    els.resultModeNote.textContent =
      mode === "gemini"
        ? "Tailored dynamically using configured GenAI service with schema validation."
        : (fallbackReason || "Built-in offline engine active (no API key required).");

    els.resultsHeadline.textContent = data.headline;
    els.resultSummaryText.textContent = data.summary;
    els.resultVentilation.textContent = data.ventilationWindow;
    els.resultLocationContext.textContent = data.locationContext;

    renderSections();
    updateChecklistProgress();
  }

  function renderSections() {
    if (!state.currentPlanResponse) return 0;
    const { sections } = state.currentPlanResponse.data;
    els.sectionsContainer.innerHTML = "";

    const keysToRender =
      state.activeFilter === "all" ? ["routines", "indoor", "sustainable"] : [state.activeFilter];

    let renderedCount = 0;
    for (const key of keysToRender) {
      const items = sections[key] || [];
      renderedCount += items.length;
      const meta = SECTION_META[key];

      const sectionEl = document.createElement("section");
      sectionEl.className = "rec-section";
      sectionEl.setAttribute("aria-labelledby", `section-heading-${key}`);

      const header = document.createElement("div");
      header.className = "section-header";

      const heading = document.createElement("h3");
      heading.id = `section-heading-${key}`;
      heading.textContent = `${meta.title} (${items.length})`;

      const subtitle = document.createElement("p");
      subtitle.className = "section-subtitle";
      subtitle.textContent = meta.subtitle;

      header.appendChild(heading);
      header.appendChild(subtitle);

      const list = document.createElement("div");
      list.className = "cards-list";
      for (const item of items) {
        list.appendChild(createRecommendationCard(item));
      }

      sectionEl.appendChild(header);
      sectionEl.appendChild(list);
      els.sectionsContainer.appendChild(sectionEl);
    }
    return renderedCount;
  }

  async function handleGenerate(event, customAnnouncement) {
    if (event) event.preventDefault();
    const values = getFormValues();
    syncPresetChips(values.location);
    syncScenarioButtons(values);
    if (!validateLocation(values.location)) return;

    els.resultsSection.setAttribute("aria-busy", "true");
    els.generateBtn.disabled = true;
    els.generateBtn.textContent = "Generating Plan…";

    try {
      const planResponse = await fetchPlan(values);
      renderPlan(planResponse);
      const totalItems =
        planResponse.data.sections.routines.length +
        planResponse.data.sections.indoor.length +
        planResponse.data.sections.sustainable.length;
      announce(
        customAnnouncement ||
          `Updated ${planResponse.data.severity.label} plan for ${planResponse.data.location} with ${totalItems} recommendations.`
      );
    } catch (err) {
      if (err && err.isValidationError) {
        showLocationError(err.message);
      } else {
        els.resultsHeadline.textContent = "Unable to generate plan";
        els.resultSummaryText.textContent = err.message || "Please check your inputs and try again.";
      }
    } finally {
      els.resultsSection.setAttribute("aria-busy", "false");
      els.generateBtn.disabled = false;
      els.generateBtn.textContent = "Generate Tailored Plan";
    }
  }

  function applyScenarioButton(btn) {
    const location = btn.dataset.location || "Lahore";
    const profile = btn.dataset.profile || "family";
    const severity = btn.dataset.severity || "severe";
    const sensitive = btn.dataset.sensitive === "true";

    els.locationInput.value = location;
    const profileRadio = els.form.querySelector(`input[name="profile"][value="${profile}"]`);
    const severityRadio = els.form.querySelector(`input[name="severity"][value="${severity}"]`);
    if (profileRadio) profileRadio.checked = true;
    if (severityRadio) severityRadio.checked = true;
    els.sensitiveCheckbox.checked = sensitive;

    clearLocationError();
    handleGenerate(null, `Applied ${btn.textContent.trim()} scenario for ${location}.`);
  }

  function buildPlainTextPlan(planResponse) {
    const { data, modeLabel } = planResponse;
    const lines = [
      `URBAN AIR QUALITY ASSISTANT — ${data.headline}`,
      `Mode: ${modeLabel || "Demo / Fallback Mode"}`,
      `Profile: ${data.profile.label}${data.sensitiveGroup ? " (Sensitive group priority)" : ""}`,
      `Ventilation Window: ${data.ventilationWindow}`,
      `Local Context: ${data.locationContext}`,
      "",
    ];

    for (const key of ["routines", "indoor", "sustainable"]) {
      lines.push(`=== ${SECTION_META[key].title.toUpperCase()} ===`);
      for (const item of data.sections[key]) {
        lines.push(`- ${item.title} [${item.timingOrEffort}]`);
        lines.push(`  Action: ${item.action}`);
        lines.push(`  Why This Helps: ${item.whyThisHelps}`);
      }
      lines.push("");
    }
    return lines.join("\n");
  }

  function initEventListeners() {
    els.form.addEventListener("submit", handleGenerate);

    if (els.scenarioPresets) {
      els.scenarioPresets.addEventListener("click", (event) => {
        const btn = event.target.closest(".scenario-btn");
        if (!btn) return;
        applyScenarioButton(btn);
      });
    }

    els.presetChips.addEventListener("click", (event) => {
      const btn = event.target.closest(".chip-btn");
      if (!btn) return;
      els.locationInput.value = btn.dataset.city || "";
      clearLocationError();
      handleGenerate();
    });

    els.locationInput.addEventListener("input", () => {
      const values = getFormValues();
      syncPresetChips(values.location);
      syncScenarioButtons(values);
      if (values.location) {
        clearLocationError();
      }
    });

    els.form.addEventListener("change", (event) => {
      if (event.target.matches('input[name="profile"], input[name="severity"], #sensitive-checkbox')) {
        handleGenerate();
      }
    });

    els.tabButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        state.activeFilter = btn.dataset.filter || "all";
        els.tabButtons.forEach((tab) => {
          const active = tab === btn;
          tab.classList.toggle("is-active", active);
          tab.setAttribute("aria-pressed", active ? "true" : "false");
        });
        const count = renderSections();
        announce(`Filtered to ${btn.textContent.trim()}: ${count} recommendations shown.`);
      });
    });

    els.copyPlanBtn.addEventListener("click", async () => {
      if (!state.currentPlanResponse) return;
      const text = buildPlainTextPlan(state.currentPlanResponse);
      try {
        await navigator.clipboard.writeText(text);
        els.copyPlanBtn.textContent = "Copied!";
        announce("Action plan copied to clipboard.");
        setTimeout(() => {
          els.copyPlanBtn.textContent = "Copy Plan";
        }, 2000);
      } catch {
        announce("Copy not permitted in this browser context; use Print instead.");
      }
    });

    els.printPlanBtn.addEventListener("click", () => {
      window.print();
    });
  }

  async function init() {
    initEventListeners();
    await Promise.all([checkBackendHealth(), handleGenerate()]);
  }

  document.addEventListener("DOMContentLoaded", init);
})();
