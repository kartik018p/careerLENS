/**
 * static/js/dashboard.js
 * Renders the CareerLens Analytics Dashboard:
 * - KPI metrics & transparent Python score breakdown
 * - 3 Chart.js visualizations (Distribution Doughnut, Category Bar, Priority Bar)
 * - Filterable Skill Analysis Table
 * - Interactive Expandable Learning Roadmap with persistent topic tracking
 * - JSON/PDF exports & consent-based Save to History
 */

document.addEventListener("DOMContentLoaded", async () => {
  const dashTitle = document.getElementById("dashTitle");
  const dashSubtitle = document.getElementById("dashSubtitle");
  const dashActions = document.getElementById("dashActions");
  const dashAlert = document.getElementById("dashAlert");
  const dashEmptyState = document.getElementById("dashEmptyState");
  const dashContent = document.getElementById("dashContent");

  const downloadJsonBtn = document.getElementById("downloadJsonBtn");
  const downloadPdfBtn = document.getElementById("downloadPdfBtn");
  const saveHistoryBtn = document.getElementById("saveHistoryBtn");

  const kpiScore = document.getElementById("kpiScore");
  const kpiMatched = document.getElementById("kpiMatched");
  const kpiPartial = document.getElementById("kpiPartial");
  const kpiMissing = document.getElementById("kpiMissing");

  const overallSummaryText = document.getElementById("overallSummaryText");
  const scoreDisclaimerBox = document.getElementById("scoreDisclaimerBox");
  const formulaSummaryText = document.getElementById("formulaSummaryText");
  const scoreBreakdownBody = document.getElementById("scoreBreakdownBody");

  const skillFilterBar = document.getElementById("skillFilterBar");
  const skillTableBody = document.getElementById("skillTableBody");

  const roadmapContainer = document.getElementById("roadmapContainer");
  const roadmapProgressPct = document.getElementById("roadmapProgressPct");
  const roadmapProgressBar = document.getElementById("roadmapProgressBar");

  const recommendationsList = document.getElementById("recommendationsList");
  const limitationsList = document.getElementById("limitationsList");
  const resumeProfileSummary = document.getElementById("resumeProfileSummary");

  let activeReport = null;
  let isSavedToDb = false;
  let allAssessments = [];
  let completedTopics = {};
  let chartInstances = [];

  // Check if ?report_id= is provided in URL (e.g., reopened from History)
  const urlParams = new URLSearchParams(window.location.search);
  const queryReportId = urlParams.get("report_id");

  if (queryReportId) {
    try {
      const fetched = await CareerLens.apiFetch(`/api/history/${encodeURIComponent(queryReportId)}`);
      if (fetched && fetched.report_data) {
        activeReport = fetched.report_data;
        isSavedToDb = true;
        CareerLens.saveCurrentReport({ report: activeReport, saved_to_db: true });
      }
    } catch (err) {
      CareerLens.showAlert(dashAlert, err.message || "Could not load saved report.", "error");
    }
  } else {
    const stored = CareerLens.getCurrentReport();
    if (stored && stored.report) {
      activeReport = stored.report;
      isSavedToDb = Boolean(stored.saved_to_db);
      if (stored.persistence_note && !isSavedToDb) {
        CareerLens.showAlert(dashAlert, stored.persistence_note, "info");
      }
    }
  }

  if (!activeReport) {
    dashEmptyState.classList.remove("hidden");
    return;
  }

  const reportId = activeReport.report_metadata?.report_id || "report";

  // Load saved roadmap progress (MongoDB if saved, else localStorage)
  completedTopics = CareerLens.getLocalProgress(reportId);
  if (isSavedToDb) {
    try {
      const progRes = await CareerLens.apiFetch(`/api/roadmap/${encodeURIComponent(reportId)}/progress`);
      if (progRes && progRes.completed_topics) {
        completedTopics = progRes.completed_topics;
        CareerLens.saveLocalProgress(reportId, completedTopics);
      }
    } catch {
      // Keep local progress if DB unreachable
    }
  }

  dashContent.classList.remove("hidden");
  dashActions.classList.remove("hidden");
  updateSaveButtonState();

  function updateSaveButtonState() {
    if (isSavedToDb) {
      saveHistoryBtn.textContent = "Saved in History";
      saveHistoryBtn.disabled = true;
    } else {
      saveHistoryBtn.textContent = "Save to History";
      saveHistoryBtn.disabled = false;
    }
  }

  function renderOverview() {
    const meta = activeReport.report_metadata || {};
    const overall = activeReport.overall_analysis || {};
    dashTitle.textContent = `${meta.target_role || "Target Role"} — Alignment Dashboard`;
    dashSubtitle.textContent = `Report ID: ${meta.report_id || "—"} · Generated ${
      meta.generated_at ? new Date(meta.generated_at).toLocaleString() : ""
    }`;

    kpiScore.textContent = `${overall.alignment_score ?? 0}%`;
    kpiMatched.textContent = String(overall.matched_count ?? 0);
    kpiPartial.textContent = String(overall.partial_count ?? 0);
    kpiMissing.textContent = String(overall.missing_count ?? 0);

    overallSummaryText.textContent = overall.summary || "";
    scoreDisclaimerBox.textContent = overall.score_disclaimer || "";

    const breakdown = overall.score_breakdown || {};
    formulaSummaryText.textContent = breakdown.formula_summary || "";
    scoreBreakdownBody.innerHTML = "";

    (breakdown.categories || []).forEach((cat) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><strong>${CareerLens.escapeHtml(cat.category_name)}</strong></td>
        <td>${CareerLens.escapeHtml(cat.normalized_weight_pct)}%</td>
        <td>${cat.matched_items} / ${cat.partial_items} / ${cat.missing_items}</td>
        <td><strong>${CareerLens.escapeHtml(cat.weighted_contribution)}</strong></td>
      `;
      scoreBreakdownBody.appendChild(tr);
    });
  }

  function flattenAssessments() {
    const sa = activeReport.skill_analysis || {};
    return [
      ...(sa.matched_skills || []),
      ...(sa.partially_matched_skills || []),
      ...(sa.missing_skills || []),
    ];
  }

  function statusBadgeHtml(status) {
    if (status === "Matched") return '<span class="badge badge-matched">Matched</span>';
    if (status === "Partial") return '<span class="badge badge-partial">Partial</span>';
    return '<span class="badge badge-missing">Missing</span>';
  }

  function renderSkillTable(filterStatus = "all") {
    skillTableBody.innerHTML = "";
    const rows =
      filterStatus === "all"
        ? allAssessments
        : allAssessments.filter((item) => item.match_status === filterStatus);

    if (rows.length === 0) {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td colspan="6" style="text-align:center; color:var(--text-muted);">No skills match this filter.</td>`;
      skillTableBody.appendChild(tr);
      return;
    }

    rows.forEach((item) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><strong>${CareerLens.escapeHtml(item.skill_name)}</strong></td>
        <td>${CareerLens.escapeHtml(item.category)}</td>
        <td>${CareerLens.escapeHtml(item.requirement_priority)}</td>
        <td>${statusBadgeHtml(item.match_status)}</td>
        <td style="max-width:260px; color:var(--text-secondary);">${CareerLens.escapeHtml(item.resume_evidence)}</td>
        <td style="max-width:300px; color:var(--text-secondary);">${CareerLens.escapeHtml(item.explanation)}</td>
      `;
      skillTableBody.appendChild(tr);
    });
  }

  function renderCharts() {
    chartInstances.forEach((c) => c.destroy());
    chartInstances = [];

    if (typeof Chart === "undefined") return;

    const overall = activeReport.overall_analysis || {};
    const distCtx = document.getElementById("distributionChart");
    const catCtx = document.getElementById("categoryChart");
    const prioCtx = document.getElementById("priorityChart");

    // 1. Doughnut Chart: Skill Distribution
    chartInstances.push(
      new Chart(distCtx, {
        type: "doughnut",
        data: {
          labels: ["Matched", "Partial", "Missing"],
          datasets: [
            {
              data: [
                overall.matched_count || 0,
                overall.partial_count || 0,
                overall.missing_count || 0,
              ],
              backgroundColor: ["#16a34a", "#d97706", "#dc2626"],
              borderWidth: 1,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { position: "bottom" } },
        },
      })
    );

    // 2. Bar Chart: Skill Categories
    const catMap = {};
    allAssessments.forEach((item) => {
      const cat = item.category || "Technical";
      if (!catMap[cat]) catMap[cat] = { Matched: 0, Partial: 0, Missing: 0 };
      catMap[cat][item.match_status] = (catMap[cat][item.match_status] || 0) + 1;
    });
    const catLabels = Object.keys(catMap);

    chartInstances.push(
      new Chart(catCtx, {
        type: "bar",
        data: {
          labels: catLabels,
          datasets: [
            { label: "Matched", data: catLabels.map((k) => catMap[k].Matched), backgroundColor: "#16a34a" },
            { label: "Partial", data: catLabels.map((k) => catMap[k].Partial), backgroundColor: "#d97706" },
            { label: "Missing", data: catLabels.map((k) => catMap[k].Missing), backgroundColor: "#dc2626" },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: { x: { stacked: true }, y: { stacked: true, beginAtZero: true, ticks: { stepSize: 1 } } },
          plugins: { legend: { position: "bottom" } },
        },
      })
    );

    // 3. Bar Chart: Priority Breakdown
    const prioOrder = ["Mandatory", "Preferred", "Soft Skill"];
    const prioMap = {
      Mandatory: { Matched: 0, Partial: 0, Missing: 0 },
      Preferred: { Matched: 0, Partial: 0, Missing: 0 },
      "Soft Skill": { Matched: 0, Partial: 0, Missing: 0 },
    };
    allAssessments.forEach((item) => {
      const p = item.requirement_priority || "Mandatory";
      if (!prioMap[p]) prioMap[p] = { Matched: 0, Partial: 0, Missing: 0 };
      prioMap[p][item.match_status] = (prioMap[p][item.match_status] || 0) + 1;
    });

    chartInstances.push(
      new Chart(prioCtx, {
        type: "bar",
        data: {
          labels: prioOrder,
          datasets: [
            { label: "Matched", data: prioOrder.map((p) => prioMap[p].Matched), backgroundColor: "#16a34a" },
            { label: "Partial", data: prioOrder.map((p) => prioMap[p].Partial), backgroundColor: "#d97706" },
            { label: "Missing", data: prioOrder.map((p) => prioMap[p].Missing), backgroundColor: "#dc2626" },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: { y: { beginAtZero: true, ticks: { stepSize: 1 } } },
          plugins: { legend: { position: "bottom" } },
        },
      })
    );
  }

  function updateRoadmapProgressUi() {
    const checkboxes = roadmapContainer.querySelectorAll('input[type="checkbox"][data-topic-key]');
    const total = checkboxes.length;
    if (total === 0) {
      roadmapProgressPct.textContent = "100%";
      roadmapProgressBar.style.width = "100%";
      return;
    }
    let done = 0;
    checkboxes.forEach((cb) => {
      if (cb.checked) done += 1;
    });
    const pct = Math.round((done / total) * 100);
    roadmapProgressPct.textContent = `${pct}% (${done}/${total})`;
    roadmapProgressBar.style.width = `${pct}%`;
  }

  async function toggleTopic(topicKey, checked, wrapperEl) {
    if (checked) {
      completedTopics[topicKey] = true;
      wrapperEl.classList.add("done");
    } else {
      delete completedTopics[topicKey];
      wrapperEl.classList.remove("done");
    }
    CareerLens.saveLocalProgress(reportId, completedTopics);
    updateRoadmapProgressUi();

    if (isSavedToDb) {
      try {
        await CareerLens.apiFetch(`/api/roadmap/${encodeURIComponent(reportId)}/progress`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            user_id: CareerLens.getOrCreateUserId(),
            topic_key: topicKey,
            completed: checked,
          }),
        });
      } catch {
        // Non-blocking fallback: local progress already updated
      }
    }
  }

  function renderRoadmap() {
    roadmapContainer.innerHTML = "";
    const items = activeReport.learning_roadmap || [];
    if (items.length === 0) {
      roadmapContainer.innerHTML =
        '<div class="alert alert-success" style="margin-bottom:0;">All evaluated role requirements were matched in your resume. No skill gap roadmap items are needed.</div>';
      updateRoadmapProgressUi();
      return;
    }

    items.forEach((item, idx) => {
      const card = document.createElement("div");
      card.className = "roadmap-card";

      const header = document.createElement("button");
      header.type = "button";
      header.className = "roadmap-header";
      header.innerHTML = `
        <div>
          <span class="badge badge-neutral" style="margin-right:8px;">Step ${item.recommended_order}</span>
          <strong style="font-size:1rem;">${CareerLens.escapeHtml(item.skill)}</strong>
          <span style="color:var(--text-muted); font-size:0.85rem; margin-left:8px;">· ${CareerLens.escapeHtml(item.estimated_duration)}</span>
        </div>
        <div style="display:flex; align-items:center; gap:8px;">
          <span class="badge ${item.current_status === "Partial" ? "badge-partial" : "badge-missing"}">${CareerLens.escapeHtml(item.current_status)}</span>
          <span class="badge badge-neutral">${CareerLens.escapeHtml(item.priority)} Priority</span>
        </div>
      `;

      const body = document.createElement("div");
      body.className = idx === 0 ? "roadmap-body" : "roadmap-body hidden";

      const whyP = document.createElement("p");
      whyP.style.cssText = "margin:14px 0 12px; color:var(--text-secondary); font-size:0.92rem;";
      whyP.innerHTML = `<strong>Why it matters:</strong> ${CareerLens.escapeHtml(item.why_it_matters)}`;
      body.appendChild(whyP);

      // Weekly stages with interactive checkboxes
      const stages = item.learning_stages || [];
      if (stages.length > 0) {
        stages.forEach((stage, sIdx) => {
          const stageBox = document.createElement("div");
          stageBox.style.cssText = "margin-bottom:12px; padding:12px 14px; background:var(--bg-page); border:1px solid var(--border-hairline); border-radius:var(--radius-sm);";
          const titleEl = document.createElement("div");
          titleEl.style.cssText = "font-weight:600; font-size:0.9rem; margin-bottom:6px;";
          titleEl.textContent = `${stage.stage_title}${stage.focus ? " — " + stage.focus : ""}`;
          stageBox.appendChild(titleEl);

          (stage.topics || []).forEach((topic, tIdx) => {
            const topicKey = `${item.skill}::stage_${sIdx}::topic_${tIdx}`;
            const isChecked = Boolean(completedTopics[topicKey]);
            const label = document.createElement("label");
            label.className = `topic-item${isChecked ? " done" : ""}`;
            const cb = document.createElement("input");
            cb.type = "checkbox";
            cb.checked = isChecked;
            cb.dataset.topicKey = topicKey;
            cb.addEventListener("change", () => toggleTopic(topicKey, cb.checked, label));
            const span = document.createElement("span");
            span.textContent = topic;
            label.appendChild(cb);
            label.appendChild(span);
            stageBox.appendChild(label);
          });
          body.appendChild(stageBox);
        });
      }

      // Beginner & Intermediate topic summary + exercises & projects
      const metaGrid = document.createElement("div");
      metaGrid.className = "grid grid-2";
      metaGrid.style.marginTop = "12px";

      const leftCol = document.createElement("div");
      leftCol.innerHTML = `
        <div style="font-weight:600; font-size:0.86rem; margin-bottom:4px;">Practical Exercises</div>
        <ul style="margin:0 0 10px; padding-left:18px; font-size:0.86rem; color:var(--text-secondary);">
          ${(item.practical_exercises || []).map((ex) => `<li>${CareerLens.escapeHtml(ex)}</li>`).join("")}
        </ul>
        <div style="font-weight:600; font-size:0.86rem; margin-bottom:4px;">Mini-Projects</div>
        <ul style="margin:0; padding-left:18px; font-size:0.86rem; color:var(--text-secondary);">
          ${(item.practical_projects || []).map((pr) => `<li>${CareerLens.escapeHtml(pr)}</li>`).join("")}
        </ul>
      `;

      const rightCol = document.createElement("div");
      rightCol.innerHTML = `
        <div style="font-weight:600; font-size:0.86rem; margin-bottom:4px;">Expected Outcome</div>
        <p style="margin:0 0 10px; font-size:0.86rem; color:var(--text-secondary);">${CareerLens.escapeHtml(item.expected_outcome)}</p>
        <div style="font-weight:600; font-size:0.86rem; margin-bottom:4px;">Suggested Resource Types</div>
        <div style="display:flex; flex-wrap:wrap; gap:6px;">
          ${(item.suggested_resource_types || []).map((r) => `<span class="badge badge-neutral">${CareerLens.escapeHtml(r)}</span>`).join("")}
        </div>
      `;

      metaGrid.appendChild(leftCol);
      metaGrid.appendChild(rightCol);
      body.appendChild(metaGrid);

      header.addEventListener("click", () => {
        body.classList.toggle("hidden");
      });

      card.appendChild(header);
      card.appendChild(body);
      roadmapContainer.appendChild(card);
    });

    updateRoadmapProgressUi();
  }

  function renderRecommendationsAndProfile() {
    recommendationsList.innerHTML = (activeReport.recommendations || [])
      .map((r) => `<li style="margin-bottom:6px;">${CareerLens.escapeHtml(r)}</li>`)
      .join("");
    limitationsList.innerHTML = (activeReport.limitations || [])
      .map((l) => `<li style="margin-bottom:6px;">${CareerLens.escapeHtml(l)}</li>`)
      .join("");

    const profile = activeReport.resume_profile || {};
    const skillsList = (profile.technical_skills || []).slice(0, 20);
    const eduList = (profile.education || []).map((e) => `${e.degree} (${e.institution})`).filter(Boolean);
    const projList = (profile.projects || []).map((p) => p.name).filter(Boolean);
    const expList = (profile.experience || []).map((ex) => `${ex.title} at ${ex.organization}`).filter(Boolean);

    resumeProfileSummary.innerHTML = `
      ${profile.name ? `<p style="margin:0 0 8px;"><strong>Candidate:</strong> ${CareerLens.escapeHtml(profile.name)}</p>` : ""}
      <p style="margin:0 0 8px;"><strong>Education:</strong> ${eduList.length ? CareerLens.escapeHtml(eduList.join("; ")) : "Not specified"}</p>
      <p style="margin:0 0 8px;"><strong>Experience:</strong> ${expList.length ? CareerLens.escapeHtml(expList.join("; ")) : "No formal work experience listed"}</p>
      <p style="margin:0 0 8px;"><strong>Projects:</strong> ${projList.length ? CareerLens.escapeHtml(projList.join("; ")) : "None extracted"}</p>
      <div style="margin-top:10px;">
        <strong>Extracted Technical Skills:</strong>
        <div style="display:flex; flex-wrap:wrap; gap:6px; margin-top:6px;">
          ${skillsList.map((s) => `<span class="badge badge-neutral">${CareerLens.escapeHtml(s)}</span>`).join("")}
        </div>
      </div>
    `;
  }

  // Filter buttons
  skillFilterBar.querySelectorAll("button[data-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      skillFilterBar.querySelectorAll("button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      renderSkillTable(btn.dataset.filter);
    });
  });

  // Download JSON report (calls backend validated export endpoint)
  downloadJsonBtn.addEventListener("click", async () => {
    try {
      const response = await fetch("/api/reports/export/json", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ report: activeReport }),
      });
      if (!response.ok) throw new Error("Failed to export JSON report.");
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `careerlens_${reportId}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      CareerLens.showAlert(dashAlert, err.message, "error");
    }
  });

  // Download PDF report (calls ReportLab backend generator)
  downloadPdfBtn.addEventListener("click", async () => {
    try {
      const response = await fetch("/api/reports/export/pdf", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ report: activeReport }),
      });
      if (!response.ok) throw new Error("Failed to generate PDF report.");
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `careerlens_${reportId}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      CareerLens.showAlert(dashAlert, err.message, "error");
    }
  });

  // Explicit consent Save to History
  saveHistoryBtn.addEventListener("click", async () => {
    try {
      await CareerLens.apiFetch("/api/history/save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          user_id: CareerLens.getOrCreateUserId(),
          consent_given: true,
          report: activeReport,
        }),
      });
      isSavedToDb = true;
      CareerLens.saveCurrentReport({ report: activeReport, saved_to_db: true });
      updateSaveButtonState();
      CareerLens.showAlert(dashAlert, "Analysis saved to MongoDB history.", "success");
    } catch (err) {
      CareerLens.showAlert(dashAlert, err.message || "Could not save report.", "error");
    }
  });

  allAssessments = flattenAssessments();
  renderOverview();
  renderSkillTable("all");
  renderCharts();
  renderRoadmap();
  renderRecommendationsAndProfile();
});
