/* ==========================================================================
   TaskFlow — Intern dashboard actions
   ========================================================================== */

(function () {
    "use strict";

    const statusMessages = {
        in_progress: "Task moved to In progress."
    };

    const csrfMeta = document.querySelector('meta[name="csrf-token"]');

    function getCsrfToken() {
        return csrfMeta ? csrfMeta.getAttribute("content") || "" : "";
    }

    const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
    const ALLOWED_FILE_EXTENSIONS = ["pdf", "docx", "png", "jpg", "jpeg"];

    function parseError(data, fallback) {
        if (!data || !data.detail) {
            return fallback;
        }

        if (typeof data.detail === "string") {
            return data.detail;
        }

        if (Array.isArray(data.detail)) {
            return data.detail
                .map(function (item) {
                    return item.msg || "Invalid value";
                })
                .join(". ");
        }

        return fallback;
    }

    function openModal(id) {
        if (window.TaskFlow && window.TaskFlow.openModal) {
            window.TaskFlow.openModal(id);
        }
    }

    function closeModal(id) {
        if (window.TaskFlow && window.TaskFlow.closeModal) {
            const modal = document.getElementById(id);
            window.TaskFlow.closeModal(modal);
        }
    }

    function showToast(message) {
        if (window.TaskFlow && window.TaskFlow.showToast) {
            window.TaskFlow.showToast(message);
        }
    }

    function flashAndReload(message) {
        sessionStorage.setItem("taskflowFlash", message);
        sessionStorage.setItem("taskflowScroll", String(window.scrollY));
        window.location.reload();
    }

    /* ----------------------------------------------------------------------
       Status updates (e.g. Start task)
       ---------------------------------------------------------------------- */

    document.addEventListener("click", async function (event) {
        const button = event.target.closest("[data-update-task]");

        if (!button) {
            return;
        }

        event.preventDefault();
        event.stopPropagation();

        const taskId = button.dataset.taskId;
        const nextStatus = button.dataset.nextStatus;

        if (!taskId || !nextStatus) {
            return;
        }

        const originalContent = button.innerHTML;

        button.disabled = true;
        button.textContent = "Updating...";

        try {
            const response = await fetch(
                "/web/tasks/" + encodeURIComponent(taskId) + "/status",
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        "X-CSRF-Token": getCsrfToken()
                    },
                    body: JSON.stringify({ status: nextStatus }),
                    credentials: "same-origin"
                }
            );

            let data = null;

            try {
                data = await response.json();
            } catch (error) {
                data = null;
            }

            if (!response.ok) {
                throw new Error(
                    parseError(data, "Could not update this task. Please try again.")
                );
            }

            flashAndReload(statusMessages[nextStatus] || "Task updated.");
        } catch (error) {
            button.disabled = false;
            button.innerHTML = originalContent;

            showToast(error.message || "Could not update this task.");
        }
    });

    /* ----------------------------------------------------------------------
       Submit work for review
       ---------------------------------------------------------------------- */

    const submitModal = document.getElementById("submitTaskModal");
    const submitForm = document.getElementById("submitTaskForm");
    const submitTaskId = document.getElementById("submitTaskId");
    const submitTaskName = document.getElementById("submitTaskName");
    const submitModalKey = document.getElementById("submitModalKey");
    const submitModalTitle = document.getElementById("submitModalTitle");
    const submissionText = document.getElementById("submissionText");
    const submissionDeliverables = document.getElementById("submissionDeliverables");
    const submissionFile = document.getElementById("submissionFile");
    const submissionUrl = document.getElementById("submissionUrl");
    const submissionNotes = document.getElementById("submissionNotes");
    const submitFormError = document.getElementById("submitFormError");
    const submitTaskBtn = document.getElementById("submitTaskBtn");

    document.addEventListener("click", function (event) {
        const button = event.target.closest("[data-submit-task]");

        if (!button || !submitModal) {
            return;
        }

        event.preventDefault();
        event.stopPropagation();

        submitTaskId.value = button.dataset.taskId || "";
        submitModalKey.textContent = button.dataset.taskKey || "Task";
        submitTaskName.textContent = button.dataset.taskTitle || "";
        submitModalTitle.textContent = "Submit Task for Review";

        submissionText.value = "";
        submissionDeliverables.value = "";
        submissionFile.value = "";
        submissionUrl.value = "";
        submissionNotes.value = "";
        submitFormError.hidden = true;

        openModal("submitTaskModal");

        window.setTimeout(function () {
            submissionText.focus();
        }, 140);
    });

    if (submitForm) {
        submitForm.addEventListener("submit", async function (event) {
            event.preventDefault();

            const taskId = submitTaskId.value;
            const summary = submissionText.value.trim();
            const deliverables = submissionDeliverables.value.trim();
            const url = submissionUrl.value.trim();
            const notes = submissionNotes.value.trim();
            const file = submissionFile.files[0] || null;

            submitFormError.hidden = true;

            if (!taskId) {
                return;
            }

            if (!summary) {
                submitFormError.textContent =
                    "Add a work summary before submitting for review.";
                submitFormError.hidden = false;
                submissionText.focus();
                return;
            }

            if (!deliverables) {
                submitFormError.textContent =
                    "List the completed deliverables before submitting for review.";
                submitFormError.hidden = false;
                submissionDeliverables.focus();
                return;
            }

            if (url && !/^https?:\/\/[^\s]+$/i.test(url)) {
                submitFormError.textContent =
                    "The repository link must be a valid http:// or https:// URL.";
                submitFormError.hidden = false;
                submissionUrl.focus();
                return;
            }

            if (file) {
                const extension = file.name.split(".").pop().toLowerCase();

                if (ALLOWED_FILE_EXTENSIONS.indexOf(extension) === -1) {
                    submitFormError.textContent =
                        "Upload a PDF, DOCX, PNG, JPG or JPEG file.";
                    submitFormError.hidden = false;
                    submissionFile.focus();
                    return;
                }

                if (file.size > MAX_UPLOAD_BYTES) {
                    submitFormError.textContent =
                        "The uploaded file must be 10 MB or smaller.";
                    submitFormError.hidden = false;
                    submissionFile.focus();
                    return;
                }
            }

            const originalLabel = submitTaskBtn.textContent;
            const formData = new FormData();

            formData.append("work_summary", summary);
            formData.append("deliverables", deliverables);
            formData.append("github_url", url);
            formData.append("additional_notes", notes);

            if (file) {
                formData.append("supporting_document", file);
            }

            submitTaskBtn.disabled = true;
            submitTaskBtn.textContent = "Submitting...";

            try {
                const response = await fetch(
                    "/web/tasks/" + encodeURIComponent(taskId) + "/submit",
                    {
                        method: "POST",
                        headers: {
                            "X-CSRF-Token": getCsrfToken()
                        },
                        body: formData,
                        credentials: "same-origin"
                    }
                );

                let data = null;

                try {
                    data = await response.json();
                } catch (error) {
                    data = null;
                }

                if (!response.ok) {
                    throw new Error(
                        parseError(
                            data,
                            "Could not submit this task. Please try again."
                        )
                    );
                }

                closeModal("submitTaskModal");
                flashAndReload("Work submitted for manager review.");
            } catch (error) {
                submitFormError.textContent =
                    error.message || "Could not submit this task.";
                submitFormError.hidden = false;
                submitTaskBtn.disabled = false;
                submitTaskBtn.textContent = originalLabel;
            }
        });
    }

    /* ----------------------------------------------------------------------
       Open a task detail modal from a notification deep link
       ---------------------------------------------------------------------- */

    function openTaskFromHash() {
        const match = window.location.hash.match(/^#task-(\d+)$/);

        if (!match) {
            return;
        }

        const card = document.getElementById("task-" + match[1]);

        if (!card) {
            return;
        }

        window.setTimeout(function () {
            card.click();
        }, 120);
    }

    window.addEventListener("hashchange", openTaskFromHash);
    openTaskFromHash();

})();
