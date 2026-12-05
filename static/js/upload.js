/**
 * static/js/upload.js
 * Handles drag-and-drop / file picker upload, PDF/DOCX extraction preview,
 * resume replacement, and validation error reporting.
 */

document.addEventListener("DOMContentLoaded", () => {
  const fileInput = document.getElementById("resumeFileInput");
  const dropzone = document.getElementById("dropzone");
  const uploadAlert = document.getElementById("uploadAlert");
  const progressBox = document.getElementById("uploadProgressBox");
  const fileMetaBox = document.getElementById("fileMetaBox");
  const uploadedFileName = document.getElementById("uploadedFileName");
  const uploadedFileStats = document.getElementById("uploadedFileStats");
  const replaceBtn = document.getElementById("replaceResumeBtn");
  const clearBtn = document.getElementById("clearResumeBtn");
  const previewEmpty = document.getElementById("resumePreviewEmpty");
  const previewContainer = document.getElementById("resumePreviewContainer");
  const previewText = document.getElementById("resumePreviewText");
  const previewBadge = document.getElementById("previewBadge");
  const topNextBtn = document.getElementById("topNextBtn");

  function renderLoadedResume(data) {
    if (!data || !data.extracted_text) {
      fileMetaBox.classList.add("hidden");
      previewContainer.classList.add("hidden");
      previewEmpty.classList.remove("hidden");
      topNextBtn.classList.add("hidden");
      previewBadge.textContent = "No resume loaded";
      previewBadge.className = "badge badge-neutral";
      return;
    }

    uploadedFileName.textContent = data.filename || "Uploaded Resume";
    uploadedFileStats.textContent = `${data.file_type} · ${data.page_count} page(s) · ${data.word_count} words · ${data.character_count} chars`;
    fileMetaBox.classList.remove("hidden");

    previewText.textContent = data.extracted_text;
    previewEmpty.classList.add("hidden");
    previewContainer.classList.remove("hidden");
    topNextBtn.classList.remove("hidden");
    previewBadge.textContent = "Ready for Analysis";
    previewBadge.className = "badge badge-matched";
  }

  async function uploadSelectedFile(file) {
    if (!file) return;
    CareerLens.hideAlert(uploadAlert);

    const ext = (file.name.split(".").pop() || "").toLowerCase();
    if (!["pdf", "docx"].includes(ext)) {
      CareerLens.showAlert(
        uploadAlert,
        "Unsupported file format. Please upload a PDF (.pdf) or Word (.docx) resume.",
        "error"
      );
      return;
    }

    if (file.size === 0) {
      CareerLens.showAlert(uploadAlert, "The selected file is empty.", "error");
      return;
    }

    if (file.size > 5 * 1024 * 1024) {
      CareerLens.showAlert(
        uploadAlert,
        "File size exceeds the 5 MB limit. Please upload a smaller PDF or DOCX.",
        "error"
      );
      return;
    }

    progressBox.classList.remove("hidden");
    const formData = new FormData();
    formData.append("file", file);

    try {
      const result = await CareerLens.apiFetch("/api/resume/upload", {
        method: "POST",
        body: formData,
      });
      CareerLens.saveResumeState(result);
      renderLoadedResume(result);
      CareerLens.showAlert(
        uploadAlert,
        `Successfully extracted ${result.word_count} words from ${result.filename}. Review the preview and continue to role analysis.`,
        "success"
      );
    } catch (err) {
      CareerLens.showAlert(uploadAlert, err.message || "Failed to parse resume.", "error");
    } finally {
      progressBox.classList.add("hidden");
      fileInput.value = "";
    }
  }

  dropzone.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fileInput.click();
    }
  });

  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  });
  dropzone.addEventListener("dragleave", () => {
    dropzone.classList.remove("dragover");
  });
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    const file = e.dataTransfer?.files?.[0];
    if (file) uploadSelectedFile(file);
  });

  fileInput.addEventListener("change", () => {
    const file = fileInput.files?.[0];
    if (file) uploadSelectedFile(file);
  });

  replaceBtn.addEventListener("click", () => fileInput.click());

  clearBtn.addEventListener("click", () => {
    CareerLens.clearResumeState();
    CareerLens.hideAlert(uploadAlert);
    renderLoadedResume(null);
  });

  // Restore any resume already loaded in this browser session
  renderLoadedResume(CareerLens.getResumeState());
});
