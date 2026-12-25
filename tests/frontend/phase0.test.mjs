import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

test("prototype index is available and labels simulation", async () => {
  const html = await readFile(new URL("../../prototypes/index.html", import.meta.url), "utf8");
  assert.match(html, /SIMULATION/i);
  assert.match(html, /Command Center/);
});
