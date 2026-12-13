// Shared behaviour for the console server pages (added to by later tasks).
document.addEventListener("submit", function (ev) {
  var f = ev.target;
  if (f.dataset && f.dataset.confirm && !window.confirm(f.dataset.confirm)) {
    ev.preventDefault();
    return;
  }
  if (f.id === "ldap-test") {
    ev.preventDefault();
    var out = document.getElementById("ldap-test-result");
    out.textContent = "Testing...";
    fetch(f.action, {
      method: "POST",
      headers: {"X-CSRF": f.dataset.csrf},
      body: new URLSearchParams(new FormData(f))
    }).then(function (r) { return r.json(); }).then(function (j) {
      out.textContent = j.ok
        ? "OK: role " + j.role.toLowerCase() + "\nGroups: " + j.groups.join("; ")
        : "Failed: " + j.error + (j.groups.length ? "\nGroups: " + j.groups.join("; ") : "");
    }).catch(function () { out.textContent = "Request failed."; });
  }
});

// Shared 5 s poller: skips a tick while the previous request is still pending.
function startPoller(url, render, updated) {
  var busy = false;
  startPoller(table.dataset.poll, render, document.getElementById("status-updated"));
})();

// Housekeeping page: one card per answering board, with Admin-only commands.
(function () {
  var box = document.getElementById("hk-cards");
  if (!box) { return; }
  var admin = box.dataset.admin === "1", csrf = box.dataset.csrf;
  var esc = escHtml;
  function dur(s) {
    var d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
    return (d ? d + "d " : "") + h + "h " + m + "m";
  }
  function words(l) { return l && l.length ? l.join(", ") : "OK"; }
  function row(k, v, cls) {
    return "<tr><th>" + esc(k) + "</th><td" + (cls ? ' class="' + cls + '"' : "") + ">" +
           esc(v) + "</td></tr>";
  }
  function buttons(b) {
    if (!admin) { return ""; }
    var out = "";
    [["reset", "Reset board"], ["reset-hub", "Reset hub"], ["reset-ftdi", "Reset FTDI"],
     ["clear-alert", "Clear alert"]].forEach(function (c) {
      out += '<button type="button" data-addr="' + esc(b.addr) + '" data-cmd="' + c[0] +
             '" data-board="' + esc(b.board) + '">' + c[1] + "</button> ";
    });
    return '<p class="hk-actions">' + out + "</p>";
  }
  function card(b) {
    var h = '<section class="card"><h2>Board ' + esc(b.board) + " (" + esc(b.addr) + ")</h2>";
    if (b.error) {
      return h + '<p class="bad">Not answering: ' + esc(b.error) + "</p></section>";
    }
    var r = [];
    r.push(row("Firmware", "0x" + ("0" + b.fw.toString(16)).slice(-2)));
    r.push(row("Uptime", dur(b.uptime_s)));
    r.push(row("Reset cause", "0x" + ("0" + b.reset_cause.toString(16)).slice(-2) +
               " (" + b.resets + " hub/FTDI resets)"));
    r.push(row("+24V", b.v24.toFixed(2) + " V"));
    r.push(row("+5V", b.v5.toFixed(3) + " V, " + b.i5_ma + " mA"));
    r.push(row("+3.3V", b.v33.toFixed(3) + " V, " + b.i33_ma + " mA"));
    if (b.in24) {
      r.push(row("24 V input", b.in24.v.toFixed(2) + " V, " + b.in24.ma + " mA, " +
                 b.in24.w.toFixed(2) + " W"));
    }
    r.push(row("Status", words(b.status), b.status.length ? "bad" : ""));
    r.push(row("Alert latch", words(b.alert_latch), b.alert_latch.length ? "bad" : ""));
    r.push(row("Status 2", words(b.status2), b.status2.length ? "bad" : ""));
    return h + '<table class="kv"><tbody>' + r.join("") + "</tbody></table>" +
           '<p class="muted"><small>Alert mask: ' + esc(words(b.alert_mask)) + "</small></p>" +
           buttons(b) + "</section>";
  }
  var msg = document.getElementById("hk-updated");
  box.addEventListener("click", function (ev) {
    var t = ev.target;
    if (!t.dataset || !t.dataset.cmd) { return; }
    if (t.dataset.cmd !== "clear-alert" && !window.confirm(
        "This drops every console port on board " + t.dataset.board + " for a few seconds.")) {
      return;
    }
    t.disabled = true;
    fetch("/api/housekeeping/" + t.dataset.addr + "/" + t.dataset.cmd, {
      method: "POST", credentials: "same-origin", headers: {"X-CSRF": csrf}
    }).then(function (r) {
      return r.text().then(function (txt) {
        msg.textContent = r.ok ? "Sent " + t.dataset.cmd + " to board " + t.dataset.board
                               : "Command failed: " + txt;
      });
    }).catch(function () { msg.textContent = "Command failed."; })
      .then(function () { t.disabled = false; });
  });
  startPoller(box.dataset.poll, function (d) {
    box.innerHTML = d.map(card).join("") || "<p>No boards answered.</p>";
  }, msg);
})();
