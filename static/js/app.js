/**
 * app.js — Dashboard UI logic for SubsetGuard.
 * Talks to Flask API (same origin — no CORS setup needed).
 */

(function () {
  const $ = (id) => document.getElementById(id);

  const els = {
    healthBadge: $("health-badge"),
    batchSelect: $("batch-select"),
    csvFile: $("csv-file"),
    btnSeed: $("btn-seed"),
    btnDetect: $("btn-detect"),
    btnRefreshAlerts: $("btn-refresh-alerts"),
    detectForm: $("detect-form"),
    txTableBody: $("tx-table-body"),
    txCount: $("tx-count"),
    alertsContainer: $("alerts-container"),
    resultsSummary: $("results-summary"),
    toast: $("toast"),
    target: $("target"),
    tolerance: $("tolerance"),
    minSubset: $("min-subset"),
    maxSolutions: $("max-solutions"),
  };

  /** Set of transaction IDs highlighted across the main table */
  let highlightedIds = new Set();

  function showToast(message, type = "success") {
    els.toast.hidden = false;
    els.toast.textContent = message;
    els.toast.className = `toast ${type}`;
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => {
      els.toast.hidden = true;
    }, 4000);
  }

  function formatMoney(n) {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: "USD",
    }).format(n);
  }

  function getSelectedBatchId() {
    const val = els.batchSelect.value;
    return val ? parseInt(val, 10) : null;
  }

  async function checkHealth() {
    try {
      await API.health();
      els.healthBadge.textContent = "API online";
      els.healthBadge.className = "badge badge-ok";
    } catch {
      els.healthBadge.textContent = "API offline";
      els.healthBadge.className = "badge badge-error";
    }
  }

  async function loadBatches(selectId = null) {
    const data = await API.batches();
    const current = selectId ?? getSelectedBatchId();

    els.batchSelect.innerHTML = '<option value="">— Select a batch —</option>';
    for (const batch of data.batches) {
      const opt = document.createElement("option");
      opt.value = batch.id;
      opt.textContent = `#${batch.id} — ${batch.filename} (${batch.transaction_count} txs)`;
      els.batchSelect.appendChild(opt);
    }

    if (current && data.batches.some((b) => b.id === current)) {
      els.batchSelect.value = String(current);
    }
  }

  function renderTransactions(transactions) {
    highlightedIds = new Set();

    if (!transactions.length) {
      els.txTableBody.innerHTML =
        '<tr><td colspan="5" class="empty">No transactions in this batch</td></tr>';
      els.txCount.textContent = "0 rows";
      return;
    }

    els.txCount.textContent = `${transactions.length} row${transactions.length === 1 ? "" : "s"}`;

    els.txTableBody.innerHTML = transactions
      .map(
        (tx) => `
      <tr data-id="${tx.id}">
        <td>${tx.id}</td>
        <td class="amount-cell">${formatMoney(tx.amount)}</td>
        <td>${escapeHtml(tx.description || "—")}</td>
        <td>${escapeHtml(tx.transaction_date || "—")}</td>
        <td>${escapeHtml(tx.account_id || "—")}</td>
      </tr>`,
      )
      .join("");
  }

  function highlightTransactionIds(ids) {
    highlightedIds = new Set(ids);
    els.txTableBody.querySelectorAll("tr[data-id]").forEach((row) => {
      const id = parseInt(row.dataset.id, 10);
      row.classList.toggle("highlight", highlightedIds.has(id));
    });
  }

  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
  }

  function renderAlerts(alerts, summaryText) {
    els.resultsSummary.textContent = summaryText;

    if (!alerts.length) {
      els.alertsContainer.innerHTML =
        '<div class="empty-state">No suspicious subsets found for this target.</div>';
      return;
    }

    const allHighlight = new Set();
    const cards = alerts.map((alert, index) => {
      const txs = alert.transactions || [];
      txs.forEach((t) => allHighlight.add(t.id));

      const rows = txs
        .map(
          (tx) => `
        <tr>
          <td>${tx.id}</td>
          <td class="amount-cell">${formatMoney(tx.amount)}</td>
          <td>${escapeHtml(tx.description || "—")}</td>
          <td>${escapeHtml(tx.transaction_date || "—")}</td>
          <td>${escapeHtml(tx.account_id || "—")}</td>
        </tr>`,
        )
        .join("");

      return `
        <article class="alert-card">
          <header>
            <h3>Alert #${index + 1}</h3>
            <span class="alert-meta">Total: <strong>${formatMoney(alert.total)}</strong></span>
            <span class="alert-meta">${txs.length} transaction(s)</span>
            ${alert.run_id ? `<span class="alert-meta">Run ${alert.run_id}</span>` : ""}
          </header>
          <table>
            <thead>
              <tr>
                <th>ID</th><th>Amount</th><th>Description</th><th>Date</th><th>Account</th>
              </tr>
            </thead>
            <tbody>${rows}</tbody>
          </table>
        </article>`;
    });

    els.alertsContainer.innerHTML = cards.join("");
    highlightTransactionIds([...allHighlight]);
  }

  async function loadTransactionsForBatch(batchId) {
    const data = await API.transactions(batchId);
    renderTransactions(data.transactions);
  }

  async function onBatchChange() {
    const batchId = getSelectedBatchId();
    els.alertsContainer.innerHTML = "";
    els.resultsSummary.textContent = "Run detection to see alerts.";

    if (!batchId) {
      renderTransactions([]);
      return;
    }

    try {
      await loadTransactionsForBatch(batchId);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function onSeed() {
    els.btnSeed.disabled = true;
    try {
      const data = await API.seed();
      showToast(data.message + ` (batch #${data.batch_id})`);
      await loadBatches(data.batch_id);
      els.batchSelect.value = String(data.batch_id);
      await loadTransactionsForBatch(data.batch_id);
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      els.btnSeed.disabled = false;
    }
  }

  async function onFileSelected(event) {
    const file = event.target.files[0];
    if (!file) return;

    try {
      const data = await API.upload(file);
      showToast(data.message + ` (batch #${data.batch_id})`);
      await loadBatches(data.batch_id);
      els.batchSelect.value = String(data.batch_id);
      await loadTransactionsForBatch(data.batch_id);
    } catch (err) {
      showToast(err.message, "error");
    }

    event.target.value = "";
  }

  async function onDetect(event) {
    event.preventDefault();
    const batchId = getSelectedBatchId();
    if (!batchId) {
      showToast("Select a batch first", "error");
      return;
    }

    els.btnDetect.disabled = true;
    els.btnDetect.textContent = "Detecting…";

    try {
      const payload = {
        batch_id: batchId,
        target: parseFloat(els.target.value),
        tolerance: parseFloat(els.tolerance.value) || 0,
        min_subset_size: parseInt(els.minSubset.value, 10) || 2,
        max_solutions: parseInt(els.maxSolutions.value, 10) || 10,
      };

      const data = await API.detect(payload);
      const alerts = data.alerts || [];
      renderAlerts(
        alerts,
        data.message || `Found ${alerts.length} suspicious subset(s).`,
      );
      showToast(`Detection complete — ${alerts.length} alert(s)`);
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      els.btnDetect.disabled = false;
      els.btnDetect.textContent = "Detect suspicious subsets";
    }
  }

  async function onRefreshAlerts() {
    const batchId = getSelectedBatchId();
    if (!batchId) {
      showToast("Select a batch first", "error");
      return;
    }

    try {
      const data = await API.alerts(batchId);
      renderAlerts(
        data.alerts,
        `Loaded ${data.count} alert(s) from history for batch #${batchId}.`,
      );
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function bindEvents() {
    els.batchSelect.addEventListener("change", onBatchChange);
    els.btnSeed.addEventListener("click", onSeed);
    els.csvFile.addEventListener("change", onFileSelected);
    els.detectForm.addEventListener("submit", onDetect);
    els.btnRefreshAlerts.addEventListener("click", onRefreshAlerts);
  }

  async function init() {
    bindEvents();
    await checkHealth();

    try {
      await loadBatches();
    } catch {
      /* API may be down on first paint */
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
