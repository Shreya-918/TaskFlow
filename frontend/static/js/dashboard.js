/* ==========================================================================
   TaskFlow dashboard interactions
   ========================================================================== */

(function () {
    "use strict";

    const body = document.body;
    const sidebarScrim = document.getElementById("sidebarScrim");
    const menuBtn = document.getElementById("menuBtn");
    const searchInput = document.getElementById("taskSearch");
    const toast = document.getElementById("toast");
    const toastText = document.getElementById("toastText");

    let toastTimer = null;

    /* ----------------------------------------------------------------------
       Toast
       ---------------------------------------------------------------------- */

    function showToast(message) {
        if (!toast || !toastText) {
            return;
        }

        toastText.textContent = message;
        toast.classList.add("is-visible");

        window.clearTimeout(toastTimer);
        toastTimer = window.setTimeout(function () {
            toast.classList.remove("is-visible");
        }, 3200);
    }

    document.addEventListener("click", function (event) {
        const trigger = event.target.closest("[data-toast]");

        if (trigger) {
            showToast(trigger.dataset.toast);
        }
    });

    /* ----------------------------------------------------------------------
       Mobile sidebar
       ---------------------------------------------------------------------- */

    function closeSidebar() {
        body.classList.remove("sidebar-open");
    }

    if (menuBtn) {
        menuBtn.addEventListener("click", function () {
            body.classList.toggle("sidebar-open");
        });
    }

    if (sidebarScrim) {
        sidebarScrim.addEventListener("click", closeSidebar);
    }

    document.querySelectorAll(".sidebar .nav-link").forEach(function (link) {
        link.addEventListener("click", closeSidebar);
    });

    /* ----------------------------------------------------------------------
       Modals
       ---------------------------------------------------------------------- */

    function openModal(id) {
        const modal = document.getElementById(id);

        if (!modal) {
            return;
        }

        // Keep only one modal open at a time.
        document.querySelectorAll(".modal.is-open").forEach(function (open) {
            if (open !== modal) {
                closeModal(open);
            }
        });

        modal.classList.add("is-open");
        modal.setAttribute("aria-hidden", "false");
        body.style.overflow = "hidden";

        const focusTarget = modal.querySelector(
            "input:not([type='hidden']), select, textarea, button"
        );

        if (focusTarget) {
            window.setTimeout(function () {
                focusTarget.focus();
            }, 120);
        }
    }

    function closeModal(modal) {
        if (!modal) {
            return;
        }

        modal.classList.remove("is-open");
        modal.setAttribute("aria-hidden", "true");

        if (!document.querySelector(".modal.is-open")) {
            body.style.overflow = "";
        }
    }

    document.addEventListener("click", function (event) {
        const opener = event.target.closest("[data-open-modal]");

        if (opener) {
            event.preventDefault();
            openModal(opener.dataset.openModal);
            return;
        }

        const closer = event.target.closest("[data-close-modal]");

        if (closer) {
            event.preventDefault();
            closeModal(closer.closest(".modal"));
        }
    });

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
            const open = document.querySelector(".modal.is-open");

            if (open) {
                closeModal(open);
            }

            closeSidebar();
        }
    });

    /* ----------------------------------------------------------------------
       Task detail modal
       ---------------------------------------------------------------------- */

    const statusLabels = {
        pending: "To do",
        in_progress: "In progress",
        in_review: "In review",
        completed: "Done"
    };

    const taskDetailModal = document.getElementById("taskDetailModal");

    function openTaskDetail(card) {
        if (!taskDetailModal) {
            return;
        }

        const data = card.dataset;
        const status = data.status || "pending";

        const detailKey = document.getElementById("detailKey");
        const detailTitle = document.getElementById("detailTitle");
        const detailDescription = document.getElementById("detailDescription");
        const detailStatus = document.getElementById("detailStatus");
        const detailPriority = document.getElementById("detailPriority");
        const detailDue = document.getElementById("detailDue");
        const detailAssignee = document.getElementById("detailAssignee");
        const detailProject = document.getElementById("detailProject");
        const detailProjectLink = document.getElementById("detailProjectLink");

        if (detailKey) detailKey.textContent = data.key || "TF-0";
        if (detailTitle) detailTitle.textContent = data.title || "Untitled task";

        if (detailDescription) {
            detailDescription.textContent =
                data.description || "No description added for this task yet.";
        }

        if (detailStatus) {
            detailStatus.textContent = statusLabels[status] || status;
            detailStatus.className = "detail-status detail-status--" + status;
        }

        if (detailPriority) {
            detailPriority.textContent =
                data.priority
                    ? data.priority.charAt(0).toUpperCase() + data.priority.slice(1)
                    : "Medium";
        }

        if (detailDue) detailDue.textContent = data.due || "No due date";
        if (detailAssignee) detailAssignee.textContent = data.assignee || "Unassigned";
        if (detailProject) detailProject.textContent = data.project || "Project";

        if (detailProjectLink) {
            detailProjectLink.href =
                data.projectUrl ||
                (data.projectId
                    ? "/manager/projects/" + data.projectId
                    : "/manager/projects");
        }

        openModal("taskDetailModal");
    }

    const kanbanBoard = document.getElementById("kanbanBoard");

    if (kanbanBoard) {
        kanbanBoard.addEventListener("click", function (event) {
            const card = event.target.closest(".task-card");

            if (card && !event.target.closest("button, a")) {
                const taskBase = kanbanBoard.dataset.taskBase;

                if (taskBase && card.dataset.taskId) {
                    window.location.href =
                        taskBase + "/" + encodeURIComponent(card.dataset.taskId);
                    return;
                }

                openTaskDetail(card);
            }
        });

        kanbanBoard.addEventListener("keydown", function (event) {
            const card = event.target.closest(".task-card");

            if (card && (event.key === "Enter" || event.key === " ")) {
                event.preventDefault();

                const taskBase = kanbanBoard.dataset.taskBase;

                if (taskBase && card.dataset.taskId) {
                    window.location.href =
                        taskBase + "/" + encodeURIComponent(card.dataset.taskId);
                    return;
                }

                openTaskDetail(card);
            }
        });
    }

    /* ----------------------------------------------------------------------
       Search / filter
       ---------------------------------------------------------------------- */

    if (searchInput) {
        searchInput.addEventListener("input", function () {
            const query = searchInput.value.trim().toLowerCase();

            document.querySelectorAll(".task-card, [data-filter-item]").forEach(
                function (item) {
                    const haystack =
                        item.dataset.search ||
                        [
                            item.dataset.title,
                            item.dataset.key,
                            item.dataset.assignee,
                            item.dataset.project,
                            item.dataset.priority
                        ].join(" ");

                    item.hidden =
                        query !== "" &&
                        !haystack.toLowerCase().includes(query);
                }
            );
        });
    }

    /* ----------------------------------------------------------------------
       Create task
       ---------------------------------------------------------------------- */

    const addTaskForm = document.getElementById("addTaskForm");
    const taskFormError = document.getElementById("taskFormError");
    const taskSubmitBtn = document.getElementById("taskSubmitBtn");

    function showFormError(message) {
        if (!taskFormError) {
            return;
        }

        taskFormError.textContent = message;
        taskFormError.hidden = false;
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

    if (addTaskForm) {
        addTaskForm.addEventListener("submit", async function (event) {
            event.preventDefault();

            const projectId = document.getElementById("taskProject").value;
            const title = document.getElementById("taskTitle").value.trim();
            const description = document.getElementById("taskDescription").value.trim();
            const issueType = document.getElementById("taskType").value;
            const priority = document.getElementById("taskPriority").value;
            const dueDate = document.getElementById("taskDueDate").value;
            const assignedTo = document.getElementById("taskAssignee").value;

            if (taskFormError) {
                taskFormError.hidden = true;
            }

            if (!projectId || !title) {
                showFormError("Choose a project and give your task a title.");
                return;
            }

            const payload = {
                title: title,
                description: description || null,
                issue_type: issueType,
                priority: priority,
                due_date: dueDate || null,
                assigned_to: assignedTo ? Number(assignedTo) : null
            };

            if (taskSubmitBtn) {
                taskSubmitBtn.disabled = true;
                taskSubmitBtn.textContent = "Creating...";
            }

            try {
                const response = await fetch(
                    "/web/projects/" + encodeURIComponent(projectId) + "/tasks",
                    {
                        method: "POST",
                        headers: {
                            "Content-Type": "application/json"
                        },
                        body: JSON.stringify(payload),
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
                        parseError(data, "Could not create the task. Please try again.")
                    );
                }

                showToast("Task created successfully.");
                window.setTimeout(function () {
                    window.location.reload();
                }, 500);
            } catch (error) {
                showFormError(error.message || "Something went wrong. Please try again.");

                if (taskSubmitBtn) {
                    taskSubmitBtn.disabled = false;
                    taskSubmitBtn.textContent = "Create task";
                }
            }
        });
    }

    /* ----------------------------------------------------------------------
       Manager review actions
       ---------------------------------------------------------------------- */

    document.addEventListener("click", async function (event) {
        const button = event.target.closest("[data-review-task]");

        if (!button) {
            return;
        }

        event.preventDefault();
        event.stopPropagation();

        const taskId = button.dataset.taskId;
        const action = button.dataset.reviewAction;

        if (!taskId || !action) {
            return;
        }

        const card = button.closest(".task-card, .review-item");
        const buttons = card
            ? card.querySelectorAll("[data-review-task]")
            : [button];

        const originalContent = button.innerHTML;

        buttons.forEach(function (item) {
            item.disabled = true;
        });
        button.textContent = "Saving...";

        try {
            const response = await fetch(
                "/web/manager/tasks/" + encodeURIComponent(taskId) + "/review",
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify({ action: action }),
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
                action === "approve"
                    ? "Task approved and marked complete."
                    : "Task sent back to the intern for changes."
            );
            sessionStorage.setItem("taskflowScroll", String(window.scrollY));

            window.location.reload();
        } catch (error) {
            button.innerHTML = originalContent;
            buttons.forEach(function (item) {
                item.disabled = false;
            });

            showToast(error.message || "Could not update this task.");
        }
    });

    const flashMessage = sessionStorage.getItem("taskflowFlash");
    const scrollPosition = sessionStorage.getItem("taskflowScroll");

    if (flashMessage) {
        sessionStorage.removeItem("taskflowFlash");
        sessionStorage.removeItem("taskflowScroll");

        window.setTimeout(function () {
            showToast(flashMessage);

            if (scrollPosition !== null) {
                window.scrollTo(0, Number(scrollPosition));
            }
        }, 250);
    }

    /* ----------------------------------------------------------------------
       Animate chart bars after load
       ---------------------------------------------------------------------- */

    window.addEventListener("load", function () {
        document.querySelectorAll(".week-bar__total, .week-bar__done").forEach(
            function (bar) {
                const target = bar.style.height;
                bar.style.height = "0%";

                window.requestAnimationFrame(function () {
                    window.setTimeout(function () {
                        bar.style.height = target;
                    }, 80);
                });
            }
        );
    });

    // Shared toast helper for page-specific scripts.
    window.TaskFlow = window.TaskFlow || {};
    window.TaskFlow.showToast = showToast;
})();
