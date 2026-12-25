// Run the built bundle against a fresh loopback-only API. No live service is needed.
import { chromium } from "playwright";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { readFile, mkdir } from "node:fs/promises";
import { once } from "node:events";

const server = spawn(
  "python",
  [
    "-m",
    "uvicorn",
    "biddelta.api:app",
    "--host",
    "127.0.0.1",
    "--port",
    "0",
    "--no-proxy-headers",
    "--no-access-log",
  ],
  { stdio: ["ignore", "ignore", "pipe"] },
);
let browser;
try {
  const url = await new Promise((resolve, reject) => {
    const timer = setTimeout(
      () => reject(Error("Local server startup timed out")),
      15000,
    );
    let log = "";
    server.on("error", reject);
    server.on("exit", () => {
      clearTimeout(timer);
      reject(Error(log));
    });
    server.stderr.on("data", (chunk) => {
      log += chunk;
      const found = log.match(/http:\/\/127\.0\.0\.1:\d+/);
      if (found) {
        clearTimeout(timer);
        resolve(found[0]);
      }
    });
  });
  browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH || undefined,
  });
  console.log("Chromium", browser.version());
  const page = await browser.newPage({
    viewport: { width: 1440, height: 960 },
  });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text());
  });
  page.on("request", (r) => {
    if (/^https?:/.test(r.url()) && new URL(r.url()).origin !== url)
      errors.push("Non-local request: " + r.url());
  });
  page.setDefaultTimeout(7500);
  const loc = (selector) => page.locator(selector);
  const button = (name) => page.getByRole("button", { name, exact: true });
  const show = (text) =>
    page.getByText(text, { exact: true }).first().waitFor();
  async function shot(name) {
    if (!process.env.SCREENSHOTS) return;
    await mkdir(process.env.SCREENSHOTS, { recursive: true });
    await page.screenshot({
      path: process.env.SCREENSHOTS + "/" + name + ".png",
      fullPage: true,
    });
  }
  async function download() {
    const pending = page.waitForEvent("download");
    await button("Export CSV").click();
    const file = await pending;
    assert.equal(file.suggestedFilename(), "biddelta.csv");
    return await readFile(await file.path(), "utf8");
  }
  async function widthCheck(width, height) {
    await page.setViewportSize({ width, height });
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth),
      width,
    );
  }
  await page.goto(url);
  await show("4 active");
  await page.evaluate(() => document.fonts.ready);
  await widthCheck(1440, 960);
  assert.equal(await loc(".row").count(), 5);
  await shot("standard");
  await button("Guide").click();
  await show("Review guide");
  await page.keyboard.press("Escape");
  await loc(".filters button").nth(1).click();
  assert.equal(await loc(".row").count(), 3);
  const csv = await download();
  assert.equal(csv.trim().split("\n").length, 5);
  assert.match(csv, /May 17, 2026",replaced,no/);
  assert.doesNotMatch(csv, /May 12|Form B/);
  await loc(".filters button").last().click();
  assert.equal(await loc(".row").count(), 4);
  await loc(".filters button").first().click();
  console.log("PASS Desktop, filters, help, standard CSV");

  // Follow every evidence link to a rendered PDF and confirm its exact passage.
  let checked = 0;
  for (let i = 0; i < 5; i++) {
    await loc(".row").nth(i).click();
    const links = loc(".quote,.aside");
    for (let j = 0; j < (await links.count()); j++) {
      const link = links.nth(j);
      const label = await link.textContent();
      const expected = (await link.locator(".words").count())
        ? await link.locator(".words").textContent()
        : "[A.1] Clarification deadline: May 12, 2026.";
      const n = label.match(/Page (\d+)/)[1];
      await link.click();
      await loc(".highlight").waitFor();
      assert.equal(await loc(".caption").textContent(), expected);
      assert.match(
        await loc(".pager").textContent(),
        new RegExp("Page " + n + " of 2"),
      );
      assert.ok(await loc("canvas").evaluate((el) => el.width > 500));
      if (checked === 1) {
        await shot("evidence");
        await button("Previous page").click();
        await loc(".highlight").waitFor({ state: "hidden" });
        await button("Next page").click();
        await loc(".highlight").waitFor();
      }
      await button("Close").click();
      checked++;
    }
  }
  assert.equal(checked, 8);
  console.log(
    "PASS All 8 evidence links, highlighted pages and PDF navigation",
  );

  await page.selectOption("select", "conflict");
  await show("1 unresolved");
  assert.equal(await loc(".quote").count(), 2);
  await shot("conflict");
  const flagged = await download();
  assert.match(flagged, /1.1,deadline,,unresolved,yes/);
  assert.ok(await button("Apply decision").isDisabled());
  await page.getByRole("radio").first().check();
  await page
    .getByPlaceholder("Why are you choosing this value?")
    .fill("Conservative internal cutoff");
  await button("Apply decision").click();
  await show("Undo decision");
  const reviewed = await download();
  assert.match(reviewed, /May 10, 2026",reviewed,no/);
  assert.match(reviewed, /original,Conservative internal cutoff/);
  await button("Undo decision").click();
  await show("1 unresolved");
  assert.equal(await download(), flagged);
  console.log("PASS Conflict, decision, CSV audit trail and undo");

  await page
    .locator("input[type=file]")
    .last()
    .setInputFiles("fixtures/addendum.pdf");
  await show("0 unresolved");
  assert.equal(await page.inputValue("select"), "custom");
  const bytes = Array.from(await readFile("fixtures/conflict.pdf"));
  const transfer = await page.evaluateHandle((data) => {
    const dt = new DataTransfer();
    dt.items.add(
      new File([new Uint8Array(data)], "dropped.pdf", {
        type: "application/pdf",
      }),
    );
    return dt;
  }, bytes);
  await loc(".slot").last().dispatchEvent("drop", { dataTransfer: transfer });
  await show("1 unresolved");
  await page.selectOption("select", "standard");
  await show("4 active");
  console.log("PASS File picker, drag-and-drop and demo reset");

  await widthCheck(960, 850);
  await widthCheck(375, 812);
  await shot("mobile");
  await loc(".row").nth(2).click();
  await show("Clause 2.2");
  assert.ok(
    await loc(".evidence").evaluate(
      (el) => el.getBoundingClientRect().top < innerHeight,
    ),
  );
  await loc(".quote").last().click();
  await loc(".highlight").waitFor();
  await widthCheck(375, 812);
  await page.keyboard.press("Escape");
  assert.deepEqual(errors, []);
  console.log(
    "PASS Tablet and mobile widths, mobile source, no page/console errors or off-origin HTTP requests",
  );
} finally {
  await browser?.close();
  if (server.exitCode === null && !server.killed) {
    const done = once(server, "exit");
    server.kill();
    await done;
  }
}
