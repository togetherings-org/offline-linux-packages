// Offline Linux packages: the page's theme and language. Without scripts, the page is in English, and everything works.
(function () {
  "use strict";
  var root = document.documentElement;
  var device = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : { matches: false };
  var chosen = null;

  // The box's menu (Front Desk) calls this when someone changes the theme: "light", "dark", or "auto".
  window.setPageTheme = function (theme) {
    chosen = theme;
    root.setAttribute("data-theme", theme === "dark" || (theme !== "light" && device.matches) ? "dark" : "light");
  };
  function kept(key) { try { return window.localStorage.getItem(key); } catch (e) { return null; } }
  function keep(key, value) { try { window.localStorage.setItem(key, value); } catch (e) { /* private mode */ } }
  // Before anything is drawn, so a dark page doesn't flash white.
  window.setPageTheme(kept("front-desk-theme"));
  if (device.addEventListener) device.addEventListener("change", function () { window.setPageTheme(chosen); });

  // The language: what someone chose here or on the Downloads page, or the browser's.
  function speak(language) {
    root.lang = language;
    var title = root.getAttribute("data-title-" + language);
    if (title) document.title = title;
  }
  speak(kept("offline-downloads-language") || (/^fr/i.test(navigator.language || "") ? "fr" : "en"));

  document.addEventListener("DOMContentLoaded", function () {
    Array.prototype.forEach.call(document.querySelectorAll(".language"), function (button) {
      button.hidden = false;
      button.addEventListener("click", function () {
        keep("offline-downloads-language", button.getAttribute("data-language"));
        speak(button.getAttribute("data-language"));
      });
    });
    // A link to the box's other downloads, if it has a page for them (github.com/togetherings-org/offline-downloads).
    var ask = new XMLHttpRequest();
    ask.open("HEAD", "/downloads");
    ask.onload = function () { document.getElementById("up").hidden = ask.status !== 200; };
    ask.send();
  });
})();
