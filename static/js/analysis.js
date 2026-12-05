/**
 * static/js/analysis.js
 * Drives /analysis page: loads predefined roles, toggles predefined/custom mode,
 * validates inputs, calls POST /api/analysis/run, and opens the dashboard.
 */

document.addEventListener("DOMContentLoaded", async () => {
  const analysisAlert = document.getElementById("analysisAlert");
  const modePredefinedBtn = document.getElementById("modePredefinedBtn");
  const modeCustomBtn = document.getElementById("modeCustomBtn");
  const predefinedRoleGroup = document.getElementById("predefinedRoleGroup");
  const customRoleGroup = document.getElementById("customRoleGroup");
  const predefinedRoleSelect = document.getElementById("predefinedRoleSelect");
  const customRoleInput = document.getElementById("customRoleInput");
  const jobDescriptionInput = document.getElementById("jobDescriptionInput");
  const jdOptionalTag = document.getElementById("jdOptionalTag");
  const userNameInput = document.getElementById("userNameInput");
  const consentSaveCheckbox = document.getElementById("consentSaveCheckbox");
  const analysisForm = document.getElementById("analysisForm");
  const runAnalysisBtn = document.getElementById("runAnalysisBtn");
  const progressBox = document.getElementById("analysisProgressBox");
  const progressStep = document.getElementById("analysisProgressStep");

  const noResumeNotice = document.getElementById("noResumeNotice");
  const loadedResumeBox = document.getElementById("loadedResumeBox");
  const loadedFileName = document.getElementById("loadedFileName");
  const loadedFileMeta = document.getElementById("loadedFileMeta");
  const loadedResumePreview = document.getElementById("loadedResumePreview");

  let roleMode = "predefined";
  const resumeState = CareerLens.getResumeState();

  if (!resumeState || !resumeState.extracted_text) {
    noResumeNotice.classList.remove("hidden");
    loadedResumeBox.classList.add("hidden");
    runAnalysisBtn.disabled = true;
  } else {
    noResumeNotice.classList.add("hidden");
    loadedResumeBox.classList.remove("hidden");
    loadedFileName.textContent = resumeState.filename || "Uploaded Resume";
    loadedFileMeta.textContent = `${resumeState.file_type || "TEXT"} · ${resumeState.word_count || 0} words`;
    loadedResumePreview.textContent = resumeState.extracted_text;
  }

  function setMode(mode) {
    roleMode = mode;
    if (mode === "predefined") {
      modePredefinedBtn.classList.add("active");
      modeCustomBtn.classList.remove("active");
      predefinedRoleGroup.classList.remove("hidden");
      customRoleGroup.classList.add("hidden");
      jdOptionalTag.textContent = "Optional for predefined";
    } else {
      modeCustomBtn.classList.add("active");
      modePredefinedBtn.classList.remove("active");
      customRoleGroup.classList.remove("hidden");
      predefinedRoleGroup.classList.add("hidden");
      jdOptionalTag.textContent = "Required for custom role";
    }
  }

  modePredefinedBtn.addEventListener("click", () => setMode("predefined"));
  modeCustomBtn.addEventListener("click", () => setMode("custom"));

  // Load predefined roles from API
  try {
    const data = await CareerLens.apiFetch("/api/roles");
    predefinedRoleSelect.innerHTML = "";
    (data.roles || []).forEach((role) => {
      const opt = document.createElement("option");
      opt.value = role.title;
      opt.textContent = `${role.title} — ${role.summary}`;
      predefinedRoleSelect.appendChild(opt);
    });
  } catch (err) {
    predefinedRoleSelect.innerHTML = '<option value="Python Developer">Python Developer</option>';
    CareerLens.showAlert(analysisAlert, "Could not load full role list from server.", "warning");
  }

  analysisForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    CareerLens.hideAlert(analysisAlert);

    const currentResume = CareerLens.getResumeState();
    if (!currentResume || !currentResume.extracted_text) {
      CareerLens.showAlert(analysisAlert, "Please upload a resume before running analysis.", "error");
      return;
    }

    const targetRole =
      roleMode === "predefined"
        ? predefinedRoleSelect.value.trim()
        : customRoleInput.value.trim();

    if (!targetRole || targetRole.length < 2) {
      CareerLens.showAlert(analysisAlert, "Please enter or select a valid target job role.", "error");
      return;
    }

    const jobDescription = jobDescriptionInput.value.trim();
    if (roleMode === "custom" && jobDescription.length < 30) {
      CareerLens.showAlert(
        analysisAlert,
        "Please paste the full job description (at least 30 characters) for Custom Job Description mode.",
        "error"
      );
      return;
    }

    runAnalysisBtn.disabled = true;
    progressBox.classList.remove("hidden");
    const stepMessages = [
      "Extracting structured resume entities...",
      "Interpreting mandatory, preferred, and soft role requirements...",
      "Comparing resume evidence and calculating deterministic score...",
      "Building adaptive multi-week learning roadmap...",
    ];
    let stepIdx = 0;
    progressStep.textContent = stepMessages[0];
    const stepTimer = setInterval(() => {
      stepIdx = (stepIdx + 1) % stepMessages.length;
      progressStep.textContent = stepMessages[stepIdx];
    }, 3500);

    try {
      const result = await CareerLens.apiFetch("/api/analysis/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          resume_text: currentResume.extracted_text,
          target_role: targetRole,
          role_mode: roleMode,
          job_description: jobDescription,
          user_id: CareerLens.getOrCreateUserId(),
          user_name: userNameInput.value.trim() || null,
          consent_to_save: consentSaveCheckbox.checked,
        }),
      });

      CareerLens.saveCurrentReport({
        report: result.report,
        saved_to_db: result.saved_to_db,
        persistence_note: result.persistence_note,
      });

      window.location.href = "/dashboard";
    } catch (err) {
      CareerLens.showAlert(analysisAlert, err.message || "Analysis failed.", "error");
    } finally {
      clearInterval(stepTimer);
      progressBox.classList.add("hidden");
      runAnalysisBtn.disabled = false;
    }
  });
});
