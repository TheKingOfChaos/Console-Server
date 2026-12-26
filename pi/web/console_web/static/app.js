// Shared behaviour for the console server pages (added to by later tasks).

// Forms with data-confirm ask first. With the page's #cw-confirm modal and Bootstrap's JS
// the question is a modal whose OK button submits that same form (same POST, same CSRF
// field); without them it falls back to the browser's confirm().
var cwConfirmForm = null;
function cwAskModal(f) {
  var box = document.getElementById("cw-confirm");
  if (!box || !window.bootstrap || !window.bootstrap.Modal) { return false; }
  try {
    document.getElementById("cw-confirm-text").textContent = f.dataset.confirm;
    var ok = document.getElementById("cw-confirm-ok");
    ok.textContent = f.dataset.confirmOk || "Confirm";
    ok.disabled = false;
    cwConfirmForm = f;
    window.bootstrap.Modal.getOrCreateInstance(box).show();
    return true;
  } catch (e) {
    cwConfirmForm = null;
    return false;
  }
}
(function () {
  var box = document.getElementById("cw-confirm");
  if (!box) { return; }
  var ok = document.getElementById("cw-confirm-ok");
  ok.addEventListener("click", function () {
    var f = cwConfirmForm;
    if (!f) { return; }
    cwConfirmForm = null;
    ok.disabled = true;
    // form.submit() skips the submit event, so this does not ask again.
    HTMLFormElement.prototype.submit.call(f);
  });
  box.addEventListener("hidden.bs.modal", function () {
    cwConfirmForm = null;
  });
})();

