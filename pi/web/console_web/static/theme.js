// Colour mode. Loaded in <head> (not inline) so the theme is set before the first paint.
// localStorage "cw-theme": "light", "dark" or "auto" (default: follow the OS setting).
(function () {
  var KEY = "cw-theme", root = document.documentElement;
  var media = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

  function stored() {
    var v = null;
    try { v = window.localStorage.getItem(KEY); } catch (e) { v = null; }
    return v === "light" || v === "dark" ? v : "auto";
  }
  function resolve(choice) {
    if (choice !== "auto") { return choice; }
    return media && media.matches ? "dark" : "light";
  }
  function apply() {
    var choice = stored();
    root.setAttribute("data-bs-theme", resolve(choice));
    root.setAttribute("data-cw-theme", choice);
    mark(choice);
  }
  // Toggle: any element with data-cw-theme-value="light|dark|auto".
  function mark(choice) {
    if (!document.body) { return; }
    Array.prototype.forEach.call(document.querySelectorAll("[data-cw-theme-value]"), function (b) {
      var on = b.getAttribute("data-cw-theme-value") === choice;
      b.classList.toggle("active", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    var icon = document.getElementById("cw-theme-icon");
    if (icon) {
      icon.textContent = {light: "light_mode", dark: "dark_mode", auto: "brightness_auto"}[choice];
    }
  }

  apply();
  if (media) {
    var onChange = function () { if (stored() === "auto") { apply(); } };
    if (media.addEventListener) { media.addEventListener("change", onChange); }
    else if (media.addListener) { media.addListener(onChange); }
  }
  document.addEventListener("DOMContentLoaded", function () {
    mark(stored());
    document.addEventListener("click", function (ev) {
      var b = ev.target.closest ? ev.target.closest("[data-cw-theme-value]") : null;
      if (!b) { return; }
      try { window.localStorage.setItem(KEY, b.getAttribute("data-cw-theme-value")); } catch (e) { }
      apply();
    });
  });
})();
