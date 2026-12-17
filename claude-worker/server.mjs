// Internal worker that runs the Claude Code CLI in headless mode for the PomLead backend.
// Not published to the host. Never logs prompts, tokens or API keys.

import http from "node:http";
import { spawn } from "node:child_process";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { randomUUID } from "node:crypto";
import { APPEND_SYSTEM_FILE, ArgsError, buildArgs } from "./args.mjs";

const PORT = Number(process.env.PORT || 8098);
const CLAUDE_BIN = process.env.CLAUDE_BIN || "claude";
const MAX_CONCURRENT = Math.max(1, Number(process.env.CLAUDE_MAX_CONCURRENT || 4));
const MAX_TIMEOUT_SEC = 900;
const MAX_BODY_BYTES = 2 * 1024 * 1024;
const MAX_STDOUT_BYTES = 2 * 1024 * 1024;
const MAX_STDERR_CHARS = 4000;

let running = 0;
const waiting = [];

function json(res, status, body) {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify(body));
}

function fail(res, status, code, message) {
  json(res, status, { ok: false, error_code: code, message });
}

function redact(text, secrets) {
  let out = String(text || "");
  for (const secret of secrets) {
    if (secret && secret.length >= 8) out = out.split(secret).join("[redacted]");
  }
  return out;
}

async function acquire() {
  if (running < MAX_CONCURRENT) {
    running += 1;
    return;
  }
  await new Promise((resolve) => waiting.push(resolve));
  running += 1;
}

