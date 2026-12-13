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

// Status page: poll /api/status every 5 s and redraw (no full reload).
(function () {
  var table = document.getElementById("status-table");
  if (!table) { return; }
  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c];
    });
  }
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
    document.getElementById("status-updated").textContent =
      "Updated " + new Date().toLocaleTimeString();
  }
  function poll() {
    fetch(table.dataset.poll, {credentials: "same-origin"}).then(function (r) {
      if (r.status === 401) { window.location = "/login"; return null; }
      return r.json();
    }).then(function (d) { if (d) { render(d); } }).catch(function () {
      document.getElementById("status-updated").textContent = "Update failed; retrying...";
    });
  }
  poll();
  setInterval(poll, 5000);
})();
