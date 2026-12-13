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
  function poll() {
    if (busy) { return; }
    busy = true;
    fetch(url, {credentials: "same-origin"}).then(function (r) {
      if (r.status === 401) { window.location = "/login"; return null; }
      return r.json();
    }).then(function (d) {
      if (d) {
        render(d);
        updated.textContent = "Updated " + new Date().toLocaleTimeString();
      }
    }).catch(function () {
      updated.textContent = "Update failed; retrying...";
    }).then(function () { busy = false; });
  }
  poll();
  setInterval(poll, 5000);
}

function escHtml(s) {
  return String(s).replace(/[&<>"']/g, function (c) {
    return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c];
  });
}

// Status page: redraw from /api/status (no full reload).
(function () {
  var table = document.getElementById("status-table");
  if (!table) { return; }
  var esc = escHtml;
  function val(v, fmt) { return v === null || v === undefined ? "n/a" : (fmt ? fmt(v) : v); }
  function dur(s) {
    var d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
    return (d ? d + "d " : "") + h + "h " + m + "m";
  }
  function mb(kb) { return Math.round(kb / 1024) + " MB"; }
  function gb(b) { return (b / 1e9).toFixed(1) + " GB"; }
  function render(d) {
    var rows = [], t = d.throttled, uv = false, power = "";
    if (t) {
      uv = t.now.indexOf("under-voltage") >= 0 || t.since_boot.indexOf("under-voltage") >= 0;
      power = "now: " + (t.now.join(", ") || "ok") + "; since boot: " +
              (t.since_boot.join(", ") || "ok") + " (" + t.raw + ")";
    }
    var alert = document.getElementById("power-alert");
    alert.hidden = !uv;
    alert.textContent = uv ? "UNDER-VOLTAGE detected - check the power supply. " + power : "";
    function row(k, v, cls) {
      rows.push("<tr><th>" + esc(k) + "</th><td" + (cls ? ' class="' + cls + '"' : "") +
                ">" + esc(v) + "</td></tr>");
    }
    row("Model", val(d.model)); row("Hostname", val(d.hostname));
    row("OS", val(d.os)); row("Kernel", val(d.kernel));
    row("Uptime", val(d.uptime_s, dur));
    row("Load (1/5/15)", val(d.load, function (l) { return l.join(" "); }));
    row("CPU temperature", val(d.cpu_temp_c, function (v) { return v + " \u00b0C"; }));
    row("CPU clock", val(d.cpu_mhz, function (v) { return v + " MHz"; }));
    row("Memory", val(d.mem, function (m) {
      return mb(m.total_kb - m.available_kb) + " used of " + mb(m.total_kb); }));
    row("Disk /", val(d.disk, function (k) { return gb(k.used) + " used of " + gb(k.total); }));
    row("Power", t ? power : "n/a", uv ? "bad" : "");
    if (d.net) {
      row("Address", val(d.net.address)); row("Gateway", val(d.net.gateway));
      row("DNS", d.net.dns && d.net.dns.length ? d.net.dns.join(", ") : "n/a");
      row("MAC", val(d.net.mac));
      row("Link speed", val(d.net.speed, function (v) { return v + " Mb/s"; }));
    } else { row("Network", "n/a"); }
    row("NTP synced", d.ntp_synced === null ? "n/a" : (d.ntp_synced ? "yes" : "no"),
        d.ntp_synced === false ? "bad" : "");
    if (d.services) {
      Object.keys(d.services).forEach(function (u) {
        row(u, val(d.services[u]), d.services[u] === "active" ? "" : "bad");
      });
    } else { row("Services", "n/a"); }
    if (d.usb) {
      Object.keys(d.usb.boards).sort().forEach(function (b) {
        var n = d.usb.boards[b];
        row("USB board " + b, n + " of 4 ports", n === 4 ? "" : "muted");
      });
    } else { row("USB boards", "n/a"); }
    table.innerHTML = "<tbody>" + rows.join("") + "</tbody>";
    renderLldp(d.lldp);
  }
  // "Network neighbour" card: the switch seen on eth0 via LLDP.
  function renderLldp(l) {
    var box = document.getElementById("lldp-body");
    if (!box) { return; }
    function p(text, cls) { return '<p class="' + cls + '">' + esc(text) + "</p>"; }
    if (!l) { box.innerHTML = p("n/a", "muted"); return; }
    if (!l.enabled) { box.innerHTML = p("LLDP is off.", "muted"); return; }
    if (l.error) { box.innerHTML = p("LLDP data unavailable: " + l.error, "bad"); return; }
    if (!l.running) { box.innerHTML = p("LLDP is enabled but lldpd is not running.", "bad"); return; }
    if (!l.neighbors.length) { box.innerHTML = p("No LLDP neighbour seen", "muted"); return; }
    box.innerHTML = l.neighbors.map(function (n) {
      function r(k, v) { return "<tr><th>" + esc(k) + "</th><td>" + esc(v || "-") + "</td></tr>"; }
      return '<table class="kv"><tbody>' + r("Switch", n.system_name) +
             r("Port", n.port_id + (n.port_descr ? " (" + n.port_descr + ")" : "")) +
             r("Management IP", n.mgmt_ip) + r("VLAN", n.vlan) + r("Age", n.age) +
             "</tbody></table>";
    }).join("");
  }
  startPoller(table.dataset.poll, render, document.getElementById("status-updated"));
})();