function release() {
  running -= 1;
  const next = waiting.shift();
  if (next) next();
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    let size = 0;
    const chunks = [];
    req.on("data", (chunk) => {
      size += chunk.length;
      if (size > MAX_BODY_BYTES) {
        reject(new Error("Request body too large"));
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on("end", () => resolve(Buffer.concat(chunks).toString("utf8")));
    req.on("error", reject);
  });
}

/** A fresh environment: only what the CLI needs, so no stray ANTHROPIC_API_KEY overrides the login token. */
function cliEnv(authMode, apiKey) {
  const env = {
    PATH: process.env.PATH || "/usr/local/bin:/usr/bin:/bin",
    HOME: process.env.HOME || "/home/node",
    LANG: "C.UTF-8",
    DISABLE_AUTOUPDATER: "1",
    DISABLE_TELEMETRY: "1",
    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC: "1",
    CLAUDE_CODE_SKIP_PROMPT_HISTORY: "1",
  };
  if (authMode === "api_key") env.ANTHROPIC_API_KEY = apiKey;
  else env.CLAUDE_CODE_OAUTH_TOKEN = process.env.CLAUDE_CODE_OAUTH_TOKEN || "";
  return env;
}

async function runClaude(body) {
  const authMode = body.auth_mode === "api_key" ? "api_key" : "oauth_token";
  const apiKey = authMode === "api_key" ? String(body.api_key || "") : "";
  const secrets = [apiKey, process.env.CLAUDE_CODE_OAUTH_TOKEN || ""];
  const timeoutMs = Math.min(Math.max(Number(body.timeout_sec) || 120, 10), MAX_TIMEOUT_SEC) * 1000;
  const cwd = await mkdtemp(join(tmpdir(), "claude-run-"));
  try {
    // Extra system instructions (e.g. the humanizer skill) go through a file, not argv.
    let appendSystemFile;
    if (typeof body.append_system_prompt === "string" && body.append_system_prompt.trim()) {
      appendSystemFile = join(cwd, APPEND_SYSTEM_FILE);
      await writeFile(appendSystemFile, body.append_system_prompt, { encoding: "utf8", mode: 0o600 });
    }
    const args = buildArgs(body, { appendSystemFile });
    return await new Promise((resolve) => {
      const child = spawn(CLAUDE_BIN, args, { cwd, env: cliEnv(authMode, apiKey), stdio: ["pipe", "pipe", "pipe"] });
      let stdout = "";
      let stdoutBytes = 0;
      let stderr = "";
      let timedOut = false;
      const timer = setTimeout(() => {
        timedOut = true;
        child.kill("SIGTERM");
        setTimeout(() => child.kill("SIGKILL"), 5000).unref();
      }, timeoutMs);
      child.stdout.on("data", (chunk) => {
        stdoutBytes += chunk.length;
        if (stdoutBytes <= MAX_STDOUT_BYTES) stdout += chunk.toString("utf8");
      });
      child.stderr.on("data", (chunk) => {
        if (stderr.length < MAX_STDERR_CHARS) stderr += chunk.toString("utf8");
      });
      child.on("error", (err) => {
        clearTimeout(timer);
        const message = err.code === "ENOENT" ? `Claude Code CLI not found (${CLAUDE_BIN})` : "Could not start Claude Code";
        resolve({ ok: false, error_code: "cli_not_found", message });
      });
      child.on("close", (code) => {
        clearTimeout(timer);
        resolve({
          ok: true,
          exit_code: code,
          timed_out: timedOut,
          stdout: redact(stdout, secrets),
          stderr: redact(stderr.slice(0, MAX_STDERR_CHARS), secrets),
        });
      });
      // The prompt goes through stdin, not argv, so long prompts are not limited by argument size.
      child.stdin.on("error", () => {});
      child.stdin.end(String(body.prompt));
    });
  } finally {
    await rm(cwd, { recursive: true, force: true });
  }
}

async function handleGenerate(req, res) {
  let body;
  try {
    body = JSON.parse(await readBody(req));
  } catch {
    return fail(res, 400, "bad_request", "Invalid JSON body");
  }
  if (!body || typeof body.prompt !== "string" || !body.prompt.trim()) {
    return fail(res, 400, "bad_request", "prompt is required");
  }
  if (body.auth_mode === "api_key" && !body.api_key) {
    return fail(res, 400, "missing_api_key", "API key mode needs an Anthropic API key.");
  }
  if (body.auth_mode !== "api_key" && !process.env.CLAUDE_CODE_OAUTH_TOKEN) {
    return fail(
      res,
      400,
      "missing_oauth_token",
      "CLAUDE_CODE_OAUTH_TOKEN is not set for pomlead-claude-worker. Run `claude setup-token`, put the token in .env and recreate the container.",
    );
  }
  let model;
  try {
    const checked = buildArgs(body); // validates before queueing
    model = checked[checked.indexOf("--model") + 1];
  } catch (err) {
    if (err instanceof ArgsError) return fail(res, 400, err.code, err.message);
    throw err;
  }
  const id = randomUUID().slice(0, 8);
  const started = Date.now();
  await acquire();
  try {
    const result = await runClaude(body);
    const append = body.append_system_prompt ? " append_system=yes" : "";
    console.log(`[${id}] mode=${body.auth_mode || "oauth_token"} model=${model}${append} exit=${result.exit_code ?? "-"} timed_out=${Boolean(result.timed_out)} ms=${Date.now() - started}`);
    return json(res, result.ok ? 200 : 502, result);
  } finally {
    release();
  }
}

function handleHealth(res) {
  json(res, 200, {
    ok: true,
    oauth_token_configured: Boolean(process.env.CLAUDE_CODE_OAUTH_TOKEN),
    running,
    waiting: waiting.length,
  });
}

const server = http.createServer((req, res) => {
  if (req.method === "GET" && req.url === "/health") return handleHealth(res);
  if (req.headers["x-pomlead-internal"] !== "1") return fail(res, 403, "forbidden", "Internal endpoint");
  if (req.method === "POST" && req.url === "/internal/generate") {
    return handleGenerate(req, res).catch(() => fail(res, 500, "worker_error", "Claude worker error"));
  }
  return fail(res, 404, "not_found", "Not found");
});

server.listen(PORT, "0.0.0.0", () => {
  console.log(`pomlead-claude-worker listening on ${PORT} (max concurrent ${MAX_CONCURRENT})`);
});
