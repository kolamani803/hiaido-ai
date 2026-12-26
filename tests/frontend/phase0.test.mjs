import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

test("prototype index is available and labels simulation", async () => {
  const html = await readFile(new URL("../../prototypes/index.html", import.meta.url), "utf8");
  assert.match(html, /SIMULATION/i);
  assert.match(html, /Command Center/);
});

test("M1 UI contract keeps tokens masked and exact approval simulation-only", async () => {
  const [commandCenter, approval, script] = await Promise.all([
    readFile(new URL("../../prototypes/command-center.html", import.meta.url), "utf8"),
    readFile(new URL("../../prototypes/approval-detail.html", import.meta.url), "utf8"),
    readFile(new URL("../../prototypes/assets/app.js", import.meta.url), "utf8"),
  ]);

  assert.match(commandCenter, /data-m1-token type="password"/);
  assert.match(commandCenter, /data-m1-investigate-form/);
  assert.match(approval, /data-m1-approver-token type="password"/);
  assert.match(approval, /data-m1-approve/);
  assert.match(script, /approval_hash: loadedApproval\.approval_hash/);
  assert.match(script, /approval: loadedApproval\.approval/);
  assert.match(script, /live_call: false/);
  assert.match(script, /simulated: true/);
  assert.match(commandCenter, /data-m1-connector/);
  assert.match(commandCenter, /data-m1-target/);
  assert.match(commandCenter, /aria-live="polite"/);
  assert.match(approval, /aria-busy="false"/);
  assert.match(script, /Select an exact connector and execution target/);
  assert.match(script, /setUiState\(status, "loading"/);
  assert.match(script, /investigationBusy = true/);
  assert.match(script, /submitButton\.disabled = true/);
  assert.match(script, /error\.kind \|\| "error"/);
  assert.match(script, /target\.onboarding_status === "ready"/);
  assert.doesNotMatch(script, /readyTargets\.find/);
  assert.match(script, /target_auth_revision/);
  assert.doesNotMatch(script, /sessionStorage\.setItem\("m1-token"/);
  assert.match(script, /\/api\/v1\/demo\/session/);
  assert.match(commandCenter, /data-m1-load-requester/);
  assert.match(approval, /data-m1-load-approver/);
});
