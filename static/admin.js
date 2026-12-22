"use strict";
// Admin page: confirm-before-submit and auto-submit on a role change (no inline handlers: the site forbids them).
document.querySelectorAll("form[data-confirm]").forEach((f) =>
  f.addEventListener("submit", (e) => { if (!confirm(f.dataset.confirm)) e.preventDefault(); }));
document.querySelectorAll("select[data-autosubmit]").forEach((s) =>
  s.addEventListener("change", () => s.form.requestSubmit()));
document.querySelectorAll("[data-copy]").forEach((b) =>
  b.addEventListener("click", async () => {
    const text = document.querySelector(b.dataset.copy).textContent;
    try { await navigator.clipboard.writeText(text); b.textContent = "Copied"; } catch (e) { b.textContent = "Select and copy it by hand"; }
  }));
