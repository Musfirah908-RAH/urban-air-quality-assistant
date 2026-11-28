/**
 * Client-side fallback recommendation engine.
 * Used automatically when running without the Python backend (e.g., static hosting)
 * or if the API endpoint is unreachable.
 */
(function (globalScope) {
  "use strict";

  const CATEGORIES = ["routines", "indoor", "sustainable"];
  const UNSAFE_LOCATION_RE = /[<>`{}\[\]\x00-\x1f\x7f]/;

  function sanitizeLocation(rawLocation) {
    if (typeof rawLocation !== "string") {
      throw new Error("Please enter a valid city or neighborhood.");
    }
    if (UNSAFE_LOCATION_RE.test(rawLocation)) {
      throw new Error("Location contains unsupported special characters.");
    }
    const cleaned = rawLocation.replace(/\s+/g, " ").trim();
    if (!cleaned) {
      throw new Error("Please enter a city or neighborhood.");
    }
    if (cleaned.length > 120) {
      throw new Error("Location must be 120 characters or fewer.");
    }
    const alnumCount = (cleaned.match(/[a-zA-Z0-9\u00C0-\u024F]/g) || []).length;
    if (alnumCount < 2) {
      throw new Error("Please enter a valid city or neighborhood name.");
    }
    return cleaned;
  }

  function matchCityPreset(location, cityPresets) {
    const normalized = String(location || "").trim().toLowerCase();
    if (!normalized) return null;
    return (
      cityPresets.find(
        (preset) =>
          preset.id.toLowerCase() === normalized ||
          normalized.includes(preset.name.toLowerCase())
      ) || null
    );
  }

  function generateClientFallbackPlan(request, kb) {
    const location = sanitizeLocation(request.location);
    const profileId = String(request.profile || "").trim().toLowerCase();
    const severityId = String(request.severity || "").trim().toLowerCase();
    const sensitiveGroup = Boolean(request.sensitiveGroup);

    const profileMeta = kb.profiles.find((p) => p.id === profileId);
    const severityMeta = kb.severities.find((s) => s.id === severityId);
    if (!profileMeta || !severityMeta) {
      throw new Error("Invalid profile or severity selection.");
    }

    const preset = matchCityPreset(location, kb.cityPresets);
    const locationContext = preset
      ? preset.winterContext
      : `Tailored for ${location}. Urban street canyons, morning traffic, and cool winter air can trap ground-level smog near homes and transit corridors.`;

    const sections = { routines: [], indoor: [], sustainable: [] };

    for (const item of kb.recommendations) {
      if (!item.profiles.includes(profileId) || !item.severities.includes(severityId)) {
        continue;
      }
      sections[item.category].push({
        id: item.id,
        title: item.title,
        action: item.action,
        timingOrEffort: item.timingOrEffort,
        whyThisHelps: item.whyThisHelps,
        priority: sensitiveGroup && item.sensitiveBoost ? "high" : "standard",
      });
    }

    for (const cat of CATEGORIES) {
      sections[cat].sort((a, b) => {
        if (a.priority !== b.priority) return a.priority === "high" ? -1 : 1;
        return a.title.localeCompare(b.title);
      });
      sections[cat] = sections[cat].slice(0, 4);
    }

    const sensitiveNote = sensitiveGroup
      ? " Priority protections are highlighted for sensitive household members (children, older adults, or asthma)."
      : "";

    return {
      mode: "fallback",
      modeLabel: "Demo / Fallback Mode",
      model: null,
      fallbackReason: "Built-in browser demo mode active (offline / static fallback).",
      data: {
        location,
        locationContext,
        profile: profileMeta,
        severity: severityMeta,
        sensitiveGroup,
        headline: `${severityMeta.label} (${severityMeta.aqiRange}) guidance for ${location}`,
        summary: `${severityMeta.summary}${sensitiveNote}`,
        ventilationWindow: severityMeta.ventilationWindow,
        sections,
      },
    };
  }

  globalScope.UrbanAirEngine = {
    generateClientFallbackPlan,
    matchCityPreset,
    sanitizeLocation,
  };
})(window);
