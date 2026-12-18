(() => {
  "use strict";

  const MAX_TWEET_LENGTH = 280;

  const state = {
    entries: [],
    updatesById: new Map(),
    categories: [],
    selectedCategory: "All",
    searchQuery: "",
    selectedUpdateId: null,
    isLoading: false,
  };

  const els = {
    refreshBtn: document.getElementById("refresh-btn"),
    refreshLabel: document.querySelector("#refresh-btn .refresh-label"),
    metaStatus: document.getElementById("meta-status"),
    searchInput: document.getElementById("search-input"),
    categoryFilters: document.getElementById("category-filters"),
    errorBanner: document.getElementById("error-banner"),
    feedContainer: document.getElementById("feed-container"),
    clearSelectionBtn: document.getElementById("clear-selection-btn"),
    composerEmpty: document.getElementById("composer-empty"),
    composerActive: document.getElementById("composer-active"),
    selectedMeta: document.getElementById("selected-meta"),
    tweetTextarea: document.getElementById("tweet-textarea"),
    includeLinkChk: document.getElementById("include-link-chk"),
    includeTagsChk: document.getElementById("include-tags-chk"),
    resetDraftBtn: document.getElementById("reset-draft-btn"),
    charCounter: document.getElementById("char-counter"),
    copyTweetBtn: document.getElementById("copy-tweet-btn"),
    tweetIntentLink: document.getElementById("tweet-intent-link"),
  };

  function setLoading(loading) {
    state.isLoading = loading;
    els.refreshBtn.disabled = loading;
    els.refreshBtn.classList.toggle("is-loading", loading);
    els.refreshLabel.textContent = loading ? "Refreshing..." : "Refresh";
  }

  function showError(message) {
    if (!message) {
      els.errorBanner.textContent = "";
      els.errorBanner.classList.add("hidden");
      return;
    }
    els.errorBanner.textContent = message;
    els.errorBanner.classList.remove("hidden");
  }

  function formatTimestamp(isoString) {
    if (!isoString) return "";
    const date = new Date(isoString);
    if (Number.isNaN(date.getTime())) return "";
    return date.toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  }

  function buildTweetDraft(update) {
    const includeLink = els.includeLinkChk.checked;
    const includeTags = els.includeTagsChk.checked;

    const prefix = `BigQuery ${update.category} (${update.date}): `;
    const suffixParts = [];
    if (includeTags) suffixParts.push("#BigQuery #GoogleCloud");
    if (includeLink && update.link) suffixParts.push(update.link);
    const suffix = suffixParts.length ? `\n${suffixParts.join(" ")}` : "";

    const availableForBody = MAX_TWEET_LENGTH - prefix.length - suffix.length;
    let body = update.text.trim();

    if (availableForBody <= 10) {
      return `${prefix}${suffix}`.slice(0, MAX_TWEET_LENGTH);
    }

    if (body.length > availableForBody) {
      const cut = body.slice(0, availableForBody - 3);
      const lastSpace = cut.lastIndexOf(" ");
      body = (lastSpace > 20 ? cut.slice(0, lastSpace) : cut).trimEnd() + "...";
    }

    return `${prefix}${body}${suffix}`;
  }

  function updateTweetControls() {
    const text = els.tweetTextarea.value;
    const length = text.length;
    els.charCounter.textContent = `${length} / ${MAX_TWEET_LENGTH}`;
    els.charCounter.classList.toggle("is-over", length > MAX_TWEET_LENGTH);

    const hasContent = text.trim().length > 0 && state.selectedUpdateId !== null;
    els.tweetIntentLink.classList.toggle("is-disabled", !hasContent);
    els.copyTweetBtn.disabled = !hasContent;

    if (hasContent) {
      const url = new URL("https://twitter.com/intent/tweet");
      url.searchParams.set("text", text);
      els.tweetIntentLink.href = url.toString();
    } else {
      els.tweetIntentLink.href = "#";
    }
  }

  function renderComposer() {
    const selected = state.selectedUpdateId
      ? state.updatesById.get(state.selectedUpdateId)
      : null;

    if (!selected) {
      els.composerEmpty.classList.remove("hidden");
      els.composerActive.classList.add("hidden");
      els.clearSelectionBtn.classList.add("hidden");
      els.tweetTextarea.value = "";
      updateTweetControls();
      return;
    }

    els.composerEmpty.classList.add("hidden");
    els.composerActive.classList.remove("hidden");
    els.clearSelectionBtn.classList.remove("hidden");

    els.selectedMeta.replaceChildren();
    const topRow = document.createElement("div");
    topRow.className = "selected-meta-top";

    const badge = document.createElement("span");
    badge.className = "category-badge";
    badge.dataset.category = selected.category.toLowerCase();
    badge.textContent = selected.category;

    const dateSpan = document.createElement("span");
    dateSpan.textContent = selected.date;

    topRow.append(badge, dateSpan);

    const excerpt = document.createElement("div");
    excerpt.className = "selected-meta-excerpt";
    excerpt.textContent = selected.text;

    els.selectedMeta.append(topRow, excerpt);
    els.tweetTextarea.value = buildTweetDraft(selected);
    updateTweetControls();
  }

  function selectUpdate(updateId) {
    state.selectedUpdateId = updateId;
    document.querySelectorAll(".update-card").forEach((card) => {
      const isSelected = card.dataset.updateId === updateId;
      card.classList.toggle("is-selected", isSelected);
      const btn = card.querySelector(".select-btn");
      if (btn) {
        btn.textContent = isSelected ? "Selected" : "Select to Tweet";
        btn.setAttribute("aria-pressed", String(isSelected));
      }
    });
    renderComposer();
  }

  function renderCategoryFilters() {
    const categories = ["All", ...state.categories];
    els.categoryFilters.replaceChildren();

    categories.forEach((cat) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "filter-chip";
      if (state.selectedCategory === cat) {
        btn.classList.add("is-active");
      }
      btn.textContent = cat;
      btn.addEventListener("click", () => {
        state.selectedCategory = cat;
        renderCategoryFilters();
        renderFeed();
      });
      els.categoryFilters.appendChild(btn);
    });
  }

  function renderFeed() {
    const query = state.searchQuery.trim().toLowerCase();
    const activeCat = state.selectedCategory;

    els.feedContainer.replaceChildren();
    let renderedUpdates = 0;

    state.entries.forEach((entry) => {
      const filteredUpdates = entry.updates.filter((item) => {
        const matchesCat = activeCat === "All" || item.category === activeCat;
        const matchesQuery =
          !query ||
          item.text.toLowerCase().includes(query) ||
          item.category.toLowerCase().includes(query) ||
          entry.date.toLowerCase().includes(query);
        return matchesCat && matchesQuery;
      });

      if (filteredUpdates.length === 0) return;
      renderedUpdates += filteredUpdates.length;

      const group = document.createElement("section");
      group.className = "date-group";

      const header = document.createElement("div");
      header.className = "date-header";

      const heading = document.createElement("h2");
      heading.textContent = entry.date;

      const docsLink = document.createElement("a");
      docsLink.className = "date-docs-link";
      docsLink.href = entry.link;
      docsLink.target = "_blank";
      docsLink.rel = "noopener noreferrer";
      docsLink.textContent = "Docs anchor ↗";

      header.append(heading, docsLink);
      group.appendChild(header);

      filteredUpdates.forEach((item) => {
        const isSelected = state.selectedUpdateId === item.id;
        const card = document.createElement("article");
        card.className = "update-card" + (isSelected ? " is-selected" : "");
        card.dataset.updateId = item.id;

        const top = document.createElement("div");
        top.className = "update-card-top";

        const badge = document.createElement("span");
        badge.className = "category-badge";
        badge.dataset.category = item.category.toLowerCase();
        badge.textContent = item.category;

        const selectBtn = document.createElement("button");
        selectBtn.type = "button";
        selectBtn.className = "select-btn";
        selectBtn.setAttribute("aria-pressed", String(isSelected));
        selectBtn.textContent = isSelected ? "Selected" : "Select to Tweet";
        selectBtn.addEventListener("click", (event) => {
          event.stopPropagation();
          selectUpdate(item.id);
        });

        top.append(badge, selectBtn);

        const body = document.createElement("div");
        body.className = "update-body";
        body.innerHTML = item.html;

        card.addEventListener("click", (event) => {
          if (event.target.closest("a, button")) return;
          selectUpdate(item.id);
        });

        card.append(top, body);
        group.appendChild(card);
      });

      els.feedContainer.appendChild(group);
    });

    if (renderedUpdates === 0) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.textContent = state.entries.length
        ? "No release note updates match your current filter."
        : "No release notes available.";
      els.feedContainer.appendChild(empty);
    }
  }

  async function loadReleaseNotes() {
    if (state.isLoading) return;
    setLoading(true);
    showError("");

    try {
      const response = await fetch(`/api/release-notes?t=${Date.now()}`, {
        cache: "no-store",
      });
      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.error || `Failed to load feed (HTTP ${response.status}).`);
      }

      state.entries = data.entries || [];
      state.categories = data.categories || [];
      state.updatesById.clear();
      state.entries.forEach((entry) => {
        entry.updates.forEach((item) => {
          state.updatesById.set(item.id, item);
        });
      });

      if (state.selectedCategory !== "All" && !state.categories.includes(state.selectedCategory)) {
        state.selectedCategory = "All";
      }

      if (state.selectedUpdateId && !state.updatesById.has(state.selectedUpdateId)) {
        state.selectedUpdateId = null;
      }

      const timeStr = formatTimestamp(data.fetched_at);
      els.metaStatus.textContent =
        `${data.total_updates} updates across ${data.total_entries} dates` +
        (timeStr ? ` · Refreshed ${timeStr}` : "");

      renderCategoryFilters();
      renderFeed();
      renderComposer();
    } catch (err) {
      showError(err.message || "Unable to fetch BigQuery release notes.");
      if (state.entries.length === 0) {
        els.feedContainer.replaceChildren();
        const empty = document.createElement("div");
        empty.className = "empty-state";
        empty.textContent = "Could not load release notes. Click Refresh to try again.";
        els.feedContainer.appendChild(empty);
        els.metaStatus.textContent = "Fetch failed";
      }
    } finally {
      setLoading(false);
    }
  }

  els.refreshBtn.addEventListener("click", loadReleaseNotes);

  els.searchInput.addEventListener("input", (event) => {
    state.searchQuery = event.target.value;
    renderFeed();
  });

  els.clearSelectionBtn.addEventListener("click", () => {
    selectUpdate(null);
  });

  els.tweetTextarea.addEventListener("input", updateTweetControls);

  function rebuildDraftFromSelected() {
    const selected = state.selectedUpdateId
      ? state.updatesById.get(state.selectedUpdateId)
      : null;
    if (!selected) return;
    els.tweetTextarea.value = buildTweetDraft(selected);
    updateTweetControls();
  }

  els.includeLinkChk.addEventListener("change", rebuildDraftFromSelected);
  els.includeTagsChk.addEventListener("change", rebuildDraftFromSelected);
  els.resetDraftBtn.addEventListener("click", rebuildDraftFromSelected);

  els.copyTweetBtn.addEventListener("click", async () => {
    const text = els.tweetTextarea.value.trim();
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      const original = els.copyTweetBtn.textContent;
      els.copyTweetBtn.textContent = "Copied!";
      setTimeout(() => {
        els.copyTweetBtn.textContent = original;
      }, 1400);
    } catch {
      els.tweetTextarea.select();
    }
  });

  loadReleaseNotes();
})();
