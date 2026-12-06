/*
 * Eye button on every password / PIN / secret key box, so a typing mistake is easy to see and fix.
 * Crossed eye = hidden (dots); open eye = shown. Works for boxes added later too (popups, htmx).
 * A box with data-no-eye is left alone.
 */
(function () {
  "use strict";
  var OPEN = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z"/><circle cx="12" cy="12" r="3"/></svg>';
  var SHUT = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3l18 18"/><path d="M10.6 5.1A11 11 0 0 1 12 5c7 0 11 7 11 7a18 18 0 0 1-3.2 4M6.6 6.6A18 18 0 0 0 1 12s4 7 11 7a10 10 0 0 0 5.4-1.6"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/></svg>';

  function addStyle() {
    if (document.getElementById("pw-eye-style")) return;
    var st = document.createElement("style");
    st.id = "pw-eye-style";
    st.textContent =
      ".pw-eye-wrap{position:relative;display:block}" +
      ".pw-eye-wrap.pw-inline{display:inline-block;vertical-align:middle}" +
      ".pw-eye-wrap>input{padding-right:40px!important}" +
      ".pw-eye-wrap.pw-inline>input{width:100%;box-sizing:border-box}" +
      ".pw-eye-btn{position:absolute;right:4px;top:50%;transform:translateY(-50%);width:32px;height:32px;padding:0;margin:0;" +
      "display:flex;align-items:center;justify-content:center;border:0;background:transparent;color:inherit;opacity:.6;" +
      "cursor:pointer;border-radius:6px;box-shadow:none;min-width:0;min-height:0;line-height:1}" +
      ".pw-eye-btn:hover,.pw-eye-btn:focus-visible{opacity:1;background:rgba(127,127,127,.15)}" +
      ".pw-eye-btn.pw-group{position:static;transform:none;width:auto;height:auto;padding:0 12px;opacity:.75;border-radius:0}";
    (document.head || document.documentElement).appendChild(st);
  }

  function setIcon(btn, shown) {
    btn.innerHTML = shown ? OPEN : SHUT;
    var label = shown ? "Password chhupayein (hide)" : "Password dikhayein (show)";
    btn.setAttribute("aria-label", label);
    btn.title = label;
    btn.setAttribute("aria-pressed", shown ? "true" : "false");
  }

  function attach(input) {
    if (input.dataset.pwEye || input.hasAttribute("data-no-eye")) return;
    input.dataset.pwEye = "1";
    var btn = document.createElement("button");
    btn.type = "button";
    btn.tabIndex = -1;
    btn.className = "pw-eye-btn";
    setIcon(btn, false);
    btn.addEventListener("mousedown", function (e) { e.preventDefault(); }); // keep the cursor in the box
    btn.addEventListener("click", function (e) {
      e.preventDefault();
      e.stopPropagation();
      var show = input.type === "password";
      input.type = show ? "text" : "password";
      setIcon(btn, show);
    });
    var parent = input.parentNode;
    if (!parent) return;
    if (parent.classList && parent.classList.contains("input-group")) {
      // Bootstrap input group: the button sits at the end of the group.
      btn.className = "pw-eye-btn pw-group btn btn-outline-secondary";
      parent.insertBefore(btn, input.nextSibling);
      return;
    }
    var wrap = document.createElement("span");
    wrap.className = "pw-eye-wrap";
    var cs = window.getComputedStyle(input);
    if (cs.display.indexOf("inline") === 0 && cs.width && input.offsetWidth && input.offsetWidth < 260) {
      wrap.className += " pw-inline";
      wrap.style.width = input.offsetWidth + "px";
      input.style.width = "100%";
    }
    parent.insertBefore(wrap, input);
    wrap.appendChild(input);
    wrap.appendChild(btn);
  }

  function scan(root) {
    if (!root || !root.querySelectorAll) return;
    if (root.matches && root.matches('input[type="password"]')) attach(root);
    var list = root.querySelectorAll('input[type="password"]');
    for (var i = 0; i < list.length; i++) attach(list[i]);
  }

  function start() {
    addStyle();
    scan(document);
    if (window.MutationObserver) {
      new MutationObserver(function (muts) {
        for (var i = 0; i < muts.length; i++) {
          var added = muts[i].addedNodes;
          for (var j = 0; j < added.length; j++) if (added[j].nodeType === 1) scan(added[j]);
        }
      }).observe(document.documentElement, { childList: true, subtree: true });
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
