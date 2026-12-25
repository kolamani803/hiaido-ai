(function () {
  "use strict";

  function toast(message) {
    var old = document.querySelector(".toast");
    if (old) old.remove();
    var box = document.createElement("div");
    box.className = "toast";
    box.setAttribute("role", "status");
    box.textContent = message;
    document.body.appendChild(box);
    window.setTimeout(function () { box.remove(); }, 3600);
  }

  document.querySelectorAll("[data-toast]").forEach(function (element) {
    element.addEventListener("click", function () {
      toast(element.getAttribute("data-toast"));
    });
  });

  document.querySelectorAll("[data-tab]").forEach(function (tab) {
    tab.addEventListener("click", function () {
      var group = tab.closest("[data-tabs]");
      var target = tab.getAttribute("data-tab");
      group.querySelectorAll("[data-tab]").forEach(function (item) {
        var active = item === tab;
        item.classList.toggle("active", active);
        item.setAttribute("aria-selected", String(active));
      });
      group.parentElement.querySelectorAll("[data-panel]").forEach(function (panel) {
        panel.hidden = panel.getAttribute("data-panel") !== target;
      });
    });
  });

  document.querySelectorAll("[data-search]").forEach(function (input) {
    input.addEventListener("input", function () {
      var query = input.value.trim().toLowerCase();
      var selector = input.getAttribute("data-search");
      document.querySelectorAll(selector).forEach(function (item) {
        item.hidden = !item.textContent.toLowerCase().includes(query);
      });
    });
  });

  document.querySelectorAll("[data-connector-toggle]").forEach(function (button) {
    button.addEventListener("click", function () {
      var card = button.closest(".connector-card");
      var connected = button.getAttribute("aria-pressed") === "true";
      button.setAttribute("aria-pressed", String(!connected));
      button.textContent = connected ? "Connect" : "Disconnect";
      button.classList.toggle("primary", connected);
      var status = card.querySelector("[data-connection-status]");
      status.className = "pill " + (connected ? "warning" : "success");
      status.textContent = connected ? "Available" : "Connected";
      toast(connected ? "Demo connector disconnected. No real system changed." : "Demo connector configured. No real system changed.");
    });
  });

  document.querySelectorAll("[data-widget]").forEach(function (widget) {
    widget.setAttribute("tabindex", "0");
    function select() {
      document.querySelectorAll("[data-widget]").forEach(function (item) {
        item.classList.toggle("selected", item === widget);
        item.setAttribute("aria-selected", String(item === widget));
      });
      var name = widget.getAttribute("data-widget");
      var field = document.querySelector("#widget-title");
      if (field) field.value = name;
      var label = document.querySelector("#selected-widget");
      if (label) label.textContent = name;
    }
    widget.addEventListener("click", select);
    widget.addEventListener("keydown", function (event) {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        select();
      }
    });
  });

  var title = document.querySelector("#widget-title");
  if (title) {
    title.addEventListener("input", function () {
      var selected = document.querySelector(".widget.selected h3");
      if (selected) selected.textContent = title.value || "Untitled widget";
    });
  }

  document.querySelectorAll("[data-add-widget]").forEach(function (button) {
    button.addEventListener("click", function () {
      toast(button.textContent.trim() + " added to the demo canvas. Use reset to restore.");
      button.disabled = true;
    });
  });

  document.querySelectorAll("[data-decision]").forEach(function (button) {
    button.addEventListener("click", function () {
      var decision = button.getAttribute("data-decision");
      var banner = document.querySelector("#decision-status");
      var label = decision === "approve" ? "Approved in simulation" : "Changes requested in simulation";
      banner.textContent = label + ". No production action was taken.";
      banner.className = "status-banner";
      banner.style.background = decision === "approve" ? "var(--success-soft)" : "var(--warning-soft)";
      banner.style.color = decision === "approve" ? "var(--success)" : "var(--warning)";
      banner.hidden = false;
      document.querySelectorAll("[data-decision]").forEach(function (item) { item.disabled = true; });
      toast(label);
    });
  });

  var reset = document.querySelector("[data-reset]");
  if (reset) {
    reset.addEventListener("click", function () { window.location.reload(); });
  }
})();
