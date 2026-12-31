// Power page: one card per Power Switch 16 or Power Switch 32, redrawn from /api/power. Uses escHtml from app.js.
(function () {
  var box = document.getElementById("power-cards");
  if (!box) { return; }
  var esc = escHtml, operator = box.dataset.operator === "1", admin = box.dataset.admin === "1";
  var msg = document.getElementById("power-msg"), updated = document.getElementById("power-updated");
  var boards = [], sending = false, soon = null, newest = 0;
  var WORDS = {V24_LOW: "24 V supply is low: outputs are off or cannot turn on", DRIVER_FAULT: "Relay control fault: all outputs are off",
               LIMIT_A: "Input A is at its limit: the rest is waiting", LIMIT_B: "Input B is at its limit: the rest is waiting",
               LIMIT_C: "Input C is at its limit: the rest is waiting", LIMIT_D: "Input D is at its limit: the rest is waiting"};

  function has(list, v) { return (list || []).indexOf(v) >= 0; }
  function amps(ma) { return (ma / 1000).toFixed(1) + " A"; }
  function title(b, n) { return b.names[n - 1] || "Output " + n; }
  function state(b, n) {
    if (has(b.on, n)) { return "on"; }
    if (has(b.cycling, n)) { return "restarting"; }
    return has(b.wanted, n) ? "waiting" : "off";
  }
  function button(n, act, text, cls, name) {
    return '<button type="button" class="btn btn-sm ' + cls + '" data-act="' + act + '" data-out="' + n + '" aria-label="' +
           esc(text + " " + name) + '"' + (sending ? " disabled" : "") + ">" + text + "</button>";
  }
  function row(b, n) {
    var s = state(b, n), name = title(b, n), rise = b.rise_ma ? b.rise_ma[n - 1] : null;
    var badge = {on: "text-bg-success", restarting: "text-bg-warning", waiting: "text-bg-warning", off: "cw-role"}[s];
    var added = s === "on" && rise !== null ? (rise > 0 ? "+" + (rise / 1000).toFixed(2) + " A" : "no change") : "";
    var acts = s === "off" ? button(n, "on", "On", "btn-outline-primary", name)
      : (s === "on" ? button(n, "cycle", "Restart", "btn-outline-secondary", name) + " " : "") + button(n, "off", "Off", "btn-outline-danger", name);
    return '<tr><td class="c-out">' + n + '</td><td class="c-name" title="' + esc(name) + '">' + esc(name) + "</td>" +
           '<td class="c-added" title="Current that the input gained when this output came on">' + added + "</td>" +
           '<td class="c-st"><span class="badge ' + badge + '">' + s + "</span></td>" +
           (operator ? '<td class="c-do">' + acts + "</td>" : "") + "</tr>";
  }
  function side(b, letter, first) {
    var rows = "", ma = {A: b.input_a_ma, B: b.input_b_ma, C: b.input_c_ma, D: b.input_d_ma}[letter];
    if (has(b.missing, first)) {
      return '<div class="col-12 col-xl-6"><div class="px-2 pt-2"><strong>Input ' + letter + '</strong></div><p class="mx-2 text-danger-emphasis">Outputs ' +
             first + " to " + (first + 7) + " do not answer. They may still be on.</p></div>";
    }
    for (var n = first; n < first + 8; n++) { rows += row(b, n); }
    return '<div class="col-12 col-xl-6"><div class="d-flex justify-content-between px-2 pt-2"><strong>Input ' + letter + "</strong>" +
           "<span" + (ma >= b.limit_a * 1000 ? ' class="text-danger-emphasis fw-bold"' : "") + ">" + amps(ma) +
           " of " + Number(b.limit_a).toFixed(1) + ' A</span></div><table class="table table-sm cw-power"><tbody>' + rows + "</tbody></table></div>";
  }
  function card(b) {
    var head = '<div class="card-header d-flex flex-wrap align-items-center gap-2">' +
      '<span class="material-icons text-body-secondary" aria-hidden="true">power</span><h2 class="h6 mb-0">Power board ' + b.board + (b.model === 32 ? ' <span class="fw-normal text-body-secondary">Power Switch 32</span>' : "") + "</h2>";
    var tools = '<span class="ms-auto d-flex gap-2">';
    if (operator && !b.error) { tools += '<button type="button" class="btn btn-sm btn-outline-secondary" data-act="blink">Find it (flash LED)</button>'; }
    if (admin) { tools += '<a class="btn btn-sm btn-outline-secondary" href="/power/' + b.board + '/setup">Names and settings</a>'; }
    if (admin && b.error) { tools += '<button type="button" class="btn btn-sm btn-outline-danger" data-act="forget">Remove</button>'; }
    tools += "</span></div>";
    var body, notes = "";
    if (b.error) {
      body = '<p class="m-3 text-danger-emphasis">Power board ' + b.board + " does not answer (" + esc(b.error) +
             "). Its outputs may still be on.</p>";
    } else {
      (b.status || []).forEach(function (s) { if (WORDS[s]) { notes += '<p class="mx-3 mt-2 mb-0 text-danger-emphasis fw-bold">' + esc(WORDS[s]) + "</p>"; } });
      if ((b.differs || []).length) { notes += '<p class="mx-3 mt-2 mb-0 text-danger-emphasis fw-bold">Outputs 1 to 16 and 17 to 32 have different settings. An administrator must save them again in Names and settings.</p>'; }
      body = notes + '<div class="row g-0">' + side(b, "A", 1) + side(b, "B", 9) + (b.model === 32 ? side(b, "C", 17) + side(b, "D", 25) : "") + "</div>";
    }
    return '<section class="card mb-3" data-board="' + b.board + '">' + head + tools + body + "</section>";
  }
  function draw() {
    // keep the keyboard focus on the same button of the same output
    var f = document.activeElement, key = f && box.contains(f) && f.dataset.act ? [f.closest("[data-board]").dataset.board, f.dataset.out] : null;
    box.innerHTML = boards.map(card).join("");
    if (key && key[1]) {
      var el = box.querySelector('[data-board="' + key[0] + '"] [data-out="' + key[1] + '"]');
      if (el) { el.focus(); }
    }
  }
  function render(d) {
    boards = d.boards;
    if (boards.length) { draw(); }
    else {
      box.innerHTML = '<p class="mb-1">No power board found.</p><p class="text-body-secondary">' +
        esc(d.error || "Power Switch 16 and Power Switch 32 are add-ons with 16 and 32 switched outputs. They are connected to the I2C connector and need their own 24 V.") + "</p>";
    }
    // things are moving: look again in a second
    clearTimeout(soon);
    if (boards.some(function (b) { return !b.error && (has(b.status, "WAITING") || (b.cycling || []).length); })) { soon = setTimeout(refresh, 1000); }
  }
  // an answer that was asked for before a newer one is old news
  function guarded(id) { return function (d) { if (id >= newest) { newest = id; render(d); } }; }
  var count = 0;
  function refresh() {
    var show = guarded(++count);
    return fetch(box.dataset.poll, {credentials: "same-origin"}).then(function (r) {
      if (r.status === 401) { window.location = "/login"; return null; }
      if (!r.ok) { throw new Error("status " + r.status); }
      return r.json();
    }).then(function (d) {
      if (d) { show(d); updated.textContent = "Updated " + new Date().toLocaleTimeString(); }
    }).catch(function () { updated.textContent = "Update failed; retrying..."; });
  }
  function fail(text) { msg.textContent = text; msg.hidden = !text; }
  function send(path) {
    if (sending) { return; }
    sending = true; fail(""); draw();
    fetch("/api/power/" + path, {method: "POST", credentials: "same-origin", headers: {"X-CSRF": box.dataset.csrf}}).then(function (r) {
      if (r.status === 401) { window.location = "/login"; return; }
      if (!r.ok) { return r.text().then(function (t) { fail(r.status === 502 ? "Failed: " + t : "Failed. Load the page again."); }); }
    }).catch(function () { fail("The console server did not answer. The command may or may not have been done."); })
      .then(function () { sending = false; return refresh(); });
  }

  var after = null, askBox = document.getElementById("power-ask");
  function ask(head, text, ok, then) {
    if (!window.bootstrap || !window.bootstrap.Modal) { if (window.confirm(head + "\n" + text)) { then(); } return; }
    document.getElementById("power-ask-title").textContent = head;
    document.getElementById("power-ask-text").textContent = text;
    document.getElementById("power-ask-ok").textContent = ok;
    after = then;
    window.bootstrap.Modal.getOrCreateInstance(askBox).show();
  }
  document.getElementById("power-ask-ok").addEventListener("click", function () {
    var then = after;
    after = null;
    window.bootstrap.Modal.getOrCreateInstance(askBox).hide();
    if (then) { then(); }
  });
  askBox.addEventListener("hidden.bs.modal", function () { after = null; });

  box.addEventListener("click", function (ev) {
    var el = ev.target.closest("[data-act]");
    if (!el || sending) { return; }
    var id = Number(el.closest("[data-board]").dataset.board), act = el.dataset.act, n = Number(el.dataset.out);
    var b = boards.filter(function (x) { return x.board === id; })[0];
    if (!b) { return; }
    var what = n ? title(b, n) + " (board " + id + ", output " + n + ")" : "";
    function go() { send(id + "/" + (n ? n + "/" : "") + act); }
    if (act === "off") {
      ask("Turn off " + title(b, n) + "?", what + " loses power until somebody turns it on again. If your connection to this page goes through it, you cannot do that from here.", "Turn off", go);
    } else if (act === "cycle") {
      ask("Restart " + title(b, n) + "?", what + " is off for 10 seconds, then comes on by itself, also if this page loses its connection.", "Restart", go);
    } else if (act === "forget") {
      ask("Remove power board " + id + " from the page?", "The names of its outputs are deleted. If the board answers again, it comes back without names.", "Remove", go);
    } else { go(); }
  });

  refresh();
  setInterval(function () { if (!sending) { refresh(); } }, 5000);
})();
