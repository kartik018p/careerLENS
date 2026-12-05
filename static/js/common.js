/**
 * static/js/common.js
 * Shared client utilities: safe DOM escaping, sessionStorage state,
 * anonymous user ID management, and backend health indicator.
 */

const CareerLens = (() => {
  const STORAGE_KEYS = {
    RESUME: "careerlens_resume_v1",
    REPORT: "careerlens_current_report_v1",
    USER_ID: "careerlens_user_id_v1",
    PROGRESS: "careerlens_progress_v1",
  };

  function getOrCreateUserId() {
    let uid = localStorage.getItem(STORAGE_KEYS.USER_ID);
    if (!uid) {
      uid = "usr_" + Math.random().toString(36).slice(2, 10) + Date.now().toString(36);
      localStorage.setItem(STORAGE_KEYS.USER_ID, uid);
    }
    return uid;
  }

  function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function saveResumeState(resumeObj) {
    sessionStorage.setItem(STORAGE_KEYS.RESUME, JSON.stringify(resumeObj));
  }

  function getResumeState() {
    try {
      const raw = sessionStorage.getItem(STORAGE_KEYS.RESUME);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  function clearResumeState() {
    sessionStorage.removeItem(STORAGE_KEYS.RESUME);
  }

  function saveCurrentReport(report) {
    sessionStorage.setItem(STORAGE_KEYS.REPORT, JSON.stringify(report));
    try {
      localStorage.setItem(STORAGE_KEYS.REPORT, JSON.stringify(report));
    } catch {
      // Ignore storage quota errors
    }
  }

  function getCurrentReport() {
    try {
      const raw =
        sessionStorage.getItem(STORAGE_KEYS.REPORT) ||
        localStorage.getItem(STORAGE_KEYS.REPORT);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  function getLocalProgress(reportId) {
    try {
      const raw = localStorage.getItem(STORAGE_KEYS.PROGRESS);
      const map = raw ? JSON.parse(raw) : {};
      return map[reportId] || {};
    } catch {
      return {};
    }
  }

  function saveLocalProgress(reportId, progressObj) {
    try {
      const raw = localStorage.getItem(STORAGE_KEYS.PROGRESS);
      const map = raw ? JSON.parse(raw) : {};
      map[reportId] = progressObj;
      localStorage.setItem(STORAGE_KEYS.PROGRESS, JSON.stringify(map));
    } catch {
      // Ignore storage quota errors
    }
  }

  function showAlert(containerEl, message, type = "info") {
    if (!containerEl) return;
    containerEl.className = `alert alert-${type}`;
    containerEl.textContent = message;
    containerEl.classList.remove("hidden");
  }

  function hideAlert(containerEl) {
    if (!containerEl) return;
    containerEl.classList.add("hidden");
  }

  async function apiFetch(url, options = {}) {
    const response = await fetch(url, options);
    const contentType = response.headers.get("content-type") || "";
    let payload = null;
    if (contentType.includes("application/json")) {
      payload = await response.json();
    } else {
      const text = await response.text();
      payload = { error: text || `Request failed (${response.status})` };
    }
    if (!response.ok) {
      const msg = payload?.error || payload?.message || `HTTP ${response.status}`;
      const err = new Error(msg);
      err.status = response.status;
      err.payload = payload;
      throw err;
    }
    return payload;
  }

  async function refreshHealthStatus() {
    const dot = document.getElementById("headerStatusDot");
    const label = document.getElementById("headerStatusText");
    if (!dot || !label) return;
    try {
      const health = await apiFetch("/api/health");
      const dbOk = Boolean(health.database_connected);
      const aiOk = Boolean(health.gemini_configured);
      if (dbOk && aiOk) {
        dot.className = "status-dot ok";
        label.textContent = "API & DB Ready";
      } else if (aiOk && !dbOk) {
        dot.className = "status-dot warn";
        label.textContent = "AI Ready · DB Offline";
      } else {
        dot.className = "status-dot warn";
        label.textContent = aiOk ? "Limited Mode" : "Gemini Key Needed";
      }
    } catch {
      dot.className = "status-dot warn";
      label.textContent = "Checking Status";
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    refreshHealthStatus();
  });

  return {
    getOrCreateUserId,
    escapeHtml,
    saveResumeState,
    getResumeState,
    clearResumeState,
    saveCurrentReport,
    getCurrentReport,
    getLocalProgress,
    saveLocalProgress,
    showAlert,
    hideAlert,
    apiFetch,
  };
})();
