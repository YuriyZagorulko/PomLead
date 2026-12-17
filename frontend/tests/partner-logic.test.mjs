import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import test from "node:test";

const require = createRequire(import.meta.url);
const ts = require("typescript");
const here = dirname(fileURLToPath(import.meta.url));
const compiled = ts.transpileModule(readFileSync(join(here, "../src/lib/partner-logic.ts"), "utf8"), {
  compilerOptions: { module: ts.ModuleKind.ES2020, target: ts.ScriptTarget.ES2020 },
}).outputText;
const modulePath = join(mkdtempSync(join(tmpdir(), "pomlead-partner-")), "partner-logic.mjs");
writeFileSync(modulePath, compiled);
const logic = await import(pathToFileURL(modulePath).href);

const TZ = { US: "America/New_York", DE: "Europe/Berlin", GB: "Europe/London" };
const RESTRICTED = ["DE", "AT", "CH", "NL", "IT"];

test("country change sets timezone and email default", () => {
  let form = logic.emptyAgencyForm();
  form = logic.withCountry(form, "DE", TZ, RESTRICTED);
  assert.equal(form.timezone, "Europe/Berlin");
  assert.equal(form.email_outreach_allowed, false);
  form = logic.withCountry(form, "US", TZ, RESTRICTED);
  assert.equal(form.timezone, "America/New_York");
  assert.equal(form.email_outreach_allowed, true);
});

test("manual timezone and email choice survive a country change", () => {
  let form = { ...logic.emptyAgencyForm(), timezone: "America/Chicago", email_outreach_allowed: true, email_outreach_touched: true };
  form = logic.withCountry(form, "DE", TZ, RESTRICTED);
  assert.equal(form.timezone, "America/Chicago");
  assert.equal(form.email_outreach_allowed, true);
});

test("restricted countries are empty by default and no country warning exists", () => {
  assert.deepEqual(logic.DEFAULT_RESTRICTED_EMAIL_COUNTRIES, []);
  assert.equal(logic.emailOverrideWarning, undefined);
  assert.equal(logic.isRestrictedCountry("DE", logic.DEFAULT_RESTRICTED_EMAIL_COUNTRIES), false);
});

test("payload requires name and website and validates emails", () => {
  const base = { ...logic.emptyAgencyForm(), name: "Acme", website: "acme.com" };
  assert.equal(logic.agencyPayload({ ...base, name: " " }).ok, false);
  assert.equal(logic.agencyPayload({ ...base, website: "" }).ok, false);
  assert.equal(logic.agencyPayload({ ...base, country: "USA" }).ok, false);
  assert.equal(logic.agencyPayload({ ...base, general_email: "nope" }).ok, false);
  const bad = { ...base, contacts: [{ ...logic.emptyContact(true), full_name: "Ann", email: "ann@" }] };
  assert.equal(logic.agencyPayload(bad).ok, false);
});

test("payload drops empty contact rows, trims and splits tags", () => {
  const form = {
    ...logic.emptyAgencyForm(),
    name: " Acme ",
    website: "acme.com",
    country: "us",
    tags: "webflow, , warm ",
    contacts: [logic.emptyContact(true), { ...logic.emptyContact(), full_name: "Bob", email: "bob@acme.com" }],
  };
  const result = logic.agencyPayload(form);
  assert.equal(result.ok, true);
  assert.equal(result.body.name, "Acme");
  assert.equal(result.body.country, "US");
  assert.deepEqual(result.body.tags, ["webflow", "warm"]);
  assert.equal(result.body.contacts.length, 1);
  assert.equal(result.body.contacts[0].full_name, "Bob");
  assert.equal(result.body.city, null);
});

test("payload rejects two primary contacts", () => {
  const form = {
    ...logic.emptyAgencyForm(),
    name: "Acme",
    website: "acme.com",
    contacts: [
      { ...logic.emptyContact(true), full_name: "Ann" },
      { ...logic.emptyContact(true), full_name: "Bob" },
    ],
  };
  assert.equal(logic.agencyPayload(form).ok, false);
});

