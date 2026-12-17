// Builds the Claude Code CLI arguments. Kept separate from the server so it can be tested.

/** The only values ever passed to --model. */
export const ALLOWED_MODELS = Object.freeze(["haiku", "sonnet", "opus"]);

export class ArgsError extends Error {
  constructor(code, message) {
    super(message);
    this.code = code;
  }
}

/** A whitelisted alias. A model is required: without --model the CLI picks its own default (Opus on some plans). */
export function checkModel(value) {
  const alias = typeof value === "string" ? value.trim().toLowerCase() : "";
  if (!alias) throw new ArgsError("model_required", "A model is required: haiku, sonnet or opus.");
  if (!ALLOWED_MODELS.includes(alias)) throw new ArgsError("invalid_model", "Unsupported model: use haiku, sonnet or opus.");
  return alias;
}

/** File name for extra system instructions inside the run's temporary directory. */
export const APPEND_SYSTEM_FILE = "append-system-prompt.md";

/**
 * appendSystemFile: path of the file holding body.append_system_prompt (written by the server
 * into the run's temporary directory); passed as --append-system-prompt-file.
 */
export function buildArgs(body, { appendSystemFile } = {}) {
  const model = checkModel(body.model);
  const args = [
    "-p",
    "--output-format",
    "json",
    "--model",
    model,
    "--tools",
    "",
    "--permission-mode",
    "dontAsk",
    "--no-session-persistence",
  ];
  if (body.auth_mode === "api_key") args.push("--bare");
  if (body.system) args.push("--system-prompt", String(body.system));
  if (appendSystemFile) args.push("--append-system-prompt-file", String(appendSystemFile));
  if (body.json_schema) args.push("--json-schema", JSON.stringify(body.json_schema));
  if (body.auth_mode === "api_key" && Number(body.max_budget_usd) > 0) {
    args.push("--max-budget-usd", String(Number(body.max_budget_usd)));
  }
  return args;
}
