(() => {
  const userListEl = document.getElementById("user-list");
  const emptyStateEl = document.getElementById("empty-state");
  const totalCountEl = document.getElementById("total-count");
  const availableCountEl = document.getElementById("available-count");
  const unavailableCountEl = document.getElementById("unavailable-count");
  const availablePctEl = document.getElementById("available-pct");
  const availableProgressEl = document.getElementById("available-progress");
  const visibleCountEl = document.getElementById("visible-count");
  const searchInputEl = document.getElementById("search-input");
  const filterTabs = Array.from(document.querySelectorAll(".filter-tab"));
  const resetFiltersBtn = document.getElementById("reset-filters-btn");
  const refreshBtn = document.getElementById("refresh-btn");
  const syncIndicatorEl = document.getElementById("sync-indicator");
  const syncIndicatorTextEl = document.getElementById("sync-indicator-text");
  const toastEl = document.getElementById("sync-toast");

  const toggleAddBtn = document.getElementById("toggle-add-form-btn");
  const addPanelEl = document.getElementById("add-member-panel");
  const addFormEl = document.getElementById("add-member-form");
  const cancelAddBtn = document.getElementById("cancel-add-btn");

  const state = {
    activeStatus: document.body.dataset.activeStatus || "all",
    searchQuery: searchInputEl ? searchInputEl.value.trim().toLowerCase() : "",
    inFlightIds: new Set(),
    toastTimer: null,
  };

  function setSyncStatus(mode, text) {
    syncIndicatorEl.classList.remove("is-syncing", "is-error");
    if (mode === "syncing") {
      syncIndicatorEl.classList.add("is-syncing");
    } else if (mode === "error") {
      syncIndicatorEl.classList.add("is-error");
    }
    syncIndicatorTextEl.textContent = text;
  }

  function showToast(message, isError = false) {
    if (state.toastTimer) {
      window.clearTimeout(state.toastTimer);
    }
    toastEl.textContent = message;
    toastEl.classList.toggle("is-error", isError);
    toastEl.classList.remove("is-hidden");
    state.toastTimer = window.setTimeout(() => {
      toastEl.classList.add("is-hidden");
    }, 3200);
  }

  function formatTimestamp(isoString) {
    return `Synced ${isoString.replace("T", " ").replace("+00:00", " UTC")}`;
  }

  function getInitials(name) {
    const parts = name.trim().split(/\s+/).filter(Boolean);
    if (parts.length === 0) return "?";
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  }

  function updateSummary(summary) {
    const total = Number(summary.total) || 0;
    const available = Number(summary.available) || 0;
    const unavailable = Number(summary.unavailable) || 0;
    const pct = total > 0 ? Math.round((available / total) * 100) : 0;

    totalCountEl.textContent = String(total);
    availableCountEl.textContent = String(available);
    unavailableCountEl.textContent = String(unavailable);
    availablePctEl.textContent = `${pct}%`;
    availableProgressEl.style.width = `${pct}%`;
  }

  function applyUserStateToCard(card, user) {
    const isAvailable = Boolean(user.is_available);
    card.dataset.available = String(isAvailable);
    card.dataset.name = user.name.toLowerCase();
    card.dataset.role = user.role.toLowerCase();
    card.dataset.department = user.department.toLowerCase();

    card.classList.toggle("is-available", isAvailable);
    card.classList.toggle("is-unavailable", !isAvailable);

    const badge = card.querySelector('[data-role="status-badge"]');
    const statusText = card.querySelector('[data-role="status-text"]');
    const updatedAt = card.querySelector('[data-role="updated-at"]');
    const switchInput = card.querySelector(".switch-input");
    const switchLabel = card.querySelector('[data-role="switch-label"]');

    if (badge) {
      badge.classList.toggle("badge-available", isAvailable);
      badge.classList.toggle("badge-unavailable", !isAvailable);
    }
    if (statusText) {
      statusText.textContent = isAvailable ? "Available" : "Unavailable";
    }
    if (updatedAt && user.updated_at) {
      updatedAt.setAttribute("datetime", user.updated_at);
      updatedAt.textContent = formatTimestamp(user.updated_at);
    }
    if (switchInput) {
      switchInput.checked = isAvailable;
      switchInput.setAttribute("aria-checked", String(isAvailable));
    }
    if (switchLabel) {
      switchLabel.textContent = isAvailable ? "Online" : "Offline";
    }
  }

  function buildUserCard(user) {
    const article = document.createElement("article");
    article.className = "user-card";
    article.dataset.userId = String(user.id);

    const identity = document.createElement("div");
    identity.className = "user-identity";

    const avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.style.backgroundColor = user.avatar_color || "#2563eb";
    avatar.setAttribute("aria-hidden", "true");

    const initialsSpan = document.createElement("span");
    initialsSpan.textContent = getInitials(user.name);
    const avatarDot = document.createElement("span");
    avatarDot.className = "avatar-dot";
    avatarDot.dataset.role = "avatar-dot";
    avatar.append(initialsSpan, avatarDot);

    const meta = document.createElement("div");
    meta.className = "user-meta";

    const nameRow = document.createElement("div");
    nameRow.className = "user-name-row";
    const nameHeading = document.createElement("h2");
    nameHeading.className = "user-name";
    nameHeading.textContent = user.name;
    const deptTag = document.createElement("span");
    deptTag.className = "department-tag";
    deptTag.textContent = user.department;
    nameRow.append(nameHeading, deptTag);

    const roleP = document.createElement("p");
    roleP.className = "user-role";
    roleP.textContent = user.role;
    meta.append(nameRow, roleP);
    identity.append(avatar, meta);

    const statusCol = document.createElement("div");
    statusCol.className = "user-status-column";
    const badge = document.createElement("span");
    badge.className = "status-badge";
    badge.dataset.role = "status-badge";
    const statusDot = document.createElement("span");
    statusDot.className = "status-dot";
    statusDot.setAttribute("aria-hidden", "true");
    const statusText = document.createElement("span");
    statusText.dataset.role = "status-text";
    badge.append(statusDot, statusText);

    const timeEl = document.createElement("time");
    timeEl.className = "updated-at";
    timeEl.dataset.role = "updated-at";
    statusCol.append(badge, timeEl);

    const toggleCol = document.createElement("div");
    toggleCol.className = "user-toggle-column";
    const form = document.createElement("form");
    form.className = "toggle-form";
    form.method = "post";
    form.action = `/users/${user.id}/toggle?status=${state.activeStatus}`;

    const label = document.createElement("label");
    label.className = "switch";
    label.htmlFor = `toggle-user-${user.id}`;

    const input = document.createElement("input");
    input.id = `toggle-user-${user.id}`;
    input.className = "switch-input";
    input.type = "checkbox";
    input.setAttribute("role", "switch");
    input.setAttribute("aria-label", `Toggle availability for ${user.name}`);
    input.dataset.userId = String(user.id);

    const track = document.createElement("span");
    track.className = "switch-track";
    track.setAttribute("aria-hidden", "true");
    const thumb = document.createElement("span");
    thumb.className = "switch-thumb";
    track.append(thumb);

    const stateText = document.createElement("span");
    stateText.className = "switch-state-text";
    stateText.dataset.role = "switch-label";

    label.append(input, track, stateText);
    form.append(label);
    toggleCol.append(form);

    article.append(identity, statusCol, toggleCol);
    applyUserStateToCard(article, user);
    return article;
  }

  function applyConditionalVisibility() {
    const cards = Array.from(userListEl.querySelectorAll(".user-card"));
    let visibleCount = 0;

    for (const card of cards) {
      const isAvailable = card.dataset.available === "true";
      const matchesStatus =
        state.activeStatus === "all" ||
        (state.activeStatus === "available" && isAvailable) ||
        (state.activeStatus === "unavailable" && !isAvailable);

      const haystack = `${card.dataset.name || ""} ${card.dataset.role || ""} ${card.dataset.department || ""}`;
      const matchesQuery = !state.searchQuery || haystack.includes(state.searchQuery);

      const shouldShow = matchesStatus && matchesQuery;
      card.classList.toggle("is-hidden", !shouldShow);
      if (shouldShow) {
        visibleCount += 1;
      }
    }

    visibleCountEl.textContent = `Showing ${visibleCount}`;
    emptyStateEl.classList.toggle("is-hidden", visibleCount > 0);
  }

  function setActiveFilter(nextStatus) {
    state.activeStatus = nextStatus;
    document.body.dataset.activeStatus = nextStatus;
    for (const tab of filterTabs) {
      tab.classList.toggle("is-active", tab.dataset.filter === nextStatus);
    }

    const url = new URL(window.location.href);
    if (nextStatus === "all") {
      url.searchParams.delete("status");
    } else {
      url.searchParams.set("status", nextStatus);
    }
    window.history.replaceState({}, "", url);
    applyConditionalVisibility();
  }

  async function syncAvailabilityToggle(inputEl) {
    const userId = Number(inputEl.dataset.userId);
    if (!Number.isInteger(userId) || state.inFlightIds.has(userId)) {
      return;
    }

    const card = inputEl.closest(".user-card");
    const desiredState = Boolean(inputEl.checked);
    const previousState = !desiredState;

    state.inFlightIds.add(userId);
    inputEl.disabled = true;
    if (card) {
      card.classList.add("is-syncing");
    }
    setSyncStatus("syncing", "Saving...");

    try {
      const response = await fetch(`/api/users/${userId}/availability`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify({ is_available: desiredState }),
      });

      const data = await response.json();
      if (!response.ok || !data.user) {
        throw new Error(data.error || `Server error (${response.status})`);
      }

      if (card) {
        applyUserStateToCard(card, data.user);
      }
      if (data.summary) {
        updateSummary(data.summary);
      }
      applyConditionalVisibility();
      setSyncStatus("synced", "Synced");
      showToast(
        `${data.user.name} is now ${data.user.is_available ? "Available" : "Unavailable"}.`
      );
    } catch (error) {
      // Revert optimistic checkbox toggle so UI stays strictly synchronized with database state
      inputEl.checked = previousState;
      inputEl.setAttribute("aria-checked", String(previousState));
      setSyncStatus("error", "Sync failed");
      showToast(`Could not update availability: ${error.message}`, true);
    } finally {
      state.inFlightIds.delete(userId);
      inputEl.disabled = false;
      if (card) {
        card.classList.remove("is-syncing");
      }
    }
  }

  async function refreshFromDatabase({ silent = false } = {}) {
    if (!silent) {
      setSyncStatus("syncing", "Refreshing...");
    }

    try {
      const response = await fetch("/api/users", {
        headers: { Accept: "application/json" },
        cache: "no-store",
      });
      const data = await response.json();
      if (!response.ok || !Array.isArray(data.users)) {
        throw new Error(data.error || `Failed to load users (${response.status})`);
      }

      const existingCards = new Map();
      for (const card of userListEl.querySelectorAll(".user-card")) {
        existingCards.set(Number(card.dataset.userId), card);
      }

      const incomingIds = new Set();
      for (const user of data.users) {
        incomingIds.add(user.id);
        if (state.inFlightIds.has(user.id)) {
          continue;
        }
        const existingCard = existingCards.get(user.id);
        if (existingCard) {
          applyUserStateToCard(existingCard, user);
        } else {
          userListEl.append(buildUserCard(user));
        }
      }

      for (const [id, card] of existingCards.entries()) {
        if (!incomingIds.has(id)) {
          card.remove();
        }
      }

      if (data.summary) {
        updateSummary(data.summary);
      }
      applyConditionalVisibility();
      setSyncStatus("synced", "Synced");
      if (!silent) {
        showToast("Synchronized with database.");
      }
    } catch (error) {
      setSyncStatus("error", "Sync failed");
      if (!silent) {
        showToast(`Refresh failed: ${error.message}`, true);
      }
    }
  }

  function setAddPanelOpen(open) {
    addPanelEl.classList.toggle("is-hidden", !open);
    toggleAddBtn.setAttribute("aria-expanded", String(open));
    if (open) {
      const nameInput = document.getElementById("new-name");
      if (nameInput) nameInput.focus();
    }
  }

  userListEl.addEventListener("change", (event) => {
    const target = event.target;
    if (target instanceof HTMLInputElement && target.classList.contains("switch-input")) {
      syncAvailabilityToggle(target);
    }
  });

  for (const tab of filterTabs) {
    tab.addEventListener("click", (event) => {
      event.preventDefault();
      setActiveFilter(tab.dataset.filter || "all");
    });
  }

  if (searchInputEl) {
    searchInputEl.addEventListener("input", () => {
      state.searchQuery = searchInputEl.value.trim().toLowerCase();
      applyConditionalVisibility();
    });
  }

  if (resetFiltersBtn) {
    resetFiltersBtn.addEventListener("click", () => {
      if (searchInputEl) {
        searchInputEl.value = "";
      }
      state.searchQuery = "";
      setActiveFilter("all");
    });
  }

  if (refreshBtn) {
    refreshBtn.addEventListener("click", () => {
      refreshFromDatabase({ silent: false });
    });
  }

  if (toggleAddBtn) {
    toggleAddBtn.addEventListener("click", () => {
      const isCurrentlyHidden = addPanelEl.classList.contains("is-hidden");
      setAddPanelOpen(isCurrentlyHidden);
    });
  }

  if (cancelAddBtn) {
    cancelAddBtn.addEventListener("click", () => {
      addFormEl.reset();
      setAddPanelOpen(false);
    });
  }

  if (addFormEl) {
    addFormEl.addEventListener("submit", async (event) => {
      event.preventDefault();
      const formData = new FormData(addFormEl);
      const name = String(formData.get("name") || "").trim();
      const role = String(formData.get("role") || "").trim();
      const department = String(formData.get("department") || "").trim();
      const isAvailable = Boolean(document.getElementById("new-available").checked);

      if (!name || !role || !department) {
        showToast("Please fill in name, role, and department.", true);
        return;
      }

      setSyncStatus("syncing", "Saving...");
      try {
        const response = await fetch("/api/users", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Accept: "application/json",
          },
          body: JSON.stringify({
            name,
            role,
            department,
            is_available: isAvailable,
          }),
        });
        const data = await response.json();
        if (!response.ok || !data.user) {
          throw new Error(data.error || `Server error (${response.status})`);
        }

        userListEl.append(buildUserCard(data.user));
        if (data.summary) {
          updateSummary(data.summary);
        }
        applyConditionalVisibility();
        addFormEl.reset();
        document.getElementById("new-available").checked = true;
        setAddPanelOpen(false);
        setSyncStatus("synced", "Synced");
        showToast(`Added ${data.user.name} to the roster.`);
      } catch (error) {
        setSyncStatus("error", "Sync failed");
        showToast(`Could not add member: ${error.message}`, true);
      }
    });
  }

  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") {
      refreshFromDatabase({ silent: true });
    }
  });
})();
