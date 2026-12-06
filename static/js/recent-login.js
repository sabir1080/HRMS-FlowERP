/*
 * Login boxes (username, email, restaurant / business code ...) suggest the names used on this device before:
 * click the box (or start typing) and pick one from the dropdown.
 * A name is remembered only after a login that worked: on submit it is kept aside, and saved when the next
 * page is no longer a login page (a failed login shows the login page again, so a mistyped name is dropped).
 * A box or form with data-no-recent is left alone.
 */
(function () {
  "use strict";
  var MAX = 6;
  var PENDING = "recent-login-pending";
  var NAME_RE = /user|email|login|mobile|phone|code|tenant|restaurant|business|company|org|institute|school/i;

  function store(key) {
    try { var v = JSON.parse(localStorage.getItem("recent-login:" + key) || "[]"); return Array.isArray(v) ? v : []; }
    catch (e) { return []; }
  }
  function remember(key, value) {
    value = String(value || "").trim();
    if (!value || value.length > 120) return;
    var list = [value].concat(store(key).filter(function (v) { return String(v).toLowerCase() !== value.toLowerCase(); })).slice(0, MAX);
    try { localStorage.setItem("recent-login:" + key, JSON.stringify(list)); } catch (e) { /* storage off */ }
  }

  /** Forms that sign in: exactly one password box that is not a "new password" box. */
  function loginForms() {
    var out = [];
    var forms = document.querySelectorAll("form");
    for (var i = 0; i < forms.length; i++) {
      var f = forms[i];
      if (f.hasAttribute("data-no-recent")) continue;
      var pw = f.querySelectorAll('input[type="password"]');
      if (pw.length !== 1 || (pw[0].getAttribute("autocomplete") || "") === "new-password") continue;
      out.push(f);
    }
    return out;
  }

  function nameBoxes(form) {
    var out = [];
    var inputs = form.querySelectorAll('input[type="text"], input[type="email"], input[type="tel"], input:not([type])');
    for (var i = 0; i < inputs.length; i++) {
      var el = inputs[i];
      if (el.hasAttribute("data-no-recent") || !(el.name || el.id)) continue;
      var hint = [el.name, el.id, el.getAttribute("autocomplete") || ""].join(" ");
      if (NAME_RE.test(hint)) out.push(el);
    }
    return out;
  }

  function keyOf(el) { return el.name || el.id; }

  function attach(form) {
    if (form.dataset.recentLogin) return;
    form.dataset.recentLogin = "1";
    var boxes = nameBoxes(form);
    boxes.forEach(function (el) {
      var items = store(keyOf(el));
      if (!items.length) return;
      var id = "recent-login-" + keyOf(el).replace(/[^\w-]/g, "_");
      var dl = document.getElementById(id);
      if (!dl) {
        dl = document.createElement("datalist");
        dl.id = id;
        items.forEach(function (v) { var o = document.createElement("option"); o.value = v; dl.appendChild(o); });
        form.appendChild(dl);
      }
      el.setAttribute("list", id);
    });
    form.addEventListener("submit", function () {
      var vals = {};
      boxes.forEach(function (el) { if (el.value.trim()) vals[keyOf(el)] = el.value.trim(); });
      try { sessionStorage.setItem(PENDING, JSON.stringify({ at: Date.now(), vals: vals })); } catch (e) { /* ignore */ }
    });
  }

  function start() {
    var forms = loginForms();
    // Settle the last sign-in attempt: still on a login page = it failed (or the user came back), drop it.
    try {
      var p = JSON.parse(sessionStorage.getItem(PENDING) || "null");
      sessionStorage.removeItem(PENDING);
      if (p && p.vals && Date.now() - p.at < 10 * 60 * 1000 && !forms.length) {
        Object.keys(p.vals).forEach(function (k) { remember(k, p.vals[k]); });
      }
    } catch (e) { /* ignore */ }
    forms.forEach(attach);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
