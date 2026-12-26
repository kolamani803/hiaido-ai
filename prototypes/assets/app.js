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

  function apiHeaders(token, tenant) {
    return {
      "Authorization": "Bearer " + token.trim(),
      "X-Tenant-Id": tenant.trim(),
      "Content-Type": "application/json"
    };
  }

  async function api(path, options) {
    var response = await fetch(path, options);
    var body = null;
    try {
      body = await response.json();
    } catch (_) {
      throw new Error("The service returned an unreadable response.");
    }
    if (!response.ok) {
      var error = new Error(body.detail || body.message || ("Request failed: " + response.status));
      error.status = response.status;
      error.kind = response.status === 401 || response.status === 403 ? "denied" : "error";
      throw error;
    }
    return body;
  }

  function setUiState(root, state, message) {
    if (!root) return;
    root.dataset.state = state;
    root.setAttribute("aria-busy", state === "loading" ? "true" : "false");
    root.textContent = message;
    root.hidden = false;
  }

  async function loadDemoSession(tokenSelector) {
    var session = await api("/api/v1/demo/session");
    var tokenField = document.querySelector(tokenSelector);
    var tenantField = document.querySelector("[data-m1-tenant], [data-m1-approver-tenant]");
    tokenField.value = tokenSelector === "[data-m1-token]"
      ? session.requester_token
      : session.approver_token;
    tenantField.value = session.tenant_id;
    return session;
  }

  var investigationForm = document.querySelector("[data-m1-investigate-form]");
  if (investigationForm) {
    var connectorField = document.querySelector("[data-m1-connector]");
    var targetField = document.querySelector("[data-m1-target]");
    var submitButton = investigationForm.querySelector("button[type=\"submit\"]");
    var investigationBusy = false;
    var connectorTargets = {};
    connectorField.addEventListener("change", function () {
      targetField.replaceChildren(new Option("Select an execution target", ""));
      var targets = connectorTargets[connectorField.value] || [];
      targets.forEach(function (target) {
        targetField.append(new Option(
          target.display_name + " · " + target.target_key + " · auth " + target.auth_revision,
          target.id
        ));
      });
      targetField.disabled = targets.length === 0;
    });

    document.querySelector("[data-m1-load-requester]").addEventListener("click", async function () {
      var status = document.querySelector("[data-m1-session-status]");
      try {
        setUiState(status, "loading", "Loading public demo identity and ready targets…");
        var session = await loadDemoSession("[data-m1-token]");
        var connectors = await api(
          "/api/v1/connectors",
          {headers: apiHeaders(
            document.querySelector("[data-m1-token]").value,
            session.tenant_id
          )}
        );
        connectorTargets = {};
        connectorField.replaceChildren(new Option("Select a connector", ""));
        for (var connectorIndex = 0; connectorIndex < connectors.length; connectorIndex += 1) {
          var connector = connectors[connectorIndex];
          var targets = await api(
            "/api/v1/connectors/" + connector.id + "/targets",
            {headers: apiHeaders(
              document.querySelector("[data-m1-token]").value,
              session.tenant_id
            )}
          );
          var readyTargets = targets.filter(function (target) {
            return target.onboarding_status === "ready" && target.auth_revision > 0;
          });
          if (readyTargets.length) {
            connectorTargets[connector.id] = readyTargets;
            connectorField.append(new Option(connector.name + " · " + connector.environment, connector.id));
          }
        }
        connectorField.disabled = Object.keys(connectorTargets).length === 0;
        targetField.replaceChildren(new Option("Select connector first", ""));
        targetField.disabled = true;
        setUiState(status, "ready", "Demo requester loaded for " +
          Math.floor(session.expires_in_seconds / 60) +
          " minutes; select connector and target.");
      } catch (error) {
        setUiState(status, error.kind || "error", error.message);
        toast(error.message);
      }
    });
    investigationForm.addEventListener("submit", async function (event) {
      event.preventDefault();
      if (investigationBusy) return;
      var token = document.querySelector("[data-m1-token]").value;
      var tenant = document.querySelector("[data-m1-tenant]").value;
      var query = document.querySelector("[data-m1-query]").value;
      var connectorId = connectorField.value;
      var targetId = targetField.value;
      var status = document.querySelector("[data-m1-session-status]");
      var output = document.querySelector("[data-m1-investigation-output]");
      if (!connectorId || !targetId) {
        setUiState(
          status,
          "empty",
          "Select an exact connector and execution target before investigation."
        );
        return;
      }
      investigationBusy = true;
      submitButton.disabled = true;
      setUiState(status, "loading", "Resolving seeded connector and governed agent…");
      output.hidden = true;
      try {
        var headers = apiHeaders(token, tenant);
        var investigation = await api("/api/v1/investigations", {
          method: "POST",
          headers: headers,
          body: JSON.stringify({
            connector_id: connectorId,
            target_id: targetId,
            query: query
          })
        });
        var proposal = await api("/api/v1/actions", {
          method: "POST",
          headers: headers,
          body: JSON.stringify({investigation_id: investigation.id})
        });
        output.replaceChildren();
        var title = document.createElement("h3");
        title.textContent = "SIMULATION RESULT · " + investigation.status;
        var summary = document.createElement("pre");
        summary.className = "code";
        summary.textContent = JSON.stringify({
          investigation_id: investigation.id,
          confidence: investigation.confidence,
          checks: investigation.checks,
          findings: investigation.findings,
          approval_id: proposal.approval.id,
          target_key: proposal.approval.approval.target_key,
          target_auth_revision: proposal.approval.approval.target_auth_revision,
          operation: proposal.approval.approval.operation,
          expires_at: proposal.approval.expires_at
        }, null, 2);
        var approval = document.createElement("a");
        approval.className = "btn primary";
        approval.href = "approval-detail.html?approval=" + proposal.approval.id;
        approval.textContent = "Review exact approval";
        output.append(title, summary, approval);
        output.hidden = false;
        sessionStorage.setItem("m1-tenant", tenant);
        setUiState(status, "ready", "Investigation complete and approval proposal created.");
      } catch (error) {
        setUiState(status, error.kind || "error", error.message);
        toast(error.message);
      } finally {
        investigationBusy = false;
        submitButton.disabled = false;
      }
    });
  }

  var approvalRoot = document.querySelector("[data-m1-approval]");
  if (approvalRoot) {
    var tokenField = document.querySelector("[data-m1-approver-token]");
    var tenantField = document.querySelector("[data-m1-approver-tenant]");
    var idField = document.querySelector("[data-m1-approval-id]");
    var bindingField = document.querySelector("[data-m1-approval-binding]");
    var approveButton = document.querySelector("[data-m1-approve]");
    var resultField = document.querySelector("[data-m1-workflow-result]");
    tenantField.value = sessionStorage.getItem("m1-tenant") || tenantField.value;
    idField.value = new URLSearchParams(window.location.search).get("approval") || "";
    var loadedApproval = null;

    document.querySelector("[data-m1-load-approver]").addEventListener("click", async function () {
      try {
        setUiState(bindingField, "loading", "Loading public demo approver…");
        var session = await loadDemoSession("[data-m1-approver-token]");
        setUiState(bindingField, "ready", "Demo approver loaded; load an exact approval.");
        toast("Demo approver loaded for " + Math.floor(session.expires_in_seconds / 60) + " minutes.");
      } catch (error) {
        setUiState(bindingField, error.kind || "error", error.message);
      }
    });

    document.querySelector("[data-m1-load-approval]").addEventListener("click", async function () {
      try {
        setUiState(bindingField, "loading", "Loading exact approval binding…");
        loadedApproval = await api("/api/v1/approvals/" + encodeURIComponent(idField.value), {
          headers: apiHeaders(tokenField.value, tenantField.value)
        });
        bindingField.textContent = JSON.stringify({
          approval_hash: loadedApproval.approval_hash,
          expires_at: loadedApproval.expires_at,
          binding: loadedApproval.approval
        }, null, 2);
        bindingField.dataset.state = "ready";
        bindingField.setAttribute("aria-busy", "false");
        approveButton.disabled = false;
        toast("Exact approval binding loaded.");
      } catch (error) {
        setUiState(bindingField, error.kind || "error", error.message);
        approveButton.disabled = true;
      }
    });

    approveButton.addEventListener("click", async function () {
      if (!loadedApproval) return;
      approveButton.disabled = true;
      try {
        setUiState(resultField, "loading", "Approving and independently verifying simulation…");
        var decided = await api("/api/v1/approvals/" + encodeURIComponent(idField.value) + "/decision", {
          method: "POST",
          headers: apiHeaders(tokenField.value, tenantField.value),
          body: JSON.stringify({
            approved: true,
            reason: "M1 browser journey verification",
            approval_hash: loadedApproval.approval_hash,
            approval: loadedApproval.approval
          })
        });
        setUiState(resultField, "ready", JSON.stringify({
          status: decided.workflow_run.status,
          verification: decided.workflow_run.verification,
          live_call: false,
          simulated: true
        }, null, 2));
        toast("Simulation approved and independently verified.");
      } catch (error) {
        setUiState(resultField, error.kind || "error", error.message);
      }
    });
  }
})();