// Housekeeping page: one card per answering board, with Admin-only commands.
(function () {
  var box = document.getElementById("hk-cards");
  if (!box) { return; }
  var admin = box.dataset.admin === "1", csrf = box.dataset.csrf;
  var esc = escHtml, inflight = 0;
  function na(v, fmt) { return v === null || v === undefined ? "n/a" : (fmt ? fmt(v) : v); }
  function dur(s) {
    var d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
    return (d ? d + "d " : "") + h + "h " + m + "m";
  }
  function hex2(v) { return "0x" + ("0" + Number(v).toString(16)).slice(-2); }
  function num(v, n) { return Number(v).toFixed(n); }
  function words(l) { return l && l.length ? l.join(", ") : "OK"; }
  function bad(l) { return l && l.length ? "bad" : ""; }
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
    var h = '<section class="card"><h2>Board ' + esc(na(b.board)) + " (" + esc(na(b.addr)) + ")</h2>";
    if (b.error) {
      return h + '<p class="bad">Not answering: ' + esc(b.error) + "</p></section>";
    }
    var r = [], in24 = b.in24;
    r.push(row("Firmware", na(b.fw, hex2)));
    r.push(row("Uptime", na(b.uptime_s, dur)));
    r.push(row("Reset cause", na(b.reset_cause, hex2) + " (" + na(b.resets) + " hub/FTDI resets)"));
    r.push(row("+24V", na(b.v24, function (v) { return num(v, 2) + " V"; })));
    r.push(row("+5V", na(b.v5, function (v) { return num(v, 3) + " V"; }) + ", " +
               na(b.i5_ma, function (v) { return v + " mA"; })));
    r.push(row("+3.3V", na(b.v33, function (v) { return num(v, 3) + " V"; }) + ", " +
               na(b.i33_ma, function (v) { return v + " mA"; })));
    if (in24) {
      r.push(row("24 V input", num(in24.v, 2) + " V, " + in24.ma + " mA, " + num(in24.w, 2) + " W"));
    }
    r.push(row("Status", words(b.status), bad(b.status)));
    r.push(row("Alert latch", words(b.alert_latch), bad(b.alert_latch)));
    r.push(row("Status 2", words(b.status2), bad(b.status2)));
    return h + '<table class="kv"><tbody>' + r.join("") + "</tbody></table>" +
           '<p class="muted"><small>Alert mask: ' + esc(words(b.alert_mask)) + "</small></p>" +
           buttons(b) + "</section>";
  }
  function safeCard(b) {
    try { return card(b || {}); } catch (e) {
      return '<section class="card"><h2>Board ' + esc(b && b.board || "?") +
             '</h2><p class="bad">Unreadable data from this board.</p></section>';
    }
  }
  var msg = document.getElementById("hk-updated");
  box.addEventListener("click", function (ev) {
    var t = ev.target;
    if (!t.dataset || !t.dataset.cmd || inflight) { return; }
    if (t.dataset.cmd !== "clear-alert" && !window.confirm(
        "This drops every console port on board " + t.dataset.board + " for a few seconds.")) {
      return;
    }
    inflight++;
    Array.prototype.forEach.call(box.querySelectorAll("button"), function (x) { x.disabled = true; });
    fetch("/api/housekeeping/" + t.dataset.addr + "/" + t.dataset.cmd, {
      method: "POST", credentials: "same-origin", headers: {"X-CSRF": csrf}
    }).then(function (r) {
      return r.text().then(function (txt) {
        msg.textContent = r.ok ? "Sent " + t.dataset.cmd + " to board " + t.dataset.board
                               : "Command failed: " + txt;
      });
    }).catch(function () { msg.textContent = "Command failed."; })
      .then(function () {
        inflight--;
        Array.prototype.forEach.call(box.querySelectorAll("button"), function (x) { x.disabled = false; });
      });
  });
  startPoller(box.dataset.poll, function (d) {
    if (inflight) { return; }  // keep the buttons (and their disabled state) while a command runs
    box.innerHTML = d.map(safeCard).join("") || "<p>No boards answered.</p>";
  }, msg);
})();

