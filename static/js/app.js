/* Police-15 HRMS — small, dependency-free helpers */
(function () {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

  // Mobile sidebar
  $$("[data-open-sidebar]").forEach(b => b.addEventListener("click", () => document.body.classList.add("sidebar-open")));
  $$("[data-close-sidebar]").forEach(b => b.addEventListener("click", () => document.body.classList.remove("sidebar-open")));

  // Close user menu when clicking outside
  document.addEventListener("click", e => {
    $$("details.user-menu[open]").forEach(d => { if (!d.contains(e.target)) d.removeAttribute("open"); });
  });

  // Toasts: dismiss + auto-hide success messages
  $$("[data-dismiss]").forEach(b => b.addEventListener("click", () => b.closest(".toast").remove()));
  $$(".toast-success").forEach(t => setTimeout(() => { t.style.transition = "opacity .4s"; t.style.opacity = "0";
    setTimeout(() => t.remove(), 400); }, 5000));

  // Auto-submit (feature switches, filter selects)
  $$("[data-autosubmit]").forEach(el => el.addEventListener("change", () => el.form.requestSubmit()));

  // Confirm before destructive actions (in-page, no browser dialog needed for most flows)
  $$("form[data-confirm]").forEach(f => f.addEventListener("submit", e => {
    if (!window.confirm(f.dataset.confirm)) e.preventDefault();
  }));

  // Tabs
  $$("[data-tabs]").forEach(group => {
    const tabs = $$(".tab", group);
    const activate = id => {
      tabs.forEach(t => t.classList.toggle("active", t.dataset.tab === id));
      $$(".tab-panel").forEach(p => p.classList.toggle("active", p.id === id));
    };
    tabs.forEach(t => t.addEventListener("click", () => { activate(t.dataset.tab); history.replaceState(null, "", "#" + t.dataset.tab); }));
    const fromHash = location.hash.slice(1);
    if (fromHash && tabs.some(t => t.dataset.tab === fromHash)) activate(fromHash);
  });

  // Input masks: CNIC 12345-1234567-1 and mobile 03XX-XXXXXXX
  const mask = (el, groups) => el.addEventListener("input", () => {
    const d = el.value.replace(/\D/g, "").slice(0, groups.reduce((a, b) => a + b, 0));
    let out = "", i = 0;
    groups.forEach((g, idx) => { const part = d.slice(i, i + g); if (part) out += (idx && out ? "-" : "") + part; i += g; });
    el.value = out;
  });
  $$("input[name$='cnic']").forEach(el => mask(el, [5, 7, 1]));
  $$("input[inputmode='tel']").forEach(el => mask(el, [4, 7]));

  // Photo preview
  $$("input[type=file][accept*=image], input[type=file][name$=photo]").forEach(inp => inp.addEventListener("change", () => {
    const img = $("[data-photo-preview]");
    if (img && inp.files && inp.files[0]) { img.src = URL.createObjectURL(inp.files[0]); img.classList.remove("hidden"); }
  }));

  // Print
  $$("[data-print]").forEach(b => b.addEventListener("click", () => window.print()));

  // Eye button on every password field: show / hide what was typed
  $$("input[type=password]").forEach(input => {
    const wrap = document.createElement("span");
    wrap.className = "pw-wrap";
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "pw-eye";
    btn.setAttribute("aria-label", "Password dikhayein");
    btn.title = "Password dikhayein";
    btn.innerHTML = '<svg class="ic"><use href="#i-eye"/></svg>';
    btn.addEventListener("click", () => {
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      btn.title = show ? "Password chhupayein" : "Password dikhayein";
      btn.setAttribute("aria-label", btn.title);
      btn.innerHTML = `<svg class="ic"><use href="#i-${show ? "eye-off" : "eye"}"/></svg>`;
      input.focus();
    });
    wrap.appendChild(btn);
  });

  // "Select all" checkbox: <input type="checkbox" data-check-all="name">
  $$("[data-check-all]").forEach(all => all.addEventListener("change", () => {
    $$(`input[type=checkbox][name="${all.dataset.checkAll}"]:not(:disabled)`).forEach(c => { c.checked = all.checked; });
  }));
})();
