/**
 * api.js — Thin wrapper around Flask REST endpoints.
 * All functions return parsed JSON; throws on HTTP or API errors.
 */

const API = {
  async request(url, options = {}) {
    const response = await fetch(url, options);
    const data = await response.json();

    if (!response.ok || data.success === false) {
      const message = data.error || `Request failed (${response.status})`;
      throw new Error(message);
    }

    return data;
  },

  health() {
    return this.request("/api/health");
  },

  seed() {
    return this.request("/api/seed", { method: "POST" });
  },

  upload(file) {
    const form = new FormData();
    form.append("file", file);
    return this.request("/api/upload", { method: "POST", body: form });
  },

  batches() {
    return this.request("/api/batches");
  },

  transactions(batchId) {
    return this.request(`/api/transactions?batch_id=${batchId}`);
  },

  detect(payload) {
    return this.request("/api/detect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  alerts(batchId) {
    return this.request(`/api/alerts?batch_id=${batchId}`);
  },

  runs(batchId) {
    return this.request(`/api/runs?batch_id=${batchId}`);
  },
};
