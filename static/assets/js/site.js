// Theme toggle, BibTeX toggles, active nav link, footer year.

(function () {
  var root = document.documentElement;

  function currentTheme() {
    if (root.dataset.theme) return root.dataset.theme;
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  var toggle = document.getElementById("theme-toggle");
  if (toggle) {
    toggle.addEventListener("click", function () {
      var next = currentTheme() === "dark" ? "light" : "dark";
      root.dataset.theme = next;
      try {
        localStorage.setItem("theme", next);
      } catch (e) {
        // Private browsing: the choice just won't persist.
      }
    });
  }

  document.querySelectorAll("[data-bibtex]").forEach(function (button) {
    button.addEventListener("click", function () {
      var block = document.getElementById(button.getAttribute("aria-controls"));
      if (!block) return;
      block.hidden = !block.hidden;
      button.setAttribute("aria-expanded", String(!block.hidden));
    });
  });

  // Highlight the nav link of the section currently at the top of the viewport.
  var links = Array.prototype.slice.call(document.querySelectorAll(".nav-links a"));
  var sections = links
    .map(function (a) {
      return document.getElementById(a.getAttribute("href").slice(1));
    })
    .filter(Boolean);

  function updateActive() {
    var line = window.scrollY + 120;
    var active = sections[0];
    sections.forEach(function (section) {
      if (section.offsetTop <= line) active = section;
    });
    // At the very bottom the last section may be too short to reach the line.
    if (window.innerHeight + window.scrollY >= document.body.scrollHeight - 2) {
      active = sections[sections.length - 1];
    }
    links.forEach(function (a) {
      a.classList.toggle("active", active && a.getAttribute("href") === "#" + active.id);
    });
  }

  if (sections.length) {
    window.addEventListener("scroll", updateActive, { passive: true });
    updateActive();
  }

  var year = document.getElementById("year");
  if (year) year.textContent = new Date().getFullYear();
})();
