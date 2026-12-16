import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { mkdtempSync, readFileSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import test from "node:test";

const require = createRequire(import.meta.url);
const ts = require("typescript");
const here = dirname(fileURLToPath(import.meta.url));
const src = join(here, "../src");
const compiled = ts.transpileModule(readFileSync(join(src, "lib/crm-logic.ts"), "utf8"), {
  compilerOptions: { module: ts.ModuleKind.ES2020, target: ts.ScriptTarget.ES2020 },
}).outputText;
const modulePath = join(mkdtempSync(join(tmpdir(), "pomlead-crm-")), "crm-logic.mjs");
writeFileSync(modulePath, compiled);
const logic = await import(pathToFileURL(modulePath).href);

const BANNED = [
  "/lead-finder",
  "/discovery-jobs",
  "/email-discovery",
  "/people-search",
  "/sequences",
  "/campaigns",
  'href: "/contacts"',
  'href="/contacts"',
];

function files(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return files(path);
    return path.endsWith(".ts") || path.endsWith(".tsx") || path.endsWith(".css") ? [path] : [];
  });
}

test("primary navigation has the CRM sections and no retired links", () => {
  const hrefs = [...logic.PRIMARY_NAV, ...logic.SETTINGS_NAV].map((item) => item.href);
  assert.deepEqual(hrefs, [
    "/",
    "/companies",
    "/projects",
    "/people",
    "/enrichment",
    "/tags",
    "/outreach",
    "/partner-agencies",
    "/settings",
    "/settings/directories",
    "/settings/integrations",
    "/settings/ai-agents",
    "/settings/partner-outreach",
  ]);
  assert.deepEqual(logic.removedNavHits(hrefs), []);
});

test("outreach generation label uses the selected count", () => {
  assert.equal(logic.outreachGenerateLabel(180), "Generate Outreach for Selected (180)");
});

test("an email does not mark a company confirmed", () => {
  const form = logic.emptyCompanyForm();
  form.name = "Acme";
  form.general_email = "Ada@Example.com";
  const result = logic.companyPayload(form);
  assert.equal(result.ok, true);
  assert.equal(result.body.general_email, "Ada@Example.com");
  assert.equal(result.body.data_status, "unconfirmed");
  assert.equal(result.body.identification_status, "anonymous");
  assert.equal(result.body.general_email_status, "unknown");
  form.identification_status = "confirmed";
  const identified = logic.companyPayload(form);
  assert.equal(identified.body.identification_status, "confirmed");
  assert.equal(identified.body.data_status, "unconfirmed");
  assert.notEqual(identified.body.general_email_status, "valid");
});

test("website and person email formats are rejected before save", () => {
  const company = logic.emptyCompanyForm();
  company.name = "Acme";
  company.website = "acme.test";
  assert.equal(logic.companyPayload(company).ok, false);

  const person = logic.emptyPersonForm();
  person.full_name = "Ada Lovelace";
  person.primary_email = "ada";
  assert.equal(logic.personPayload(person).ok, false);
});

test("tag filters keep any and all in the url", () => {
  const any = logic.parseTagQuery(`?${logic.tagListQuery(["3", "9"], "any")}`);
  assert.deepEqual(any.ids, ["3", "9"]);
  assert.equal(any.match, "any");
  const all = logic.parseTagQuery(`?${logic.tagListQuery(["3", "9"], "all")}`);
  assert.equal(all.match, "all");
  const reset = logic.parseTagQuery(`?${logic.tagListQuery([], "any")}`);
  assert.deepEqual(reset.ids, []);
});

test("paid enrichment stays off until the operator confirms it", () => {
  const unpaid = logic.enrichmentRunBody({ companyIds: [1], allowPaid: true, confirmPaid: false });
  assert.equal(unpaid.allow_paid, false);
  assert.equal(unpaid.domain_search, false);
  assert.equal(unpaid.credit_budget, "34");
  const paid = logic.enrichmentRunBody({ personIds: [2], allowPaid: true, confirmPaid: true });
  assert.equal(paid.allow_paid, true);
  assert.equal(paid.confirm_paid, true);
});

test("application source does not link to retired sections", () => {
  const hits = [];
  for (const path of files(src)) {
    if (path.endsWith("crm-logic.ts")) continue;
    const text = readFileSync(path, "utf8");
    for (const banned of BANNED) {
      if (text.includes(banned)) hits.push(`${path} contains ${banned}`);
    }
  }
  assert.deepEqual(hits, []);
});