document.addEventListener("submit", function (ev) {
  var f = ev.target;
  if (f.dataset && f.dataset.confirm) {
    if (cwAskModal(f)) {
      ev.preventDefault();
      return;
    }
    if (!window.confirm(f.dataset.confirm)) {
      ev.preventDefault();
      return;
    }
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

// Status page: redraw from /api/status (no full reload), as a few cards of readings.
(function () {
  var box = document.getElementById("status-table");
  if (!box) { return; }
  var esc = escHtml;
  function val(v, fmt) { return v === null || v === undefined ? "n/a" : (fmt ? fmt(v) : v); }
  function dur(s) {
    var d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
    return (d ? d + "d " : "") + h + "h " + m + "m";
  }
  function mb(kb) { return Math.round(kb / 1024) + " MB"; }
  function gb(b) { return (b / 1e9).toFixed(1) + " GB"; }
  // cls: "bad" = red badge (alarm), "warn" = amber badge, "muted" = grey text.
  function cell(v, cls) {
    if (cls === "bad") { return '<span class="badge text-bg-danger">' + esc(v) + "</span>"; }
    if (cls === "warn") { return '<span class="badge text-bg-warning">' + esc(v) + "</span>"; }
    if (cls === "muted") { return '<span class="text-body-secondary">' + esc(v) + "</span>"; }
    return esc(v);
  }
  function card(title, icon, rows) {
    return '<div class="col-12 col-md-6 col-xl-4"><section class="card h-100">' +
           '<div class="card-header d-flex align-items-center gap-2">' +
           '<span class="material-icons text-body-secondary" aria-hidden="true">' + esc(icon) +
           '</span><h2 class="h6 mb-0">' + esc(title) + "</h2></div>" +
           '<table class="table table-sm cw-kv"><tbody>' + rows.join("") + "</tbody></table>" +
           "</section></div>";
  }
  function render(d) {
    var t = d.throttled, uv = false, hard = false, power = "";
    if (t) {
      uv = t.now.indexOf("under-voltage") >= 0 || t.since_boot.indexOf("under-voltage") >= 0;
      hard = uv || t.now.indexOf("throttled") >= 0 || t.since_boot.indexOf("throttled") >= 0;
      power = "now: " + (t.now.join(", ") || "ok") + "; since boot: " +
              (t.since_boot.join(", ") || "ok") + " (" + t.raw + ")";
    }
    var alert = document.getElementById("power-alert");
    alert.hidden = !uv;
    alert.textContent = uv ? "UNDER-VOLTAGE detected - check the power supply. " + power : "";
    var rows = [];
    function row(k, v, cls) {
      rows.push("<tr><th>" + esc(k) + "</th><td>" + cell(v, cls) + "</td></tr>");
    }
    function take() { var r = rows; rows = []; return r; }
    var cards = [];
    row("Manufacturer", val(d.manufacturer)); row("Model", val(d.model));
    ((d.firmware && d.firmware.boards) || []).forEach(function (b) {
      row("Board " + (b.board || "?") + " firmware",
          b.error ? "not answering" : (b.fw || "n/a") + (b.hw_rev ? " (Rev " + b.hw_rev + ")" : ""),
          b.error ? "bad" : "");
    });
    row("Hostname", val(d.hostname));
    row("OS", val(d.os)); row("Kernel", val(d.kernel));
    row("Uptime", val(d.uptime_s, dur));
    row("Load (1/5/15)", val(d.load, function (l) { return l.join(" "); }));
    if (d.cert && d.cert.not_after) {
      row("Certificate", d.cert.kind + ", valid until " + d.cert.not_after.slice(0, 10),
          d.cert.days_left < 0 ? "bad" : (d.cert.kind === "acme" && d.cert.days_left < 14 ? "warn" : ""));
    } else { row("Certificate", "n/a"); }
    cards.push(card("System", "dns", take()));
    row("CPU temperature", val(d.cpu_temp_c, function (v) { return v + " \u00b0C"; }));
    row("CPU clock", val(d.cpu_mhz, function (v) { return v + " MHz"; }));
    row("Memory", val(d.mem, function (m) {
      return mb(m.total_kb - m.available_kb) + " used of " + mb(m.total_kb); }));
    row("Disk /", val(d.disk, function (k) { return gb(k.used) + " used of " + gb(k.total); }));
    row("Power", t ? power : "n/a",
        hard ? "bad" : (t && (t.now.length || t.since_boot.length) ? "warn" : ""));
    cards.push(card("Resources", "memory", take()));
    if (d.net) {
      row("Address", val(d.net.address)); row("Gateway", val(d.net.gateway));
      row("DNS", d.net.dns && d.net.dns.length ? d.net.dns.join(", ") : "n/a");
      row("MAC", val(d.net.mac));
      row("Link speed", val(d.net.speed, function (v) { return v + " Mb/s"; }));
    } else { row("Network", "n/a"); }
    row("NTP synced", d.ntp_synced === null || d.ntp_synced === undefined ? "n/a" :
        (d.ntp_synced ? "yes" : "no"), d.ntp_synced === false ? "bad" : "");
    cards.push(card("Network", "router", take()));
    if (d.services) {
      Object.keys(d.services).forEach(function (u) {
        row(u, val(d.services[u]), d.services[u] === "active" ? "" : "bad");
      });
    } else { row("Services", "n/a"); }
    if (d.usb && d.usb.chips) {
      row("USB serial chips", d.usb.chips.found + " of " + d.usb.chips.of, d.usb.chips.found === d.usb.chips.of ? "" : "bad");
    } else if (d.usb) {
      Object.keys(d.usb.boards).sort().forEach(function (b) {
        var n = d.usb.boards[b];
        row("USB board " + b, n + " of 4 ports", n === 4 ? "" : "muted");
      });
    } else { row("USB boards", "n/a"); }
    cards.push(card("Services and USB", "settings_input_component", take()));
    box.innerHTML = cards.join("");
    renderLldp(d.lldp);
  }
  // "Network neighbour" card: the switch seen on eth0 via LLDP.
  function renderLldp(l) {
    var body = document.getElementById("lldp-body");
    if (!body) { return; }
    function p(text, cls) { return '<p class="m-3 ' + cls + '">' + esc(text) + "</p>"; }
    var MUTED = "text-body-secondary", BAD = "text-danger-emphasis fw-semibold";
    if (!l) { body.innerHTML = p("n/a", MUTED); return; }
    if (!l.enabled) { body.innerHTML = p("LLDP is off.", MUTED); return; }
    if (l.error) { body.innerHTML = p("LLDP data unavailable: " + l.error, BAD); return; }
    if (!l.running) { body.innerHTML = p("LLDP is enabled but lldpd is not running.", BAD); return; }
    if (!l.neighbors.length) { body.innerHTML = p("No LLDP neighbour seen", MUTED); return; }
    body.innerHTML = l.neighbors.map(function (n) {
      function r(k, v) { return "<tr><th>" + esc(k) + "</th><td>" + esc(v || "-") + "</td></tr>"; }
      return '<table class="table table-sm cw-kv cw-neighbour"><tbody>' + r("Switch", n.system_name) +
             r("Port", n.port) +
             r("Management IP", n.mgmt_ip) + r("VLAN", n.vlan) + r("Age", n.age) +
             "</tbody></table>";
    }).join("");
  }
  startPoller(box.dataset.poll, render, document.getElementById("status-updated"));
})();

function hubText(h) {
  return {ok: "OK", foreign: "programmed another way", error: "error", unchecked: "no power on the hub"}[h] || "-";
}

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
  function bad(l) { return l && l.length ? "cw-bad" : ""; }
  function row(k, v, cls) {
    return "<tr><th>" + esc(k) + "</th><td" + (cls ? ' class="' + cls + '"' : "") + ">" +
           esc(v) + "</td></tr>";
  }
  function buttons(b) {
    if (!admin) { return ""; }
    var out = "";
    // The resets drop every console port on the board, so they are red; clearing the alert is not.
    [["reset", "Reset board"], ["reset-hub", "Reset hub"], ["reset-ftdi", b.model === 48 ? "Reset serial chips" : "Reset FTDI"],
     ["clear-alert", "Clear alert"]].forEach(function (c) {
      out += '<button type="button" class="btn btn-sm ' +
             (c[0] === "clear-alert" ? "btn-outline-secondary" : "btn-outline-danger") +
             '" data-addr="' + esc(b.addr) + '" data-cmd="' + c[0] +
             '" data-board="' + esc(b.board) + '">' + c[1] + "</button>";
    });
    return '<div class="card-footer d-flex flex-wrap gap-2 hk-actions">' + out + "</div>";
  }
  var COL = '<div class="col-12 col-lg-6 col-xxl-4">';
  function head(title, addr, alarm) {
    return COL + '<section class="card h-100' + (alarm ? " border-danger" : "") + '">' +
           '<div class="card-header d-flex align-items-center gap-2">' +
           '<span class="material-icons text-body-secondary" aria-hidden="true">developer_board</span>' +
           '<h2 class="h6 mb-0">' + esc(title) + "</h2>" +
           (addr ? '<span class="ms-auto small text-body-secondary font-monospace">' + esc(addr) + "</span>" : "") +
           (alarm ? '<span class="badge text-bg-danger' + (addr ? "" : " ms-auto") + '">' + esc(alarm) + "</span>" : "") +
           "</div>";
  }
  function card(b) {
    // STATUS2 says a sensor cannot be trusted or a redundant 24 V supply is gone, not that a rail is out of range
    var alarm = b.error ? "not answering" :
        ((b.status && b.status.length) || (b.alert_latch && b.alert_latch.length) ? "out of range" :
         (b.status2 && b.status2.indexOf("FEED_LOST") >= 0 ? "24 V supply lost" :
          (b.status2 && b.status2.length ? "sensor fault" : "")));
    var h = head(b.model === 48 ? "48-port board" : "Board " + na(b.board), na(b.addr), alarm);
    if (b.error) {
      return h + '<div class="card-body"><p class="mb-0 text-danger-emphasis">Not answering: ' +
             esc(b.error) + "</p></div></section></div>";
    }
    var r = [], in24 = b.in24;
    r.push(row("Firmware", na(b.fw, hex2)));
    if (b.u35 !== undefined) {  // fw 0x03+: board identity (fw 0x04+ also detects it)
      r.push(row("Hardware", (b.hw_rev ? "Rev " + b.hw_rev : "Rev not set") +
                 (b.hw_rev_from === "detected" ? " (detected)" : "") +
                 (b.hw_mismatch ? (b.model === 48 ? ", this firmware is for another board" : ", mark does not match the board") : ""), b.hw_mismatch ? "cw-bad" : ""));
      r.push(row("24 V input sensor", b.u35, b.u35 === "missing" ? "cw-bad" : ""));
    }
    if (b.id) {  // fw 0x06+: board number by command, and the USB hub's memory
      r.push(b.model === 48 ? row("Id", b.id) :
             row("Board number", na(b.board) + (b.board_set ? "" : " (not set)") + ", id " + b.id));
      r.push(row("USB hub memory", hubText(b.hub), b.hub === "error" ? "cw-bad" : ""));
    }
    if (b.serial_no !== undefined) {  // fw 0x07+
      r.push(row("Serial number", b.serial_no || "not set"));
    }
    r.push(row("Uptime", na(b.uptime_s, dur)));
    r.push(row("Reset cause", na(b.reset_cause, hex2) + " (" + na(b.resets) + (b.model === 48 ? " hub/serial chip resets)" : " hub/FTDI resets)")));
    r.push(row("+24V", na(b.v24, function (v) { return num(v, 2) + " V"; })));
    r.push(row("+5V", na(b.v5, function (v) { return num(v, 3) + " V"; }) + ", " +
               na(b.i5_ma, function (v) { return v + " mA"; })));
    r.push(row("+3.3V", na(b.v33, function (v) { return num(v, 3) + " V"; }) + ", " +
               na(b.i33_ma, function (v) { return v + " mA"; })));
    if (in24) {
      r.push(row("24 V input", num(in24.v, 2) + " V, " + in24.ma + " mA, " + num(in24.w, 2) + " W"));
    }
    if (b.feeds) {  // Rev D: the two supplies on this board's J10; both off = fed over the chain
      r.push(row("24 V supplies", !b.feeds.a && !b.feeds.b ? "none on this board" :
                 "A " + (b.feeds.a ? "on" : "off") + ", B " + (b.feeds.b ? "on" : "off"),
                 b.status2 && b.status2.indexOf("FEED_LOST") >= 0 ? "cw-bad" : ""));
    }
    r.push(row("Status", words(b.status), bad(b.status)));
    r.push(row("Alert latch", words(b.alert_latch), bad(b.alert_latch)));
    r.push(row("Status 2", words(b.status2), bad(b.status2)));
    return h + '<table class="table table-sm cw-kv"><tbody>' + r.join("") + "</tbody></table>" +
           '<p class="small text-body-secondary px-2 py-1 mb-0">Alert mask: ' +
           esc(words(b.alert_mask)) + "</p>" + buttons(b) + "</section></div>";
  }
  function safeCard(b) {
    try { return card(b || {}); } catch (e) {
      return head("Board " + (b && b.board || "?"), "", "unreadable") +
             '<div class="card-body"><p class="mb-0 text-danger-emphasis">Unreadable data from this board.</p>' +
             "</div></section></div>";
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
    box.innerHTML = d.map(safeCard).join("") ||
      '<div class="col-12"><p class="text-body-secondary">No boards answered.</p></div>';
  }, msg);
})();

// Housekeeping page, Admin: board numbers. The cards above show one board per number; the search also finds
// boards that share one, and tells them apart by the id of their ATtiny.
(function () {
  var box = document.getElementById("hk-numbers");
  if (!box) { return; }
  var list = document.getElementById("hk-numbers-list"), msg = document.getElementById("hk-numbers-msg");
  var esc = escHtml, boards = [], busy = false;
  function say(text, failed) {
    msg.textContent = text;
    msg.className = "mb-0 small " + (failed ? "text-danger-emphasis" : "text-body-secondary");
  }
  function same(n) { return boards.filter(function (b) { return b.board === n; }); }
  function prefix(b) { return "TKOC-" + (b.model === 48 ? "48" : b.hw_rev === "C" ? "C1" : b.hw_rev) + "-"; }
  function serialCell(b) {
    if (b.serial_no) { return '<span class="font-monospace">' + esc(b.serial_no) + "</span>"; }
    if (!b.id || (b.fw < 7 && b.model !== 48) || !b.hw_rev) { return "-"; }
    return '<div class="d-flex align-items-center gap-1"><span class="font-monospace text-nowrap">' + esc(prefix(b)) +
      '</span><input class="form-control form-control-sm font-monospace" style="width: 4.5rem" maxlength="4" ' +
      'inputmode="numeric" autocomplete="off" placeholder="0001" aria-label="Last 4 digits of the serial number of board ' +
      esc(b.id) + '"><button type="button" class="btn btn-sm btn-outline-primary" data-act="serial" data-id="' +
      esc(b.id) + '">Save</button></div>';
  }
  function render() {
    if (!boards.length) { list.innerHTML = ""; return; }
    list.innerHTML = '<div class="table-responsive"><table class="table table-sm align-middle mb-2"><thead><tr>' +
      '<th scope="col">Board</th><th scope="col">Id</th><th scope="col">Hardware</th>' +
      '<th scope="col">Serial number</th><th scope="col">USB hub memory</th><th scope="col">New board number</th></tr></thead><tbody>' +
      boards.map(function (b) {
        var twice = same(b.board).length > 1, act = "Needs firmware 0x06 or later";
        if (b.model === 48) {
          act = '<button type="button" class="btn btn-sm btn-outline-secondary" data-act="blink" data-id="' + esc(b.id) + '">Blink</button>';
        } else if (b.id) {
          act = '<div class="d-flex flex-wrap gap-2"><select class="form-select form-select-sm w-auto" ' +
            'aria-label="New number for board ' + esc(b.id) + '">' + [1, 2, 3].map(function (n) {
              return "<option" + (n === b.board ? " selected" : "") + ">" + n + "</option>";
            }).join("") + '</select><button type="button" class="btn btn-sm btn-primary" data-act="number" ' +
            'data-id="' + esc(b.id) + '">Change</button><button type="button" ' +
            'class="btn btn-sm btn-outline-secondary" data-act="blink" data-id="' + esc(b.id) + '">Blink</button></div>';
        }
        return "<tr><td>" + esc(b.board) + (twice ? ' <span class="badge text-bg-danger">same number</span>' : "") +
          '</td><td class="font-monospace">' + esc(b.id || "-") + "</td><td>" +
          esc((b.model === 48 ? "48-port, " : "") + (b.hw_rev ? "Rev " + b.hw_rev : "-")) + "</td><td>" + serialCell(b) + "</td><td>" +
          esc(b.id ? hubText(b.hub) : "-") + "</td><td>" + act + "</td></tr>";
      }).join("") + "</tbody></table></div>";
  }
  function post(path) {
    return fetch("/api/housekeeping/boards/" + path, {
      method: "POST", credentials: "same-origin", headers: {"X-CSRF": box.dataset.csrf}
    }).then(function (r) {
      if (r.ok) { return r.json(); }
      return r.text().then(function (txt) { throw new Error(txt.slice(0, 300) || "error " + r.status); });
    });
  }
  function scan() {
    return post("scan").then(function (d) { boards = d; render(); return d; });
  }
  // run one step at a time, with every control off meanwhile
  function work(text, step) {
    busy = true;
    say(text);
    function off(v) {
      Array.prototype.forEach.call(box.querySelectorAll("button, select, input"), function (x) { x.disabled = v; });
    }
    off(true);
    step().then(function (t) { say(t); }, function (e) { say("Failed: " + e.message, true); })
      .then(function () { busy = false; off(false); });
  }
  function change(id, n) {
    var me = boards.filter(function (b) { return b.id === id; })[0], other = same(n)[0];
    if (!me) { return; }
    if (me.board === n) { say("This board already is board " + n + "."); return; }
    if (other && !other.id) { say("Board " + n + " has old firmware, so its number cannot be changed.", true); return; }
    var first = 16 * (n - 1) + 1;
    if (!window.confirm((other ? "Board " + n + " exists already (" + other.id + "). The two boards exchange numbers.\n\n" : "") +
        "Board " + id + " becomes board " + n + ": its ports are then serial" + first + " to serial" + (first + 15) +
        ". Labels and speeds stay with the port names, not with the board.\n\nThe console ports of " +
        (other ? "both boards" : "this board") + " drop for a few seconds.")) { return; }
    work("Changing the number. This takes about ten seconds...", function () {
      return post(id + (other ? "/swap/" + other.id : "/number/" + n)).then(function (d) {
        var odd = d.boards.filter(function (b) { return b.hub !== "ok"; });
        var done = d.boards.map(function (b) { return b.id + " is now board " + b.board + "."; }).join(" ") +
          odd.map(function (b) {
            return " Board " + b.board + ": USB hub memory is \"" + hubText(b.hub) + "\", so the port names may not " +
              "follow the new number. See the administrator guide.";
          }).join("");
        return scan().then(function () { return done; }, function () { return done; });
      });
    });
  }
  function setSerial(id, digits) {
    var me = boards.filter(function (b) { return b.id === id; })[0];
    if (!me) { return; }
    if (!/^[0-9]{4}$/.test(digits) || digits === "0000") { say("Type the 4 digits that are on the board, for example 0001.", true); return; }
    var sn = prefix(me) + digits;
    if (!window.confirm("Board " + id + " gets the serial number " + sn + ".\n\nThis can be done only once. " +
        "The number cannot be changed or removed afterwards. Is it the same as on the board?")) { return; }
    work("Saving the serial number...", function () {
      return post(id + "/serial/" + sn).then(function () {
        var done = "Board " + id + " is now " + sn + ".";
        return scan().then(function () { return done; }, function () { return done; });
      });
    });
  }
  box.addEventListener("click", function (ev) {
    var t = ev.target;
    if (busy || !t.dataset || !t.dataset.act) { return; }
    if (t.dataset.act === "scan") {
      work("Looking for boards...", function () {
        return scan().then(function (d) {
          var twice = d.some(function (b) { return same(b.board).length > 1; });
          return d.length + (d.length === 1 ? " board found." : " boards found.") +
            (twice ? " Give the boards that share a number different ones. Blink shows which board is which." : "");
        });
      });
    } else if (t.dataset.act === "blink") {
      work("...", function () {
        return post(t.dataset.id + "/blink").then(function () {
          return "The MCU LED of board " + t.dataset.id + " flashes fast for 20 seconds.";
        });
      });
    } else if (t.dataset.act === "serial") {
      setSerial(t.dataset.id, t.parentNode.querySelector("input").value.trim());
    } else if (t.dataset.act === "number") {
      change(t.dataset.id, Number(t.parentNode.querySelector("select").value));
    }
  });
})();

// Ports page: 16 rows per connected board from /api/ports (board 1 always), one card per board
// (three across on a laptop). A board with every port down is folded into one "Board N not connected" row until
// clicked. The filter box hides rows whose port, label and users do not match.
(function () {
  var box = document.getElementById("ports-table");
  if (!box) { return; }
  var esc = escHtml, admin = box.dataset.admin === "1";
  var openText = box.dataset.open === "Open" ? "Open" : "Spy";
  var filterEl = document.getElementById("ports-filter");
  var expanded = {}, last = null;
  function matches(p, q) {
    if (!q) { return true; }
    return [p.port, p.label, (p.users || []).join(" ")].join(" ").toLowerCase().indexOf(q) >= 0;
  }
  function stateBadge(st) {
    var cls = st === "up" ? "text-bg-success" : (st === "down" ? "text-bg-secondary" : "text-bg-warning");
    return '<span class="badge ' + cls + '">' + esc(st) + "</span>";
  }
  function row(p) {
    var url = "/ports/" + esc(p.port);
    var users = p.users && p.users.length ? p.users.join(", ") : "";
    var who = users ? ' <span class="cw-users" title="' + esc(users) + '">' +
              '<span class="material-icons" aria-hidden="true">person</span>' +
              esc(p.users.length) + '<span class="visually-hidden"> ' + esc(users) + "</span></span>" : "";
    return '<tr class="' + esc(p.state) + '">' +
           '<td class="c-port">' + esc(p.port) + "</td>" +
           '<td class="c-label" title="' + esc(p.label) + '">' + esc(p.label) + "</td>" +
           '<td class="c-baud">' + esc(p.baud) + "</td>" +
           '<td class="c-state">' + stateBadge(p.state) + who + "</td>" +
           '<td class="c-act"><a class="btn btn-sm btn-outline-primary" href="' + url +
           '" target="_blank" rel="noopener" title="' + openText + " " + esc(p.port) +
           (openText === "Spy" ? " (read-only)" : "") + '"><span class="material-icons" aria-hidden="true">' +
           (openText === "Spy" ? "visibility" : "terminal") + '</span><span class="cw-act-text">' +
           openText + "</span></a>" +
           (admin ? ' <a class="btn btn-sm btn-outline-secondary" href="/ports?edit=' + esc(p.port) +
                    '" title="Settings for ' + esc(p.port) + '" aria-label="Settings for ' + esc(p.port) +
                    '"><span class="material-icons" aria-hidden="true">tune</span></a>' : "") +
           "</td></tr>";
  }
  function boardCard(b, list, q) {
    var up = list.filter(function (p) { return p.state === "up"; }).length;
    var allDown = list.every(function (p) { return p.state === "down"; });
    var shown = list.filter(function (p) { return matches(p, q); });
    if (q && !shown.length) { return ""; }
    var out = [], title = list[0].group || "Board " + b;  // a Console Server 48 is one board: cards of 16 jacks
    if (allDown && !q) {
      out.push('<tr class="board-row cw-fold" data-board="' + esc(b) + '"><td colspan="5">' +
               (expanded[b] ? "\u25be " : "\u25b8 ") + esc(title) + (list[0].group ? " are down (" : " not connected (") + list.length + " ports)</td></tr>");
    }
    if (!allDown || q || expanded[b]) { shown.forEach(function (p) { out.push(row(p)); }); }
    return '<div class="col-12 col-md-6 col-xl-4"><section class="card">' +
           '<div class="card-header"><span class="material-icons text-body-secondary" aria-hidden="true">developer_board</span>' +
           '<h2 class="h6 mb-0">' + esc(title) + "</h2>" +
           '<span class="ms-auto small text-body-secondary">' + up + " of " + list.length + " up</span></div>" +
           '<table class="table table-sm table-hover"><thead><tr>' +
           '<th class="c-port" scope="col">Port</th><th class="c-label" scope="col">Label</th>' +
           '<th class="c-baud" scope="col">Baud</th><th class="c-state" scope="col">State</th>' +
           '<th class="c-act" scope="col"><span class="visually-hidden">Actions</span></th></tr></thead>' +
           "<tbody>" + out.join("") + "</tbody></table></section></div>";
  }
  function render(d) {
    last = d;
    var boards = {}, order = [];
    var q = filterEl ? filterEl.value.trim().toLowerCase() : "";
    d.forEach(function (p) {
      if (!boards[p.board]) { boards[p.board] = []; order.push(p.board); }
      boards[p.board].push(p);
    });
    box.innerHTML = order.map(function (b) { return boardCard(b, boards[b], q); }).join("") ||
      '<div class="col-12"><p class="text-body-secondary">' + (q ? "No port matches the filter." : "No ports.") + "</p></div>";
  }
  box.addEventListener("click", function (ev) {
    var tr = ev.target.closest ? ev.target.closest("tr.board-row") : null;
    if (!tr) { return; }
    var b = tr.dataset.board;
    expanded[b] = !expanded[b];
    if (last) { render(last); }
  });
  if (filterEl) {
    filterEl.addEventListener("input", function () { if (last) { render(last); } });
  }
  startPoller(box.dataset.poll, render, document.getElementById("ports-updated"));
})();

// Network change pending page: countdown to the rollback, as text and a progress bar.
(function () {
  var el = document.getElementById("net-countdown");
  if (!el) { return; }
  // Server-computed remaining seconds, counted on the browser's own clock (no Pi/browser skew).
  // The bar is the share of the whole rollback window that is left, so it does not start full.
  var remaining = Math.max(0, parseInt(el.dataset.remaining, 10) || 0);
  var total = Math.max(remaining, parseInt(el.dataset.total, 10) || 0);
  var end = Date.now() + remaining * 1000;
  var bar = document.querySelector(".cw-countdown .progress-bar");
  var track = bar ? bar.parentNode : null;
  function tick() {
    var left = Math.max(0, Math.round((end - Date.now()) / 1000));
    el.textContent = left;
    if (bar) {
      bar.style.width = (total ? left / total * 100 : 0) + "%";
      bar.textContent = left + " s";
      bar.classList.toggle("bg-danger", left <= Math.min(30, total / 4));
      track.setAttribute("aria-valuenow", left);
    }
    if (left === 0) {
      el.parentNode.appendChild(document.createTextNode(" The time is up; the Pi is going back to the old settings."));
      clearInterval(timer);
    }
  }
  var timer = setInterval(tick, 1000);
  tick();
})();

// Settings page, ACME section: show the fields of the chosen method/CA, and while a certificate
// request is running poll its status every 3 s until it finishes.
(function () {
  var card = document.getElementById("acme-card");
  if (!card) { return; }
  function toggle(selectId, attr) {
    var sel = document.getElementById(selectId);
    function apply() {
      Array.prototype.forEach.call(document.querySelectorAll("[" + attr + "]"), function (el) {
        el.hidden = el.getAttribute(attr).split(" ").indexOf(sel.value) < 0;  // one value or a list
      });
    }
    sel.addEventListener("change", apply);
    apply();
  }
  toggle("acme-method", "data-acme-method");
  toggle("acme-ca", "data-acme-ca");
  var stateEl = document.getElementById("acme-state");
  var msgEl = document.getElementById("acme-message");
  var whenEl = document.getElementById("acme-when");
  var WORDS = {running: "Requesting\u2026", ok: "OK", failed: "Failed", action_required: "Action needed",
               idle: "No request yet"};
  var listEl = document.getElementById("acme-cnames");
  function show(d) {
    stateEl.textContent = WORDS[d.state] || d.state;
    var when = d.checked || d.finished;
    whenEl.textContent = typeof when === "string" && when ? " (" + when.slice(0, 16).replace("T", " ") + " UTC)" : "";
    msgEl.textContent = d.message ? ": " + d.message : "";
    listEl.textContent = "";
    (d.cnames || []).forEach(function (c) {
      var li = document.createElement("li");
      li.textContent = c.name + " CNAME " + c.target;
      listEl.appendChild(li);
    });
  }
  var failures = 0;
  function poll() {
    fetch("/api/acme/status", {credentials: "same-origin"}).then(function (r) {
      return r.ok ? r.json() : null;
    }).then(function (d) {
      if (!d) { throw new Error("no status"); }
      failures = 0;
      if (d.state === "running") { show(d); setTimeout(poll, 3000); return; }
      // Finished: reload once so the current-certificate rows show the new certificate too.
      window.location.reload();
    }).catch(function () {
      failures += 1;
      if (failures >= 5) {
        msgEl.textContent = ": Lost contact while the web service restarted \u2014 reload the page.";
        return;
      }
      setTimeout(poll, 3000);
    });
  }
  if (card.dataset.acmeState === "running") { setTimeout(poll, 3000); }
})();
