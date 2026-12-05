/* ==========================================================================
   TaskFlow — Intern task details actions
   Start a task, reveal the resubmission form and submit work for review.
   ========================================================================== */

(function () {
    "use strict";

    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
    const ALLOWED_FILE_EXTENSIONS = ["pdf", "docx", "png", "jpg", "jpeg"];

    const resubmitPanel = document.getElementById("resubmitPanel");
    const resubmitForm = document.getElementById("resubmitForm");
    const resubmitSummary = document.getElementById("resubmitSummary");
    const resubmitDeliverables = document.getElementById("resubmitDeliverables");
    const resubmitUrl = document.getElementById("resubmitUrl");
    const resubmitNotes = document.getElementById("resubmitNotes");
    const resubmitFile = document.getElementById("resubmitFile");
    const resubmitFormError = document.getElementById("resubmitFormError");
    const resubmitSubmitBtn = document.getElementById("resubmitSubmitBtn");
    const resubmitCancel = document.getElementById("resubmitCancel");

    function getCsrfToken() {
        return csrfMeta ? csrfMeta.getAttribute("content") || "" : "";
    }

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

    function showFormError(message) {
        if (!resubmitFormError) {
            return;
        }

        resubmitFormError.textContent = message;
        resubmitFormError.hidden = false;
    }

    function openResubmitPanel() {
        if (!resubmitPanel) {
            return;
        }

        resubmitPanel.hidden = false;

        window.requestAnimationFrame(function () {
            resubmitPanel.scrollIntoView({
                behavior: "smooth",
                block: "start"
            });

            if (resubmitSummary) {
                window.setTimeout(function () {
                    resubmitSummary.focus();
                }, 220);
            }
        });
    }

    function closeResubmitPanel() {
        if (resubmitPanel) {
            resubmitPanel.hidden = true;
        }
    }

    document.addEventListener("click", function (event) {
        const toggle = event.target.closest("[data-toggle-resubmit]");

        if (toggle) {
            event.preventDefault();
            openResubmitPanel();
            return;
        }

        if (resubmitCancel && event.target.closest("#resubmitCancel")) {
            event.preventDefault();
            closeResubmitPanel();
        }
    });

    /* ----------------------------------------------------------------------
       Start a pending task
       ---------------------------------------------------------------------- */

    document.addEventListener("click", async function (event) {
        const button = event.target.closest("[data-start-task]");

        if (!button) {
            return;
        }

        event.preventDefault();
        event.stopPropagation();

        const taskId = button.dataset.taskId;

        if (!taskId) {
            return;
        }

        const originalContent = button.innerHTML;

        button.disabled = true;
        button.textContent = "Starting...";

        try {
            const response = await fetch(
                "/web/tasks/" + encodeURIComponent(taskId) + "/status",
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        "X-CSRF-Token": getCsrfToken()
                    },
                    body: JSON.stringify({ status: "in_progress" }),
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
                    parseError(data, "Could not start this task. Please try again.")
                );
            }

            flashAndReload("Task moved to In progress.");
        } catch (error) {
            button.disabled = false;
            button.innerHTML = originalContent;
            showToast(error.message || "Could not start this task.");
        }
    });

    /* ----------------------------------------------------------------------
       Submit / resubmit work for review
       ---------------------------------------------------------------------- */

    if (resubmitForm) {
        resubmitForm.addEventListener("submit", async function (event) {
            event.preventDefault();

            const taskId = resubmitForm.dataset.taskId;
            const summary = resubmitSummary.value.trim();
            const deliverables = resubmitDeliverables.value.trim();
            const url = resubmitUrl.value.trim();
            const notes = resubmitNotes.value.trim();
            const file = resubmitFile.files[0] || null;

            if (resubmitFormError) {
                resubmitFormError.hidden = true;
            }

            if (!taskId) {
                return;
            }

            if (!summary) {
                showFormError("Add a work summary before submitting for review.");
                resubmitSummary.focus();
                return;
            }

            if (!deliverables) {
                showFormError("List the completed deliverables before submitting.");
                resubmitDeliverables.focus();
                return;
            }

            if (url && !/^https?:\/\/[^\s]+$/i.test(url)) {
                showFormError(
                    "The repository link must be a valid http:// or https:// URL."
                );
                resubmitUrl.focus();
                return;
            }

            if (file) {
                const extension = file.name.split(".").pop().toLowerCase();

                if (ALLOWED_FILE_EXTENSIONS.indexOf(extension) === -1) {
                    showFormError(
                        "Upload a PDF, DOCX, PNG, JPG or JPEG file."
                    );
                    resubmitFile.focus();
                    return;
                }

                if (file.size > MAX_UPLOAD_BYTES) {
                    showFormError(
                        "The uploaded file must be 10 MB or smaller."
                    );
                    resubmitFile.focus();
                    return;
                }
            }

            const originalLabel = resubmitSubmitBtn.textContent;
            const formData = new FormData();

            formData.append("work_summary", summary);
            formData.append("deliverables", deliverables);
            formData.append("github_url", url);
            formData.append("additional_notes", notes);

            if (file) {
                formData.append("supporting_document", file);
            }

            resubmitSubmitBtn.disabled = true;
            resubmitSubmitBtn.textContent = "Submitting...";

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

                flashAndReload("Work submitted for manager review.");
            } catch (error) {
                showFormError(
                    error.message || "Could not submit this task."
                );
                resubmitSubmitBtn.disabled = false;
                resubmitSubmitBtn.textContent = originalLabel;
            }
        });
    }
})();
