import { test } from "node:test";
import assert from "node:assert/strict";
import { ALLOWED_MODELS, ArgsError, buildArgs, checkModel } from "./args.mjs";

function flag(args, name) {
  const index = args.indexOf(name);
  return index === -1 ? undefined : args[index + 1];
}

test("passes the model explicitly with --model", () => {
  for (const model of ALLOWED_MODELS) {
    const args = buildArgs({ model, auth_mode: "oauth_token" });
    assert.equal(flag(args, "--model"), model);
    assert.equal(args.filter((item) => item === "--model").length, 1);
  }
});

test("normalizes case and spaces of an allowed alias", () => {
  assert.equal(flag(buildArgs({ model: " Sonnet " }), "--model"), "sonnet");
});

test("refuses to build arguments without a model", () => {
  for (const model of [undefined, null, "", "   "]) {
    assert.throws(() => buildArgs({ model }), (err) => err instanceof ArgsError && err.code === "model_required");
  }
});

test("rejects values outside the whitelist", () => {
  for (const model of ["fable", "claude-opus-4", "opus --dangerously-skip-permissions", "--bare", "sonnet;rm -rf /"]) {
    assert.throws(() => checkModel(model), (err) => err instanceof ArgsError && err.code === "invalid_model");
    assert.throws(() => buildArgs({ model }), (err) => err instanceof ArgsError && err.code === "invalid_model");
  }
  for (const model of [42, ["opus"], { model: "opus" }]) {
    assert.throws(() => buildArgs({ model }), (err) => err instanceof ArgsError && err.code === "model_required");
  }
});

test("keeps tools disabled and adds bare and budget only in api_key mode", () => {
  const oauth = buildArgs({ model: "haiku", auth_mode: "oauth_token", max_budget_usd: 1 });
  assert.equal(flag(oauth, "--tools"), "");
  assert.ok(!oauth.includes("--bare"));
  assert.ok(!oauth.includes("--max-budget-usd"));
  const api = buildArgs({ model: "opus", auth_mode: "api_key", max_budget_usd: 0.5, json_schema: { type: "object" }, system: "Be brief" });
  assert.ok(api.includes("--bare"));
  assert.equal(flag(api, "--max-budget-usd"), "0.5");
  assert.equal(flag(api, "--json-schema"), '{"type":"object"}');
  assert.equal(flag(api, "--system-prompt"), "Be brief");
});

test("passes extra system instructions only as a file path", () => {
  const without = buildArgs({ model: "haiku", system: "Base", append_system_prompt: "Skill text" });
  assert.equal(without.includes("--append-system-prompt-file"), false);
  assert.equal(without.some((item) => item.includes("Skill text")), false);
  const args = buildArgs({ model: "haiku", system: "Base" }, { appendSystemFile: "/tmp/run/append-system-prompt.md" });
  assert.equal(flag(args, "--append-system-prompt-file"), "/tmp/run/append-system-prompt.md");
  assert.equal(flag(args, "--system-prompt"), "Base");
  assert.equal(flag(args, "--model"), "haiku");
});
