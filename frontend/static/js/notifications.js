/* ==========================================================================
   TaskFlow notification center
   Persistent notifications, unread badge, dropdown and full-page list.
   ========================================================================== */

(function () {
    "use strict";

    const POLL_INTERVAL_MS = 20000;
    const DROPDOWN_LIMIT = 8;
    const PAGE_LIMIT = 100;

    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const isNotificationsPage =
        document.body.dataset.notificationsPage === "true";

    const center = document.getElementById("notificationCenter");
    const bell = document.getElementById("notificationBell");
    const dropdown = document.getElementById("notificationDropdown");
    const badge = document.getElementById("notificationBadge");
    const list = document.getElementById("notificationList");
    const markAllButton = document.getElementById("notificationMarkAll");
    const unreadLabel = document.getElementById("notificationUnreadLabel");

    const pageList = document.getElementById("notificationsPageList");
    const pageMarkAllButton = document.getElementById("notificationsPageMarkAll");
    const pageCount = document.getElementById("notificationsPageCount");
    const pageUnread = document.getElementById("notificationsPageUnread");

    let notifications = [];
    let unreadCount = 0;
    let pollTimer = null;
    let loading = false;

    const typeLabels = {
        task_assigned: "New task",
        task_updated: "Task updated",
        deadline_updated: "Deadline",
        changes_requested: "Changes requested",
        task_approved: "Approved",
        task_submitted: "Submission",
        task_resubmitted: "Resubmission"
    };

    function getCsrfToken() {
        return csrfMeta ? csrfMeta.getAttribute("content") || "" : "";
    }

    function showToast(message) {
        if (window.TaskFlow && window.TaskFlow.showToast) {
            window.TaskFlow.showToast(message);
        }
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

    async function apiRequest(path, options) {
        const requestOptions = Object.assign(
            {
                credentials: "same-origin",
                headers: {}
            },
            options || {}
        );

        requestOptions.headers = Object.assign(
            {},
            requestOptions.headers || {}
        );

        if ((requestOptions.method || "GET").toUpperCase() !== "GET") {
            requestOptions.headers["X-CSRF-Token"] = getCsrfToken();
        }

        const response = await fetch(path, requestOptions);
        let data = null;

        try {
            data = await response.json();
        } catch (error) {
            data = null;
        }

        if (!response.ok) {
            const requestError = new Error(
                parseError(data, "Could not load notifications.")
            );
            requestError.status = response.status;
            throw requestError;
        }

        return data;
    }

    function formatTimestamp(value) {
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

    function createEmptyState() {
        const empty = document.createElement("div");
        empty.className = "notification-empty";

        const icon = document.createElementNS(
            "http://www.w3.org/2000/svg",
            "svg"
        );
        icon.setAttribute("class", "icon");
        icon.setAttribute("aria-hidden", "true");

        const use = document.createElementNS(
            "http://www.w3.org/2000/svg",
            "use"
        );
        use.setAttribute("href", "#i-bell");
        icon.appendChild(use);

        const title = document.createElement("strong");
        title.textContent = "You're all caught up";

        const copy = document.createElement("span");
        copy.textContent = "New task activity will appear here.";

        empty.appendChild(icon);
        empty.appendChild(title);
        empty.appendChild(copy);

        return empty;
    }

    function createErrorState(message) {
        const empty = document.createElement("div");
        empty.className = "notification-empty notification-empty--error";

        const title = document.createElement("strong");
        title.textContent = "Notifications unavailable";

        const copy = document.createElement("span");
        copy.textContent = message || "Please try again in a moment.";

        empty.appendChild(title);
        empty.appendChild(copy);

        return empty;
    }

    function createNotificationItem(notification) {
        const item = document.createElement("article");
        item.className =
            "notification-item" +
            (notification.is_read ? " is-read" : " is-unread");
        item.dataset.notificationId = String(notification.id);

        const dot = document.createElement("span");
        dot.className = "notification-unread-dot";
        dot.setAttribute("aria-hidden", "true");

        const body = document.createElement("div");
        body.className = "notification-item__body";

        const meta = document.createElement("div");
        meta.className = "notification-item__meta";

        const type = document.createElement("span");
        type.className = "notification-type";
        type.textContent =
            typeLabels[notification.notification_type] ||
            "Notification";

        const time = document.createElement("time");
        time.className = "notification-time";
        time.dateTime = notification.created_at || "";
        time.textContent = formatTimestamp(notification.created_at);

        meta.appendChild(type);
        meta.appendChild(time);

        const message = document.createElement(
            notification.task_url ? "a" : "span"
        );
        message.className = "notification-message";
        message.textContent = notification.message;

        if (notification.task_url) {
            message.href = notification.task_url;
            message.dataset.notificationLink = "true";
        }

        body.appendChild(meta);
        body.appendChild(message);

        if (!notification.is_read) {
            const markRead = document.createElement("button");
            markRead.type = "button";
            markRead.className = "notification-mark-read";
            markRead.dataset.notificationRead = "true";
            markRead.textContent = "Mark as read";
            body.appendChild(markRead);
        }

        item.appendChild(dot);
        item.appendChild(body);

        return item;
    }

    function renderNotifications() {
        if (list) {
            list.replaceChildren();

            if (!notifications.length) {
                list.appendChild(createEmptyState());
            } else {
                notifications
                    .slice(0, DROPDOWN_LIMIT)
                    .forEach(function (notification) {
                        list.appendChild(
                            createNotificationItem(notification)
                        );
                    });
            }
        }

        if (pageList) {
            pageList.replaceChildren();

            if (!notifications.length) {
                pageList.appendChild(createEmptyState());
            } else {
                notifications.forEach(function (notification) {
                    pageList.appendChild(
                        createNotificationItem(notification)
                    );
                });
            }
        }

        updateBadge();
        updateLabels();
    }

    function updateBadge() {
        if (!badge) {
            return;
        }

        badge.hidden = unreadCount === 0;
        badge.textContent = unreadCount > 99 ? "99+" : String(unreadCount);
    }

    function updateLabels() {
        if (unreadLabel) {
            unreadLabel.textContent = unreadCount
                ? unreadCount + " unread"
                : "You're all caught up";
        }

        if (markAllButton) {
            markAllButton.hidden = unreadCount === 0;
        }

        if (pageMarkAllButton) {
            pageMarkAllButton.disabled = unreadCount === 0;
            pageMarkAllButton.textContent = unreadCount === 0
                ? "All caught up"
                : "Mark all as read";
        }

        if (pageUnread) {
            pageUnread.textContent = String(unreadCount);
        }

        if (pageCount) {
            pageCount.textContent = String(notifications.length);
        }
    }

    function updateItemReadState(notificationId) {
        const item = document.querySelector(
            '[data-notification-id="' + notificationId + '"]'
        );

        if (!item) {
            return;
        }

        item.classList.remove("is-unread");
        item.classList.add("is-read");

        const dot = item.querySelector(".notification-unread-dot");
        if (dot) {
            dot.remove();
        }

        const button = item.querySelector("[data-notification-read]");
        if (button) {
            button.remove();
        }
    }

    async function loadNotifications() {
        if (loading) {
            return;
        }

        loading = true;

        try {
            const limit = isNotificationsPage ? PAGE_LIMIT : DROPDOWN_LIMIT;
            const results = await Promise.all([
                apiRequest("/notifications?limit=" + limit),
                apiRequest("/notifications/unread-count")
            ]);

            notifications = Array.isArray(results[0]) ? results[0] : [];
            unreadCount = Number(results[1] && results[1].unread_count) || 0;
            renderNotifications();
        } catch (error) {
            if (list) {
                list.replaceChildren(
                    createErrorState(error.message)
                );
            }

            if (pageList) {
                pageList.replaceChildren(
                    createErrorState(error.message)
                );
            }
        } finally {
            loading = false;
        }
    }

    async function refreshUnreadCount() {
        try {
            const data = await apiRequest("/notifications/unread-count");
            unreadCount = Number(data && data.unread_count) || 0;
            updateBadge();
            updateLabels();
        } catch (error) {
            // Keep the last known count when polling fails.
        }
    }

    async function markOneRead(notificationId) {
        const notification = notifications.find(function (item) {
            return item.id === notificationId;
        });

        if (!notification || notification.is_read) {
            return;
        }

        try {
            await apiRequest(
                "/notifications/" + encodeURIComponent(notificationId) + "/read",
                { method: "PATCH" }
            );

            notification.is_read = true;
            unreadCount = Math.max(0, unreadCount - 1);
            updateItemReadState(notificationId);
            updateBadge();
            updateLabels();
        } catch (error) {
            showToast(error.message || "Could not mark the notification as read.");
        }
    }

    async function markAllRead() {
        if (unreadCount === 0) {
            return;
        }

        try {
            await apiRequest("/notifications/read-all", { method: "PATCH" });

            notifications.forEach(function (notification) {
                notification.is_read = true;
                updateItemReadState(notification.id);
            });

            unreadCount = 0;
            updateBadge();
            updateLabels();
            showToast("All notifications marked as read.");
        } catch (error) {
            showToast(error.message || "Could not mark notifications as read.");
        }
    }

    function openDropdown() {
        if (!dropdown || !bell) {
            return;
        }

        dropdown.hidden = false;
        bell.setAttribute("aria-expanded", "true");
        loadNotifications();
    }

    function closeDropdown() {
        if (!dropdown || !bell) {
            return;
        }

        dropdown.hidden = true;
        bell.setAttribute("aria-expanded", "false");
    }

    function toggleDropdown() {
        if (!dropdown) {
            return;
        }

        if (dropdown.hidden) {
            openDropdown();
        } else {
            closeDropdown();
        }
    }

    if (bell) {
        bell.addEventListener("click", function (event) {
            event.preventDefault();
            event.stopPropagation();
            toggleDropdown();
        });
    }

    if (markAllButton) {
        markAllButton.addEventListener("click", function (event) {
            event.preventDefault();
            event.stopPropagation();
            markAllRead();
        });
    }

    if (pageMarkAllButton) {
        pageMarkAllButton.addEventListener("click", function (event) {
            event.preventDefault();
            markAllRead();
        });
    }

    document.addEventListener("click", function (event) {
        if (
            center &&
            dropdown &&
            !dropdown.hidden &&
            !center.contains(event.target)
        ) {
            closeDropdown();
        }
    });

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && dropdown && !dropdown.hidden) {
            closeDropdown();
        }
    });

    document.addEventListener("click", async function (event) {
        const readButton = event.target.closest("[data-notification-read]");

        if (readButton) {
            event.preventDefault();
            event.stopPropagation();

            const item = readButton.closest("[data-notification-id]");
            if (item) {
                await markOneRead(Number(item.dataset.notificationId));
            }
            return;
        }

        const link = event.target.closest("[data-notification-link]");

        if (!link) {
            return;
        }

        const item = link.closest("[data-notification-id]");

        if (!item) {
            return;
        }

        const notificationId = Number(item.dataset.notificationId);
        const notification = notifications.find(function (entry) {
            return entry.id === notificationId;
        });
        const href = link.getAttribute("href");

        if (!href) {
            return;
        }

        const target = new URL(href, window.location.origin);

        // Re-dispatch hashchange when the link points at the current page so
        // the intern task modal still opens for an unchanged deep link.
        if (
            target.pathname === window.location.pathname &&
            target.hash &&
            target.hash === window.location.hash
        ) {
            event.preventDefault();
            window.dispatchEvent(new HashChangeEvent("hashchange"));
            return;
        }

        // Marking a notification read flips its in-memory flag, so navigate
        // explicitly instead of relying on the browser's default follow.
        if (notification && !notification.is_read) {
            event.preventDefault();
            await markOneRead(notificationId);
            window.location.href = href;
        }
    });

    function startPolling() {
        if (pollTimer) {
            window.clearInterval(pollTimer);
        }

        pollTimer = window.setInterval(function () {
            if (document.hidden) {
                return;
            }

            refreshUnreadCount();

            if (isNotificationsPage || (dropdown && !dropdown.hidden)) {
                loadNotifications();
            }
        }, POLL_INTERVAL_MS);
    }

    if (isNotificationsPage) {
        if (pageMarkAllButton) {
            pageMarkAllButton.hidden = false;
        }
        loadNotifications();
        startPolling();
    } else if (center) {
        updateBadge();
        loadNotifications();
        startPolling();
    }
})();
