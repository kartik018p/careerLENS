/**
 * static/js/history.js
 * Manages saved analysis history listing, reopening in dashboard,
 * JSON/PDF downloads, individual deletion, and full user data deletion.
 */

document.addEventListener("DOMContentLoaded", async () => {
  const historyAlert = document.getElementById("historyAlert");
  const historyUserBadge = document.getElementById("historyUserBadge");
  const historyLoading = document.getElementById("historyLoading");
  const historyEmpty = document.getElementById("historyEmpty");
  const historyTableWrap = document.getElementById("historyTableWrap");
  const historyTableBody = document.getElementById("historyTableBody");
  const deleteAllDataBtn = document.getElementById("deleteAllDataBtn");

  const userId = CareerLens.getOrCreateUserId();
  historyUserBadge.textContent = `Session ID: ${userId}`;

  async function loadHistory() {
    historyLoading.classList.remove("hidden");
    historyEmpty.classList.add("hidden");
    historyTableWrap.classList.add("hidden");

    try {
      const res = await CareerLens.apiFetch(`/api/history?user_id=${encodeURIComponent(userId)}`);
      const items = res.items || [];
      historyLoading.classList.add("hidden");

      if (items.length === 0) {
        historyEmpty.classList.remove("hidden");
        return;
      }

      historyTableBody.innerHTML = "";
      items.forEach((item) => {
        const tr = document.createElement("tr");
        const dateStr = item.generated_at ? new Date(item.generated_at).toLocaleString() : "—";
        const rid = encodeURIComponent(item.report_id);

        tr.innerHTML = `
          <td><strong>${CareerLens.escapeHtml(item.target_role)}</strong><br/>
              <span style="font-size:0.78rem; color:var(--text-muted);">${CareerLens.escapeHtml(item.report_id)}</span>
          </td>
          <td>${CareerLens.escapeHtml(dateStr)}</td>
          <td><strong>${CareerLens.escapeHtml(item.alignment_score)}%</strong></td>
          <td>
            <span class="badge badge-matched">${item.matched_count} M</span>
            <span class="badge badge-partial">${item.partial_count} P</span>
            <span class="badge badge-missing">${item.missing_count} X</span>
          </td>
          <td>
            <div style="display:flex; gap:6px; flex-wrap:wrap;">
              <a href="/dashboard?report_id=${rid}" class="btn btn-primary btn-sm">Open</a>
              <a href="/api/reports/${rid}/json" class="btn btn-secondary btn-sm">JSON</a>
              <a href="/api/reports/${rid}/pdf" class="btn btn-secondary btn-sm">PDF</a>
              <button type="button" class="btn btn-danger btn-sm delete-item-btn" data-report-id="${CareerLens.escapeHtml(item.report_id)}">Delete</button>
            </div>
          </td>
        `;
        historyTableBody.appendChild(tr);
      });

      historyTableBody.querySelectorAll(".delete-item-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const rid = btn.dataset.reportId;
          if (!confirm("Delete this saved analysis and its roadmap progress permanently?")) return;
          try {
            await CareerLens.apiFetch(`/api/history/${encodeURIComponent(rid)}`, {
              method: "DELETE",
            });
            CareerLens.showAlert(historyAlert, "Saved analysis deleted.", "success");
            await loadHistory();
          } catch (err) {
            CareerLens.showAlert(historyAlert, err.message || "Failed to delete analysis.", "error");
          }
        });
      });

      historyTableWrap.classList.remove("hidden");
    } catch (err) {
      historyLoading.classList.add("hidden");
      CareerLens.showAlert(
        historyAlert,
        err.message || "Could not load history (MongoDB may be offline).",
        "warning"
      );
    }
  }

  deleteAllDataBtn.addEventListener("click", async () => {
    if (
      !confirm(
        "Permanently delete your profile, all saved analyses, and all roadmap progress for this session?"
      )
    ) {
      return;
    }
    try {
      await CareerLens.apiFetch(`/api/auth/user/${encodeURIComponent(userId)}`, {
        method: "DELETE",
      });
      localStorage.removeItem("careerlens_current_report_v1");
      localStorage.removeItem("careerlens_progress_v1");
      sessionStorage.removeItem("careerlens_current_report_v1");
      CareerLens.showAlert(
        historyAlert,
        "All saved analyses and associated personal records have been permanently deleted.",
        "success"
      );
      await loadHistory();
    } catch (err) {
      CareerLens.showAlert(historyAlert, err.message || "Could not delete user data.", "error");
    }
  });

  await loadHistory();
});
