/* ==========================================================================
   TaskFlow — Intern dashboard actions
   ========================================================================== */

(function () {
    "use strict";

    const statusMessages = {
        in_progress: "Task moved to In progress.",
        in_review: "Task submitted for manager review."
    };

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
                    method: "PATCH",
                    headers: {
                        "Content-Type": "application/json"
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

            sessionStorage.setItem(
                "taskflowFlash",
                statusMessages[nextStatus] || "Task updated."
            );
            sessionStorage.setItem("taskflowScroll", String(window.scrollY));

            window.location.reload();
        } catch (error) {
            button.disabled = false;
            button.innerHTML = originalContent;

            if (window.TaskFlow && window.TaskFlow.showToast) {
                window.TaskFlow.showToast(
                    error.message || "Could not update this task."
                );
            }
        }
    });

})();
