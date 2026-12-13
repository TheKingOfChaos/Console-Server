// Browser terminal for one console port: xterm.js <-> /ws/port/<port>.
// Keyboard input goes to the device unchanged (Ctrl-E included); conserver commands
// come only from the toolbar, which the server maps to its escape sequence.
(function () {
  var box = document.getElementById("term");
  if (!box) { return; }
  var port = box.dataset.port;
  var statusEl = document.getElementById("term-status");
  var MAX_FRAME = 4096;
  var term = new Terminal({cursorBlink: true, scrollback: 5000,
                           fontFamily: "monospace", fontSize: 14});
  var fit = new FitAddon.FitAddon();
  term.loadAddon(fit);
  term.open(box);
  fit.fit();
  term.focus();

  var proto = window.location.protocol === "https:" ? "wss://" : "ws://";
  var ws = new WebSocket(proto + window.location.host + "/ws/port/" + encodeURIComponent(port));
  ws.binaryType = "arraybuffer";
  var open = false, ended = false;
  var enc = new TextEncoder();

  function setStatus(text, down) {
    statusEl.textContent = text;
    statusEl.className = "term-status" + (down ? " down" : "");
  }
  function sendJson(obj) {
    if (open) { ws.send(JSON.stringify(obj)); }
  }
  function sendBytes(bytes) {
    // Large pastes go out in frames the server accepts (it closes on > 4 KiB).
    for (var i = 0; open && i < bytes.length; i += MAX_FRAME) {
      ws.send(bytes.subarray(i, i + MAX_FRAME));
    }
  }
  function sendSize() {
    sendJson({type: "resize", cols: term.cols, rows: term.rows});
  }

  ws.onopen = function () {
    open = true;
    setStatus("connected", false);
    sendSize();
  };
  ws.onmessage = function (ev) {
    if (typeof ev.data === "string") {
      var msg = null;
      try { msg = JSON.parse(ev.data); } catch (e) { return; }
      if (msg && msg.type === "ping") { sendJson({type: "pong"}); }
      if (msg && msg.type === "busy") {
        setStatus("connected (port busy: command not sent, try again)", false);
        setTimeout(function () { if (open) { setStatus("connected", false); } }, 3000);
      }
      return;
    }
    term.write(new Uint8Array(ev.data));
  };
  var WHY = {4404: "port not found", 4429: "too many sessions", 4401: "session ended",
             4408: "connection timed out", 1009: "input too large"};
  ws.onclose = function (ev) {
    open = false;
    if (ended) { return; }
    ended = true;
    var why = WHY[ev.code];
    setStatus(why ? "disconnected: " + why : "disconnected", true);
    term.write("\r\n[" + (why ? why + "; " : "") +
               "disconnected — reload to reconnect]\r\n");
    Array.prototype.forEach.call(document.querySelectorAll("[data-tool]"),
                                 function (b) { b.disabled = true; });
  };

  term.onData(function (d) { sendBytes(enc.encode(d)); });
  term.onBinary(function (d) {
    var b = new Uint8Array(d.length);
    for (var i = 0; i < d.length; i++) { b[i] = d.charCodeAt(i) & 255; }
    sendBytes(b);
  });
  term.onResize(sendSize);

  var timer = null;
  window.addEventListener("resize", function () {
    clearTimeout(timer);
    timer = setTimeout(function () { fit.fit(); }, 100);
  });

  document.addEventListener("click", function (ev) {
    var t = ev.target;
    if (!t.dataset || !t.dataset.tool) { return; }
    sendJson({type: "tool", name: t.dataset.tool});
    term.focus();
  });
})();