test("stage tones cover every stage", () => {
  for (const [stage] of logic.STAGES) assert.ok(logic.stageTone(stage));
  assert.equal(logic.stageTone("partner"), "won");
  assert.equal(logic.stageTone("do_not_contact"), "lost");
});

test("local datetime input round-trips", () => {
  const iso = "2026-12-16T10:30:00.000Z";
  assert.equal(logic.fromLocalInput(logic.toLocalInput(iso)), iso);
  assert.equal(logic.fromLocalInput(""), null);
});

test("isDue treats today and earlier as due", () => {
  const now = new Date(2026, 11, 16, 12, 0);
  assert.equal(logic.isDue(new Date(2026, 11, 16, 23, 0).toISOString(), now), true);
  assert.equal(logic.isDue(new Date(2026, 11, 17, 0, 1).toISOString(), now), false);
  assert.equal(logic.isDue(null, now), false);
});

test("generate form validation", () => {
  const base = logic.defaultGenerateForm("claude_code");
  assert.equal(base.provider, "claude_code");
  assert.equal(logic.generateFormError(base), null);
  assert.match(logic.generateFormError({ ...base, channels: [] }), /channel/);
  assert.match(logic.generateFormError({ ...base, steps: [] }), /step/);
  assert.match(logic.generateFormError({ ...base, channels: ["linkedin_note"], steps: ["follow_up_1"] }), /initial/);
});

test("call estimate counts one note per contact and steps for other channels", () => {
  const form = { ...logic.defaultGenerateForm(), channels: ["email", "linkedin_note"], steps: ["initial", "follow_up_1", "follow_up_2"] };
  assert.equal(logic.estimateCalls(form, 10), 40);
  assert.equal(logic.estimateCalls({ ...form, contacts: "all" }, 10, 2), 80);
});

test("blocking warnings", () => {
  assert.equal(logic.isBlocking(["multiple_links", "opt_out_added"]), false);
  assert.equal(logic.isBlocking(["note_too_long"]), true);
});

test("model slots follow channel and step", () => {
  assert.equal(logic.modelSlot("email", "initial"), "email_initial");
  assert.equal(logic.modelSlot("email", "follow_up_2"), "email_follow_up");
  assert.equal(logic.modelSlot("linkedin_dm", "follow_up_1"), "linkedin_dm");
  const form = { ...logic.defaultGenerateForm(), channels: ["linkedin_note", "email"], steps: ["follow_up_1"] };
  assert.deepEqual(logic.plannedSlots(form), ["email_follow_up"]); // no note follow-ups
});

test("effective model: dialog, then settings default, then configuration", () => {
  const form = { ...logic.defaultGenerateForm("claude_code"), channels: ["email", "linkedin_dm"], steps: ["initial", "follow_up_1"] };
  const defaults = { email_initial: "haiku" };
  assert.deepEqual(
    logic.effectiveModels(form, defaults, "sonnet").map((item) => [item.slot, item.model, item.source]),
    [["email_initial", "haiku", "settings"], ["email_follow_up", "sonnet", "configuration"], ["linkedin_dm", "sonnet", "configuration"]],
  );
  assert.ok(logic.effectiveModels({ ...form, model: "opus" }, defaults, null).every((item) => item.model === "opus"));
});

test("Claude Code needs a whitelisted model for every planned message", () => {
  const form = { ...logic.defaultGenerateForm("claude_code"), channels: ["email"], steps: ["initial", "follow_up_1"] };
  assert.match(logic.missingModelError(form, { email_initial: "haiku" }, null), /Email · follow-ups/);
  assert.equal(logic.missingModelError(form, { email_initial: "haiku" }, "sonnet"), null);
  assert.equal(logic.missingModelError({ ...form, provider: "cursor" }, {}, null), null); // Cursor has its own default
  assert.match(logic.generateFormError({ ...form, model: "fable" }), /haiku, sonnet or opus/);
  assert.equal(logic.generateFormError({ ...form, model: "opus" }), null);
});

