// RiceMandi — progressive enhancement only.
// Every page must work with JavaScript disabled; HTMX then makes it feel fast.
(function () {
  "use strict";

  // ── HTMX polling ────────────────────────────────────────────────────────────
  // The rate board (Milestone 4) and chat thread (Milestone 8) poll themselves.
  // Poll only while the tab is visible: a merchant on a weak connection should
  // not have their battery drained by a background yard that is not changing.
  const POLL_INTERVALS = { "rm-poll-60": 60000, "rm-poll-5": 5000 };

  let timer = null;
  let pending = null;

  function poll(intervalMs) {
    if (timer) {
      window.clearInterval(timer);
      timer = null;
    }
    if (!intervalMs || document.hidden) return;

    // Re-run every intervalMs; skip a tick if the last one is still in flight.
    timer = window.setInterval(() => {
      if (pending) return;
      pending = true;
      Promise.resolve(window.htmx.trigger(document.body, "rmPoll"))
        .finally(() => {
          pending = false;
        });
    }, intervalMs);

    document.addEventListener("visibilitychange", function onVisible() {
      if (!document.hidden) {
        poll(intervalMs);
      } else {
        poll(null);
        document.removeEventListener("visibilitychange", onVisible);
      }
    });
  }

  function currentInterval() {
    const el = document.querySelector("[data-poll-interval]");
    if (!el) return null;
    return POLL_INTERVALS[el.dataset.pollInterval] || null;
  }

  function restartPolling() {
    poll(currentInterval());
  }

  document.addEventListener("DOMContentLoaded", restartPolling);
  // HTMX swaps the body on every poll; re-arm after each swap.
  document.body.addEventListener("htmx:afterSwap", restartPolling);

  // ── Scroll-reveal (IntersectionObserver) ────────────────────────────────────
  // Respect prefers-reduced-motion: CSS handles it by forcing opacity:1,
  // but we still mark elements as revealed so layout is clean.
  function initScrollReveal() {
    const items = document.querySelectorAll("[data-reveal]");
    if (!items.length) return;

    // If the browser does not support IntersectionObserver, reveal everything.
    if (!("IntersectionObserver" in window)) {
      items.forEach(function (el) { el.classList.add("revealed"); });
      return;
    }

    const observer = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            entry.target.classList.add("revealed");
            observer.unobserve(entry.target);
          }
        });
      },
      {
        threshold: 0.12,   // fire when 12 % of the element is visible
        rootMargin: "0px 0px -40px 0px",  // small bottom offset
      }
    );

    items.forEach(function (el) { observer.observe(el); });
  }

  // ── Glassmorphism navbar on scroll ──────────────────────────────────────────
  function initNavbarScroll() {
    var navbar = document.querySelector(".navbar");
    if (!navbar) return;

    function onScroll() {
      if (window.scrollY > 60) {
        navbar.classList.add("scrolled");
      } else {
        navbar.classList.remove("scrolled");
      }
    }

    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll(); // run once in case the page is loaded mid-scroll
  }

  // ── Animated counter ────────────────────────────────────────────────────────
  // Looks for elements with [data-counter="<integer>"] inside the stats-bar
  // and counts them up once the stats-bar enters the viewport.
  function animateCounter(el, target, duration) {
    var start = 0;
    var startTime = null;

    function step(timestamp) {
      if (!startTime) startTime = timestamp;
      var progress = Math.min((timestamp - startTime) / duration, 1);
      // Ease-out cubic
      var eased = 1 - Math.pow(1 - progress, 3);
      el.textContent = Math.round(eased * target);
      if (progress < 1) {
        requestAnimationFrame(step);
      } else {
        el.textContent = target;
        // Brief pop animation when the number lands
        el.classList.add("pop");
        el.addEventListener("animationend", function () {
          el.classList.remove("pop");
        }, { once: true });
      }
    }

    requestAnimationFrame(step);
  }

  function initCounters() {
    var counters = document.querySelectorAll("[data-counter]");
    if (!counters.length) return;

    // If reduced motion is preferred, skip the animation entirely.
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    if (!("IntersectionObserver" in window)) return;

    var triggered = false;

    var observer = new IntersectionObserver(
      function (entries) {
        if (triggered) return;
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            triggered = true;
            observer.disconnect();
            counters.forEach(function (el) {
              var target = parseInt(el.dataset.counter, 10);
              if (!isNaN(target) && target > 0) {
                animateCounter(el, target, 1200);
              }
            });
          }
        });
      },
      { threshold: 0.3 }
    );

    // Observe the stats-bar container (parent of counters) or fall back to first counter
    var statsBar = document.querySelector(".stats-bar");
    observer.observe(statsBar || counters[0]);
  }

  document.addEventListener("DOMContentLoaded", function () {
    initScrollReveal();
    initNavbarScroll();
    initCounters();
  });
})();
