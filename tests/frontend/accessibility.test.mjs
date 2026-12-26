import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const pages = [
  "index.html",
  "command-center.html",
  "connector-hub.html",
  "dashboard-studio.html",
  "approval-detail.html",
];

test("prototype pages expose a document language, title, viewport, and main region", async () => {
  for (const page of pages) {
    const html = await readFile(new URL(`../../prototypes/${page}`, import.meta.url), "utf8");
    assert.match(html, /<html lang="en">/, page);
    assert.match(html, /<title>[^<]+<\/title>/, page);
    assert.match(html, /name="viewport"/, page);
    assert.match(html, /<main\b/, page);
  }
});

test("interactive form controls are labelled and M1 form buttons declare their type", async () => {
  for (const page of pages) {
    const html = await readFile(new URL(`../../prototypes/${page}`, import.meta.url), "utf8");
    const unlabelledInputs = [
      ...html.matchAll(/<(?:input|select)\b([^>]*)>/g),
    ].filter((match) => {
      const attrs = match[1];
      const id = attrs.match(/\bid="([^"]+)"/)?.[1];
      return !/\baria-label=/.test(attrs)
        && !(id && html.includes(`for="${id}"`))
        && !/\bdata-widget\b/.test(attrs);
    });
    assert.equal(unlabelledInputs.length, 0, `${page} has an unlabelled form control`);
  }
  for (const page of ["command-center.html", "approval-detail.html"]) {
    const html = await readFile(new URL(`../../prototypes/${page}`, import.meta.url), "utf8");
    const buttons = [...html.matchAll(/<button\b([^>]*)>/g)];
    assert.ok(
      buttons
        .filter((match) => /data-m1-/.test(match[1]))
        .every((match) => /\btype="/.test(match[1])),
      `${page} has an M1 button without an explicit type`,
    );
  }
});

test("prototype includes keyboard focus and reduced-motion support", async () => {
  const [styles, script] = await Promise.all([
    readFile(new URL("../../prototypes/assets/styles.css", import.meta.url), "utf8"),
    readFile(new URL("../../prototypes/assets/app.js", import.meta.url), "utf8"),
  ]);
  assert.match(styles, /:focus-visible/);
  assert.match(styles, /prefers-reduced-motion: reduce/);
  assert.match(script, /event\.key === "Enter"/);
});
