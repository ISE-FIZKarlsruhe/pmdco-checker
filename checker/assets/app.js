// PMDco checker: page behaviour without inline scripts (the Content-Security-Policy allows only this file).

// Overlay while a form is submitted; its text comes from the form's data-busy / data-busy-text attributes.
document.querySelectorAll("form[data-busy]").forEach(function (f) {
  f.addEventListener("submit", function () {
    var file = f.querySelector("input[type=file]"), url = f.querySelector("input[name=url]");
    var reuse = f.querySelector("input[name=reuse]");
    if (!(file && file.files.length) && !(url && url.value.trim()) && !reuse) return;
    document.getElementById("busy-title").textContent = f.dataset.busy;
    document.getElementById("busy-text").textContent = f.dataset.busyText || "";
    document.getElementById("busy").hidden = false;
    var b = f.querySelector("button[type=submit]"); if (b) { b.disabled = true; }
  });
});
document.addEventListener("keydown", function (e) {
  if (e.key === "Escape") { var o = document.getElementById("busy"); if (o) o.hidden = true; }
});
window.addEventListener("pageshow", function () {
  var o = document.getElementById("busy"); if (o) o.hidden = true;
  document.querySelectorAll("button[type=submit]").forEach(function (b) { b.disabled = false; });
});

// "Copy link" buttons: data-copy names the id of the input whose value is copied.
document.querySelectorAll("button[data-copy]").forEach(function (b) {
  b.addEventListener("click", function () {
    var i = document.getElementById(b.dataset.copy);
    if (!i) return;
    i.select();
    try { navigator.clipboard.writeText(i.value).then(function () { b.textContent = "Copied"; }, function () {}); } catch (e) {}
  });
});

// ---- retention and deletion
// After a submission the server answers with a short page holding the secret deletion key (#handoff). The key goes
// into this tab's sessionStorage, never into a URL, and the browser moves on to the result.
(function () {
  var h = document.getElementById("handoff");
  if (!h) return;
  try { sessionStorage.setItem(h.dataset.store, h.dataset.key); } catch (e) {}
  location.replace(h.dataset.url);
})();

// The deletion link is shown while the key is in this tab (progress page and the finished result); "I have saved
// it" removes it for good: the server keeps only a hash, so it can never be shown again.
(function () {
  var box = document.getElementById("delkey");
  if (!box) return;
  var key = null;
  try { key = sessionStorage.getItem(box.dataset.store); } catch (e) {}
  if (!key) return;
  var link = new URL(box.dataset.path, location.href).href + "#" + key;
  document.getElementById("delkey-link").value = link;
  box.hidden = false;
  document.getElementById("delkey-done").addEventListener("click", function () {
    try { sessionStorage.removeItem(box.dataset.store); } catch (e) {}
    box.hidden = true;
  });
})();

// Progress page: ask for the status every few seconds instead of reloading the page (a reload would also hide the
// deletion link); reload once the check is done.
(function () {
  var p = document.getElementById("progress");
  if (!p) return;
  function tick() {
    fetch(p.dataset.status, { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (st) {
      if (st.state === "done" || st.state === "error") { location.reload(); return; }
      var pct = Math.max(2, Math.min(100, Math.round((st.progress || 0) * 100)));
      document.getElementById("bar-i").style.width = pct + "%";
      document.getElementById("pct").textContent = pct;
      var steps = st.steps || [], cur = st.message || "Starting";
      if (st.state === "queued") cur = "Waiting for the checks ahead of it";
      else if (steps.length && cur === steps[steps.length - 1]) cur = "Preparing the next step";
      document.getElementById("now-msg").textContent = cur;
      var ol = document.getElementById("steps-list");
      if (ol && steps.length !== ol.children.length) {
        ol.textContent = "";
        steps.forEach(function (s) { var li = document.createElement("li"); li.textContent = s; ol.appendChild(li); });
        document.getElementById("steps-section").hidden = false;
      }
      setTimeout(tick, 3000);
    }).catch(function () { setTimeout(tick, 6000); });
  }
  setTimeout(tick, 2000);
})();

// Deletion page: the key comes from the part after "#" (never sent to the server in a URL).
(function () {
  var f = document.getElementById("delform");
  if (!f) return;
  var key = decodeURIComponent((location.hash || "").slice(1));
  if (key) {
    f.querySelector("input[name=key]").value = key;
    history.replaceState(null, "", location.pathname);
  } else {
    document.getElementById("manual-key").hidden = false;
  }
})();

// Links to a <details> section (dashboard: versions and pairs in detail) open it.
(function () {
  function openTarget() {
    var id = decodeURIComponent((location.hash || "").slice(1));
    if (!id || id.indexOf("delete") === 0) return;
    var el = document.getElementById(id);
    if (el && el.tagName === "DETAILS") { el.open = true; el.scrollIntoView({ block: "start" }); }
  }
  window.addEventListener("hashchange", openTarget);
  openTarget();
})();