// Ports page: 48 rows from /api/ports; a board with every port down is folded into
// one "Board N not connected" row until clicked.
(function () {
  var table = document.getElementById("ports-table");
  if (!table) { return; }
  var esc = escHtml, admin = table.dataset.admin === "1";
  var tbody = table.querySelector("tbody");
  var expanded = {}, last = null;
  function row(p) {
    var link = '<a href="/ports/' + esc(p.port) + '" target="_blank" rel="noopener">' +
               esc(p.port) + "</a>";
    var users = p.users && p.users.length ? p.users.join(", ") : "";
    return '<tr class="' + esc(p.state) + '"><td>' + link + "</td><td>" + esc(p.label) +
           "</td><td>" + esc(p.baud) + "</td><td>" + esc(p.state) + "</td><td>" +
           esc(users) + "</td>" +
           (admin ? '<td><a href="/ports?edit=' + esc(p.port) + '">Settings</a></td>' : "") +
           "</tr>";
  }
  function render(d) {
    last = d;
    var boards = {}, order = [], out = [];
    d.forEach(function (p) {
      if (!boards[p.board]) { boards[p.board] = []; order.push(p.board); }
      boards[p.board].push(p);
    });
    order.forEach(function (b) {
      var list = boards[b];
      var allDown = list.every(function (p) { return p.state === "down"; });
      if (allDown) {
        out.push('<tr class="board-row" data-board="' + esc(b) + '"><td colspan="' +
                 (admin ? 6 : 5) + '">' + (expanded[b] ? "\u25be " : "\u25b8 ") +
                 "Board " + esc(b) + " not connected (" + list.length + " ports)</td></tr>");
        if (!expanded[b]) { return; }
      }
      list.forEach(function (p) { out.push(row(p)); });
    });
    tbody.innerHTML = out.join("") || '<tr><td colspan="6">No ports.</td></tr>';
  }
  tbody.addEventListener("click", function (ev) {
    var tr = ev.target.closest ? ev.target.closest("tr.board-row") : null;
    if (!tr) { return; }
    var b = tr.dataset.board;
    expanded[b] = !expanded[b];
    if (last) { render(last); }
  });
  startPoller(table.dataset.poll, render, document.getElementById("ports-updated"));
})();

// Network change pending page: countdown to the rollback.
(function () {
  var el = document.getElementById("net-countdown");
  if (!el) { return; }
  // Server-computed remaining seconds, counted on the browser's own clock (no Pi/browser skew).
  var end = Date.now() + parseInt(el.dataset.remaining, 10) * 1000;
  function tick() {
    var left = Math.max(0, Math.round((end - Date.now()) / 1000));
    el.textContent = left;
    if (left === 0) {
      el.parentNode.appendChild(document.createTextNode(" The time is up; the Pi is going back to the old settings."));
      clearInterval(timer);
    }
  }
  var timer = setInterval(tick, 1000);
  tick();
})();
