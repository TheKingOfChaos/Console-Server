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
