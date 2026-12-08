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
    const csrfMeta = document.querySelector('meta[name="csrf-token"]');

    let toastTimer = null;

    function getCsrfToken() {
        return csrfMeta ? csrfMeta.getAttribute("content") || "" : "";
    }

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
            const deliverablesField = document.getElementById("taskDeliverables");
            const expectedDeliverables = deliverablesField
                ? deliverablesField.value.trim()
                : "";
            const issueType = document.getElementById("taskType").value;
            const priority = document.getElementById("taskPriority").value;
            const dueDate = document.getElementById("taskDueDate").value;
            const assigneeField = document.getElementById("taskAssignee");
            const assignedToIds = assigneeField && assigneeField.multiple
                ? Array.from(assigneeField.selectedOptions)
                    .map(function (option) {
                        return Number(option.value);
                    })
                    .filter(function (value) {
                        return Number.isInteger(value) && value > 0;
                    })
                : (assigneeField && assigneeField.value
                    ? [Number(assigneeField.value)]
                    : []);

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
                expected_deliverables: expectedDeliverables || null,
                issue_type: issueType,
                priority: priority,
                due_date: dueDate || null,
                assigned_to_ids: assignedToIds.length ? assignedToIds : null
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
                            "Content-Type": "application/json",
                            "X-CSRF-Token": getCsrfToken()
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

    const reviewModal = document.getElementById("reviewModal");
    const reviewForm = document.getElementById("reviewForm");
    const reviewTaskId = document.getElementById("reviewTaskId");
    const reviewAction = document.getElementById("reviewAction");
    const reviewSummary = document.getElementById("reviewSummary");
    const reviewFeedback = document.getElementById("reviewFeedback");
    const reviewFeedbackLabel = document.getElementById("reviewFeedbackLabel");
    const reviewFeedbackHint = document.getElementById("reviewFeedbackHint");
    const reviewFormError = document.getElementById("reviewFormError");
    const reviewSubmitBtn = document.getElementById("reviewSubmitBtn");
    const reviewModalTitle = document.getElementById("reviewModalTitle");
    const reviewModalEyebrow = document.getElementById("reviewModalEyebrow");

    document.addEventListener("click", function (event) {
        const button = event.target.closest("[data-review-task]");

        if (!button || !reviewModal) {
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
        const titleNode = card
            ? card.querySelector(".review-item__title, h5")
            : document.querySelector(".task-detail-heading h1");
        const keyNode = card
            ? card.querySelector(".issue-key")
            : document.querySelector(".task-detail-heading .eyebrow");
        const taskTitle = card && card.dataset.title
            ? card.dataset.title
            : (titleNode ? titleNode.textContent.trim() : "this task");
        const taskKey = card && card.dataset.key
            ? card.dataset.key
            : (keyNode ? keyNode.textContent.trim() : "");

        reviewTaskId.value = taskId;
        reviewAction.value = action;
        reviewFeedback.value = "";
        reviewFormError.hidden = true;

        reviewSummary.textContent =
            (taskKey ? taskKey + " · " : "") + taskTitle;

        if (action === "approve") {
            reviewModalEyebrow.textContent = "Approve work";
            reviewModalTitle.textContent = "Approve & complete";
            reviewFeedbackLabel.textContent = "Review note (optional)";
            reviewFeedbackHint.textContent =
                "Optionally leave a note for the intern.";
            reviewFeedback.placeholder =
                "Great work — approved. Add an optional note...";
            reviewSubmitBtn.textContent = "Approve task";
        } else {
            reviewModalEyebrow.textContent = "Request changes";
            reviewModalTitle.textContent = "Send back for changes";
            reviewFeedbackLabel.textContent = "What needs to change?";
            reviewFeedbackHint.textContent =
                "Required — the intern will see this feedback.";
            reviewFeedback.placeholder =
                "Explain what needs to be corrected before resubmission...";
            reviewSubmitBtn.textContent = "Send back";
        }

        openModal("reviewModal");
        window.setTimeout(function () {
            reviewFeedback.focus();
        }, 140);
    });

    if (reviewForm) {
        reviewForm.addEventListener("submit", async function (event) {
            event.preventDefault();

            const taskId = reviewTaskId.value;
            const action = reviewAction.value;
            const feedback = reviewFeedback.value.trim();

            reviewFormError.hidden = true;

            if (!taskId || !action) {
                return;
            }

            if (action === "request_changes" && !feedback) {
                reviewFormError.textContent =
                    "Add feedback explaining what the intern should change.";
                reviewFormError.hidden = false;
                reviewFeedback.focus();
                return;
            }

            const originalLabel = reviewSubmitBtn.textContent;

            reviewSubmitBtn.disabled = true;
            reviewSubmitBtn.textContent = "Saving...";

            try {
                const response = await fetch(
                    "/web/manager/tasks/" + encodeURIComponent(taskId) + "/review",
                    {
                        method: "POST",
                        headers: {
                            "Content-Type": "application/json",
                            "X-CSRF-Token": getCsrfToken()
                        },
                        body: JSON.stringify({
                            action: action,
                            feedback: feedback || null
                        }),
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
                reviewFormError.textContent =
                    error.message || "Could not update this task.";
                reviewFormError.hidden = false;
                reviewSubmitBtn.disabled = false;
                reviewSubmitBtn.textContent = originalLabel;
            }
        });
    }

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

    /* ----------------------------------------------------------------------
       Manager accounts (company administrators only)
       ---------------------------------------------------------------------- */

    const invitationForm = document.getElementById("invitationForm");
    const invitationList = document.getElementById("invitationList");
    const invitationCount = document.getElementById("invitationCount");
    const invitationResult = document.getElementById("invitationResult");
    const invitationEmailValue = document.getElementById("invitationEmailValue");
    const invitationTempPassword = document.getElementById("invitationTempPassword");
    const invitationExpiry = document.getElementById("invitationExpiry");
    const invitationFormError = document.getElementById("invitationFormError");
    const invitationSubmitBtn = document.getElementById("invitationSubmitBtn");
    const copyInvitationPassword = document.getElementById("copyInvitationPassword");

    function setInvitationError(message) {
        if (!invitationFormError) {
            return;
        }

        invitationFormError.textContent = message || "";
        invitationFormError.hidden = !message;
    }

    function formatInvitationDate(value) {
        if (!value) {
            return "";
        }

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {
            return "";
        }

        return date.toLocaleString(undefined, {
            month: "short",
            day: "numeric",
            year: "numeric",
            hour: "numeric",
            minute: "2-digit"
        });
    }

    function showTemporaryPassword(data) {
        if (!invitationResult) {
            return;
        }

        if (invitationEmailValue) {
            invitationEmailValue.textContent = data.email || "";
        }

        if (invitationTempPassword) {
            invitationTempPassword.textContent =
                data.temporary_password || "";
        }

        if (invitationExpiry) {
            const expires = formatInvitationDate(data.expires_at);
            invitationExpiry.textContent = expires
                ? "Expires " + expires
                : "";
        }

        invitationResult.hidden = false;
    }

    function renderInvitations(items) {
        if (!invitationList) {
            return;
        }

        invitationList.replaceChildren();

        if (invitationCount) {
            invitationCount.textContent = String(items.length);
        }

        if (!items.length) {
            const empty = document.createElement("p");
            empty.className = "invite-empty";
            empty.textContent = "No manager accounts yet.";
            invitationList.appendChild(empty);
            return;
        }

        items.forEach(function (invitation) {
            const row = document.createElement("div");
            row.className = "invite-row";

            const info = document.createElement("div");
            info.className = "invite-row__info";

            const name = document.createElement("strong");
            name.textContent = invitation.full_name || invitation.email;

            const meta = document.createElement("span");
            meta.textContent =
                invitation.email +
                " · " +
                invitation.status +
                " · expires " +
                formatInvitationDate(invitation.expires_at);

            info.appendChild(name);
            info.appendChild(meta);

            const actions = document.createElement("div");
            actions.className = "invite-actions";

            const badge = document.createElement("span");
            badge.className = "invite-status invite-status--" + invitation.status;
            badge.textContent = invitation.status;

            actions.appendChild(badge);

            const reset = document.createElement("button");
            reset.type = "button";
            reset.className = "invite-reset";
            reset.textContent = invitation.status === "revoked"
                ? "Reactivate"
                : "Reset password";
            reset.addEventListener("click", function () {
                resetInvitation(invitation.id, reset);
            });
            actions.appendChild(reset);

            if (invitation.status === "pending") {
                const revoke = document.createElement("button");
                revoke.type = "button";
                revoke.className = "invite-revoke";
                revoke.textContent = "Revoke";
                revoke.addEventListener("click", function () {
                    revokeInvitation(invitation.id, revoke);
                });
                actions.appendChild(revoke);
            }

            row.appendChild(info);
            row.appendChild(actions);

            invitationList.appendChild(row);
        });
    }

    async function loadInvitations() {
        if (!invitationList) {
            return;
        }

        try {
            const response = await fetch("/manager/invitations", {
                credentials: "same-origin"
            });
            let data = null;

            try {
                data = await response.json();
            } catch (error) {
                data = null;
            }

            if (!response.ok) {
                throw new Error(
                    parseError(data, "Could not load manager accounts.")
                );
            }

            renderInvitations(Array.isArray(data) ? data : []);
        } catch (error) {
            invitationList.replaceChildren();

            const empty = document.createElement("p");
            empty.className = "invite-empty";
            empty.textContent =
                error.message || "Could not load manager accounts.";
            invitationList.appendChild(empty);
        }
    }

    async function revokeInvitation(invitationId, button) {
        button.disabled = true;
        button.textContent = "Revoking...";

        try {
            const response = await fetch(
                "/manager/invitations/" +
                    encodeURIComponent(invitationId) +
                    "/revoke",
                {
                    method: "POST",
                    headers: {
                        "X-CSRF-Token": getCsrfToken()
                    },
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
                    parseError(data, "Could not revoke invitation.")
                );
            }

            showToast("Manager account revoked.");
            loadInvitations();
        } catch (error) {
            button.disabled = false;
            button.textContent = "Revoke";
            showToast(error.message || "Could not revoke invitation.");
        }
    }

    async function resetInvitation(invitationId, button) {
        const originalLabel = button.textContent;

        button.disabled = true;
        button.textContent = "Resetting...";

        try {
            const response = await fetch(
                "/manager/invitations/" +
                    encodeURIComponent(invitationId) +
                    "/reset-password",
                {
                    method: "POST",
                    headers: {
                        "X-CSRF-Token": getCsrfToken()
                    },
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
                    parseError(data, "Could not reset the password.")
                );
            }

            showTemporaryPassword(data);
            showToast("New temporary password generated.");
            loadInvitations();
        } catch (error) {
            button.disabled = false;
            button.textContent = originalLabel;
            showToast(error.message || "Could not reset the password.");
        }
    }

    if (invitationForm) {
        loadInvitations();

        invitationForm.addEventListener("submit", async function (event) {
            event.preventDefault();
            setInvitationError("");

            if (invitationResult) {
                invitationResult.hidden = true;
            }

            const emailField = document.getElementById("inviteEmail");
            const nameField = document.getElementById("inviteName");
            const daysField = document.getElementById("inviteDays");
            const email = emailField.value.trim();
            const fullName = nameField ? nameField.value.trim() : "";
            const days = Number(daysField.value) || 7;

            if (!email) {
                setInvitationError("Enter the manager's email address.");
                emailField.focus();
                return;
            }

            const originalLabel = invitationSubmitBtn.textContent;

            invitationSubmitBtn.disabled = true;
            invitationSubmitBtn.textContent = "Creating...";

            try {
                const response = await fetch("/manager/invitations", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        "X-CSRF-Token": getCsrfToken()
                    },
                    credentials: "same-origin",
                    body: JSON.stringify({
                        email: email,
                        full_name: fullName || null,
                        expires_in_days: days
                    })
                });

                let data = null;

                try {
                    data = await response.json();
                } catch (error) {
                    data = null;
                }

                if (!response.ok) {
                    throw new Error(
                        parseError(data, "Could not create manager account.")
                    );
                }

                showTemporaryPassword(data);
                invitationForm.reset();
                daysField.value = "7";
                showToast(
                    "Manager account created. Share the temporary password."
                );
                loadInvitations();
            } catch (error) {
                setInvitationError(
                    error.message || "Could not create manager account."
                );
            } finally {
                invitationSubmitBtn.disabled = false;
                invitationSubmitBtn.textContent = originalLabel;
            }
        });
    }

    if (copyInvitationPassword && invitationTempPassword) {
        copyInvitationPassword.addEventListener("click", async function () {
            const password = invitationTempPassword.textContent.trim();

            if (!password) {
                return;
            }

            try {
                await navigator.clipboard.writeText(password);
                showToast("Temporary password copied.");
            } catch (error) {
                showToast(
                    "Could not copy automatically. Select the password and copy it."
                );
            }
        });
    }

    /* ----------------------------------------------------------------------
       Team assignment
       ---------------------------------------------------------------------- */

    const assignInternList = document.getElementById("assignInternList");
    const assignInternSearch = document.getElementById("assignInternSearch");
    const teamFormError = document.getElementById("teamFormError");

    function setTeamError(message) {
        if (!teamFormError) {
            return;
        }

        teamFormError.textContent = message || "";
        teamFormError.hidden = !message;
    }

    if (assignInternSearch && assignInternList) {
        assignInternSearch.addEventListener("input", function () {
            const query = assignInternSearch.value.trim().toLowerCase();

            assignInternList
                .querySelectorAll("[data-intern-row]")
                .forEach(function (row) {
                    const haystack = (row.dataset.search || "").toLowerCase();
                    row.hidden = query !== "" && !haystack.includes(query);
                });
        });
    }

    document.addEventListener("click", async function (event) {
        const button = event.target.closest("[data-assign-intern]");

        if (!button) {
            return;
        }

        event.preventDefault();
        setTeamError("");

        const internId = button.dataset.assignIntern;
        const row = button.closest(".assign-intern-row");
        const originalLabel = button.textContent.trim();

        button.disabled = true;
        button.textContent = "Assigning...";

        try {
            const response = await fetch("/web/team/assign-intern", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRF-Token": getCsrfToken()
                },
                credentials: "same-origin",
                body: JSON.stringify({
                    intern_id: Number(internId)
                })
            });

            let data = null;

            try {
                data = await response.json();
            } catch (error) {
                data = null;
            }

            if (!response.ok) {
                throw new Error(
                    parseError(data, "Could not assign this intern.")
                );
            }

            button.textContent = "Assigned";

            if (row) {
                row.classList.add("is-assigned");
            }

            showToast("Intern added to your team.");

            window.setTimeout(function () {
                window.location.reload();
            }, 450);
        } catch (error) {
            button.disabled = false;
            button.textContent = originalLabel;
            setTeamError(error.message || "Could not assign this intern.");
        }
    });

    // Shared toast helper for page-specific scripts.
    window.TaskFlow = window.TaskFlow || {};
    window.TaskFlow.showToast = showToast;
    window.TaskFlow.openModal = openModal;
    window.TaskFlow.closeModal = closeModal;
    window.TaskFlow.csrfToken = getCsrfToken;

    if (
        new URLSearchParams(window.location.search).get(
            "password_changed"
        ) === "1"
    ) {
        showToast("Password updated successfully.");
    }
})();
