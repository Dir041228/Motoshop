/**
 * MotoShop — frontend interactions (vanilla JavaScript, no dependencies).
 *
 * Everything here is presentation behaviour that runs fully offline:
 *   - Off-canvas sidebar for screens below 1024px
 *   - Accessible modal dialogs     ([data-modal-open], [data-modal-close])
 *   - Toast notifications          (window.motoToast + [data-demo-toast])
 *   - Preview-only demo hooks      ([data-demo-form]) — REMOVE the attribute
 *     from a <form> when the backend wires it to a real endpoint.
 *   - POS category chip filtering  ([data-category-filter], presentation only)
 *
 * Cart operations, stock deduction, totals and payment are NOT handled here;
 * they belong to the backend once those features are implemented.
 */
(function () {
  "use strict";

  var openModals = [];
  var lastFocused = null;

  var FOCUSABLE_SELECTOR = [
    "a[href]",
    "button:not([disabled])",
    'input:not([disabled]):not([type="hidden"])',
    "select:not([disabled])",
    "textarea:not([disabled])",
    '[tabindex]:not([tabindex="-1"])',
  ].join(",");

  /* ---------------------------------------------------------------------
     Toasts
     The toast glyphs are the same shapes as static/icons/info.svg,
     circle-check.svg, triangle-alert.svg, circle-alert.svg and x.svg. They
     are kept inline here because each toast needs its own icon colour.
     --------------------------------------------------------------------- */
  var TOAST_TONES = {
    info: {
      wrapper: "bg-sky-50 text-sky-600",
      path: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
    },
    success: {
      wrapper: "bg-emerald-50 text-emerald-600",
      path: '<circle cx="12" cy="12" r="10"/><path d="m16 9-5.5 5.5L8 12"/>',
    },
    warning: {
      wrapper: "bg-amber-50 text-amber-600",
      path: '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    },
    danger: {
      wrapper: "bg-rose-50 text-rose-600",
      path: '<circle cx="12" cy="12" r="10"/><line x1="12" x2="12" y1="8" y2="12"/><line x1="12" x2="12.01" y1="16" y2="16"/>',
    },
  };

  function showToast(message, tone) {
    var container = document.getElementById("toast-container");
    if (!container || !message) return;

    var palette = TOAST_TONES[tone] || TOAST_TONES.info;
    var toast = document.createElement("div");
    toast.className =
      "pointer-events-auto flex animate-toast-in items-start gap-3 rounded-xl border border-slate-200/80 bg-white p-3.5 pr-2.5 shadow-lg shadow-ink-950/10";
    toast.setAttribute("role", "status");

    var iconWrap = document.createElement("span");
    iconWrap.className =
      "flex h-8 w-8 shrink-0 items-center justify-center rounded-lg " + palette.wrapper;
    iconWrap.innerHTML =
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
      'stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" class="h-4 w-4" aria-hidden="true">' +
      palette.path +
      "</svg>";

    var text = document.createElement("p");
    text.className = "flex-1 pt-1 text-sm font-medium leading-snug text-slate-700";
    text.textContent = message;

    var close = document.createElement("button");
    close.type = "button";
    close.className =
      "inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-slate-400 transition hover:bg-slate-100 hover:text-slate-700";
    close.setAttribute("aria-label", "Dismiss notification");
    close.innerHTML =
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
      'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="h-4 w-4" aria-hidden="true">' +
      '<path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>';

    toast.appendChild(iconWrap);
    toast.appendChild(text);
    toast.appendChild(close);
    container.appendChild(toast);

    var removed = false;
    function removeToast() {
      if (removed) return;
      removed = true;
      toast.classList.add("opacity-0", "transition", "duration-200");
      window.setTimeout(function () {
        toast.remove();
      }, 220);
    }

    close.addEventListener("click", removeToast);
    window.setTimeout(removeToast, 4600);
  }

  // Exposed so future page scripts can reuse the same notification style.
  window.motoToast = showToast;

  /* ---------------------------------------------------------------------
     Modals
     --------------------------------------------------------------------- */
  function openModal(modal, trigger) {
    if (!modal || openModals.indexOf(modal) !== -1) return;

    if (openModals.length === 0) lastFocused = document.activeElement;

    // Optional per-trigger title override: data-modal-title="Edit Product"
    var titleEl = modal.querySelector("[data-modal-title]");
    if (titleEl) {
      if (!titleEl.dataset.originalTitle) {
        titleEl.dataset.originalTitle = titleEl.textContent.trim();
      }
      var override = trigger && trigger.dataset.modalTitle;
      titleEl.textContent = override || titleEl.dataset.originalTitle;
    }

    modal.classList.remove("hidden");
    modal.setAttribute("aria-hidden", "false");
    document.documentElement.classList.add("overflow-hidden");
    openModals.push(modal);

    var focusTarget =
      modal.querySelector("[data-modal-autofocus]") ||
      modal.querySelector(FOCUSABLE_SELECTOR) ||
      modal.querySelector("[data-modal-panel]");
    if (focusTarget) {
      window.setTimeout(function () {
        focusTarget.focus({ preventScroll: true });
      }, 40);
    }
  }

  function closeModal(modal) {
    if (!modal || openModals.indexOf(modal) === -1) return;

    modal.classList.add("hidden");
    modal.setAttribute("aria-hidden", "true");
    openModals.splice(openModals.indexOf(modal), 1);

    // Restore the original title and clear preview-only form input.
    var titleEl = modal.querySelector("[data-modal-title]");
    if (titleEl && titleEl.dataset.originalTitle) {
      titleEl.textContent = titleEl.dataset.originalTitle;
    }
    var demoForm = modal.querySelector("[data-demo-form]");
    if (demoForm) demoForm.reset();

    if (openModals.length === 0) {
      document.documentElement.classList.remove("overflow-hidden");
      if (lastFocused && typeof lastFocused.focus === "function") {
        lastFocused.focus({ preventScroll: true });
      }
      lastFocused = null;
    }
  }

  function initModals() {
    document.addEventListener("click", function (event) {
      var opener = event.target.closest("[data-modal-open]");
      if (opener) {
        var target = document.getElementById(opener.dataset.modalOpen);
        if (target) {
          event.preventDefault();
          openModal(target, opener);
        }
        return;
      }

      // Clicking the dimmed backdrop or the empty area around the panel closes.
      if (event.target.matches("[data-modal-backdrop]")) {
        closeModal(event.target.closest("[data-modal]"));
        return;
      }

      var closer = event.target.closest("[data-modal-close]");
      if (closer) closeModal(closer.closest("[data-modal]"));
    });
  }

  /* ---------------------------------------------------------------------
     Preview-only demo hooks
     --------------------------------------------------------------------- */
  function initDemoHooks() {
    // Forms marked data-demo-form are not wired to the backend yet: block the
    // request, close the surrounding modal and explain what happened.
    // Backend integration: remove data-demo-form and set action/method.
    document.addEventListener("submit", function (event) {
      var form = event.target.closest("[data-demo-form]");
      if (!form) return;
      event.preventDefault();

      var message =
        form.dataset.demoMessage ||
        "Preview only — this form will be connected to the backend soon.";
      var modal = form.closest("[data-modal]");
      if (modal) closeModal(modal);
      showToast(message, "info");
    });

    // Any element can show a toast: data-demo-toast="Message" (optional data-demo-tone).
    document.addEventListener("click", function (event) {
      var trigger = event.target.closest("[data-demo-toast]");
      if (!trigger) return;
      showToast(trigger.dataset.demoToast, trigger.dataset.demoTone || "info");
    });
  }

  /* ---------------------------------------------------------------------
     Off-canvas sidebar (screens below 1024px)
     --------------------------------------------------------------------- */
  function initSidebar() {
    var sidebar = document.getElementById("sidebar");
    var overlay = document.getElementById("sidebar-overlay");
    var toggles = Array.prototype.slice.call(
      document.querySelectorAll("[data-sidebar-toggle]")
    );
    if (!sidebar) return;

    function isOpen() {
      return !sidebar.classList.contains("-translate-x-full");
    }

    function setOpen(open, restoreFocus) {
      sidebar.classList.toggle("-translate-x-full", !open);
      if (overlay) overlay.classList.toggle("hidden", !open);
      toggles.forEach(function (btn) {
        btn.setAttribute("aria-expanded", String(open));
      });
      document.documentElement.classList.toggle(
        "overflow-hidden",
        open && window.innerWidth < 1024
      );

      if (open) {
        var closeBtn = sidebar.querySelector("[data-sidebar-close]");
        if (closeBtn) closeBtn.focus({ preventScroll: true });
      } else if (restoreFocus && toggles.length) {
        toggles[0].focus({ preventScroll: true });
      }
    }

    toggles.forEach(function (btn) {
      btn.addEventListener("click", function () {
        setOpen(!isOpen(), false);
      });
    });

    document.querySelectorAll("[data-sidebar-close]").forEach(function (el) {
      el.addEventListener("click", function () {
        setOpen(false, true);
      });
    });

    // Navigating on a small screen should reveal the destination page.
    document.querySelectorAll("[data-sidebar-link]").forEach(function (link) {
      link.addEventListener("click", function () {
        if (window.innerWidth < 1024) setOpen(false, false);
      });
    });

    // Reset drawer state when growing to the desktop layout.
    window.addEventListener("resize", function () {
      if (window.innerWidth >= 1024) {
        sidebar.classList.add("-translate-x-full");
        if (overlay) overlay.classList.add("hidden");
        toggles.forEach(function (btn) {
          btn.setAttribute("aria-expanded", "false");
        });
        document.documentElement.classList.remove("overflow-hidden");
      }
    });
  }

  /* ---------------------------------------------------------------------
     Global keyboard handling: Escape closes, Tab stays inside open modals
     --------------------------------------------------------------------- */
  function initKeyboard() {
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        if (openModals.length > 0) {
          event.preventDefault();
          closeModal(openModals[openModals.length - 1]);
          return;
        }
        var sidebar = document.getElementById("sidebar");
        var toggle = document.querySelector("[data-sidebar-toggle]");
        if (sidebar && !sidebar.classList.contains("-translate-x-full")) {
          sidebar.classList.add("-translate-x-full");
          var overlay = document.getElementById("sidebar-overlay");
          if (overlay) overlay.classList.add("hidden");
          document.documentElement.classList.remove("overflow-hidden");
          if (toggle) {
            toggle.setAttribute("aria-expanded", "false");
            toggle.focus({ preventScroll: true });
          }
        }
        return;
      }

      if (event.key !== "Tab" || openModals.length === 0) return;

      var modal = openModals[openModals.length - 1];
      var focusables = Array.prototype.slice
        .call(modal.querySelectorAll(FOCUSABLE_SELECTOR))
        .filter(function (el) {
          return el.offsetParent !== null;
        });
      if (focusables.length === 0) {
        event.preventDefault();
        return;
      }

      var first = focusables[0];
      var last = focusables[focusables.length - 1];
      var active = document.activeElement;

      if (event.shiftKey) {
        if (active === first || !modal.contains(active)) {
          event.preventDefault();
          last.focus();
        }
      } else if (active === last) {
        event.preventDefault();
        first.focus();
      }
    });
  }

  /* ---------------------------------------------------------------------
     POS category chips — client-side preview filter for the sample cards.
     The real product search/filter will be driven by the backend.
     --------------------------------------------------------------------- */
  function initPosCategoryFilter() {
    var chips = Array.prototype.slice.call(
      document.querySelectorAll("[data-category-filter]")
    );
    var cards = Array.prototype.slice.call(
      document.querySelectorAll("[data-product-category]")
    );
    if (chips.length === 0 || cards.length === 0) return;

    var activeClasses = ["border-ink-900", "bg-ink-900", "text-white", "shadow-sm"];
    var inactiveClasses = ["border-slate-200", "bg-white", "text-slate-600", "hover:bg-slate-50"];

    chips.forEach(function (chip) {
      chip.addEventListener("click", function () {
        var category = chip.dataset.categoryFilter;

        chips.forEach(function (other) {
          var isActive = other === chip;
          activeClasses.forEach(function (cls) {
            other.classList.toggle(cls, isActive);
          });
          inactiveClasses.forEach(function (cls) {
            other.classList.toggle(cls, !isActive);
          });
          other.setAttribute("aria-pressed", String(isActive));
        });

        var visible = 0;
        cards.forEach(function (card) {
          var show = category === "all" || card.dataset.productCategory === category;
          card.classList.toggle("hidden", !show);
          if (show) visible += 1;
        });

        var countEl = document.querySelector("[data-product-count]");
        if (countEl) {
          countEl.textContent = visible + (visible === 1 ? " product" : " products");
        }
      });
    });
  }

  function init() {
    initSidebar();
    initModals();
    initDemoHooks();
    initKeyboard();
    initPosCategoryFilter();

    // Server-side validation errors can ask a modal to open on page load:
    //   <span data-auto-open="product-modal" hidden></span>
    var autoOpen = document.querySelector("[data-auto-open]");
    if (autoOpen) {
      var autoModal = document.getElementById(autoOpen.dataset.autoOpen);
      if (autoModal) openModal(autoModal, null);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