test("partnership interest: unknown and real formats exclude each other", () => {
  assert.deepEqual(logic.toggleInterest(["unknown"], "referral", true), ["referral"]);
  assert.deepEqual(logic.toggleInterest(["referral"], "white_label", true), ["referral", "white_label"]);
  assert.deepEqual(logic.toggleInterest(["referral", "white_label"], "unknown", true), ["unknown"]);
  assert.deepEqual(logic.toggleInterest(["referral"], "referral", false), []);
  assert.equal(logic.partnershipLabel("referral", [{ key: "referral", name: "Referral" }]), "Referral");
  assert.equal(logic.partnershipLabel("gone", []), "gone");
});

test("partnership terms placeholders and validation", () => {
  const terms = "- {{percent}}% for {{ months }} months";
  assert.deepEqual(logic.termPlaceholders(terms), ["percent", "months"]);
  assert.equal(logic.renderTerms(terms, { percent: 10, months: 12 }), "- 10% for 12 months");
  const model = { key: "referral", name: "Referral", description: "d", terms, params: { percent: 10 } };
  assert.match(logic.partnershipModelsError([model]), /months/);
  assert.equal(logic.partnershipModelsError([{ ...model, params: { percent: 10, months: 12 } }]), null);
  assert.match(logic.partnershipModelsError([{ ...model, key: "all", params: { percent: 1, months: 1 } }]), /reserved/);
  assert.deepEqual(logic.moveItem([1, 2, 3], 2, -1), [1, 3, 2]);
  assert.equal(logic.defaultGenerateForm().offer, "auto");
});

test("email goes to the contact's address, else to the agency's general address", () => {
  assert.deepEqual(logic.emailRecipient("info@a.example", { email: "ann@a.example" }), { address: "ann@a.example", general: false });
  assert.deepEqual(logic.emailRecipient("info@a.example", { email: null }), { address: "info@a.example", general: true });
  assert.deepEqual(logic.emailRecipient("info@a.example", null), { address: "info@a.example", general: true });
  assert.deepEqual(logic.emailRecipient(null, { email: null }), { address: null, general: false });
  assert.equal(logic.recipientLabel({ address: "info@a.example", general: true }), "info@a.example (general address)");
  assert.equal(logic.recipientLabel({ address: null, general: false }), "no email address");
});

test("the email contact is the primary usable contact", () => {
  const ann = { full_name: "Ann", is_primary: false, do_not_contact: false };
  const bob = { full_name: "Bob", is_primary: true, do_not_contact: false };
  const cy = { full_name: "Cy", is_primary: true, do_not_contact: true };
  assert.equal(logic.emailContact([ann, bob]), bob);
  assert.equal(logic.emailContact([cy, ann]), ann);
  assert.equal(logic.emailContact([cy]), null);
  assert.equal(logic.emailContact([]), null);
});

test("the description hint asks for what was liked, not only facts", () => {
  assert.match(logic.DESCRIPTION_HINT, /что вам понравилось в их работе/);
});

test("warning labels name the banned phrase and the Humanize outcome", () => {
  assert.equal(logic.warningLabel("banned_phrase:leverage"), "Contains the banned phrase “leverage”");
  assert.match(logic.warningLabel("dashes"), /dash/);
  assert.match(logic.warningLabel("humanize_rejected"), /original draft was kept/);
  assert.equal(logic.warningLabel("something_new"), "something_new");
});

test("banned phrases from the textarea are trimmed and deduplicated", () => {
  assert.deepEqual(logic.parseBannedPhrases("  leverage \nLeverage\n\nI hope  you're well\n"), ["leverage", "I hope you're well"]);
});

test("mark-sent payload needs a date, and a sender address for email", () => {
  const local = logic.toDateTimeLocal(new Date(2026, 11, 17, 9, 5));
  assert.equal(local, "2026-12-17T09:05");
  const email = logic.markSentPayload("email", local, " yuri@example.com ");
  assert.equal(email.from_address, "yuri@example.com");
  assert.equal(new Date(email.sent_at).getTime(), new Date(2026, 11, 17, 9, 5).getTime());
  assert.equal(logic.markSentPayload("email", local, "nope"), null);
  assert.equal(logic.markSentPayload("email", "", "yuri@example.com"), null);
  assert.equal(logic.markSentPayload("linkedin_note", local, "").from_address, null);
});
