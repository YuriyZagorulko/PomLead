import http from "node:http";

const PORT = Number(process.env.PORT || 8099);
const MOCK = ["1", "true", "yes"].includes(String(process.env.POMLEAD_MOCK_PROVIDERS || "").toLowerCase());
const LIST_ATTEMPTS = Number(process.env.CURSOR_LIST_ATTEMPTS || 3);

function json(res, status, body) {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify(body));
}

function errorPayload(code, message) {
  return { ok: false, error_code: code, message };
}

function isRetryableError(err) {
  const name = err?.constructor?.name || "";
  const msg = err instanceof Error ? err.message : String(err);
  return (
    name === "NetworkError" ||
    name === "TimeoutError" ||
    /network request failed/i.test(msg) ||
    /fetch failed/i.test(msg) ||
    /ECONNRESET|ETIMEDOUT|ENOTFOUND|EAI_AGAIN/i.test(msg)
  );
}

function classifySdkError(err) {
  const name = err?.constructor?.name || "";
  const msg = err instanceof Error ? err.message : "Cursor SDK error";
  if (name === "AuthenticationError" || /invalid user api key/i.test(msg)) {
    return errorPayload("authentication_failed", "Invalid Cursor API key or authentication failed.");
  }
  if (name === "RateLimitError") {
    return errorPayload("rate_limit", "Cursor rate limit exceeded. Try again later.");
  }
  if (isRetryableError(err)) {
    return errorPayload(
      "network_error",
      "Could not reach the Cursor API from pomlead-cursor-worker. Check Docker outbound internet access and try again.",
    );
  }
  return errorPayload("sdk_error", msg);
}

function normalizeModelList(listed) {
  const items = Array.isArray(listed)
    ? listed
    : Array.isArray(listed?.items)
      ? listed.items
      : Array.isArray(listed?.models)
        ? listed.models
        : [];
  return items
    .map((m) => {
      const id = m?.id || m?.modelId;
      if (!id || typeof id !== "string") return null;
      return {
        id,
        name: m.displayName || m.name || id,
      };
    })
    .filter(Boolean);
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function withRetry(fn, { attempts = LIST_ATTEMPTS, delayMs = 400 } = {}) {
  let last;
  for (let i = 0; i < attempts; i += 1) {
    try {
      return await fn();
    } catch (err) {
      last = err;
      if (!isRetryableError(err) || i === attempts - 1) {
        throw err;
      }
      await sleep(delayMs * (i + 1));
    }
  }
  throw last;
}

async function listModels(apiKey) {
  if (MOCK) {
    return {
      models: [{ id: "auto-smart", name: "Cursor Router (auto-smart)" }],
      source: "mock",
    };
  }
  return withRetry(async () => {
    const { Cursor } = await import("@cursor/sdk");
    const listed = await Cursor.models.list({ apiKey });
    const models = normalizeModelList(listed);
    return { models, source: "live" };
  });
}

async function runComplete(apiKey, modelId, system, user) {
  const sections = [];
  if (system && String(system).trim()) sections.push(String(system).trim());
  if (user && String(user).trim()) sections.push(String(user).trim());
  const prompt = sections.join("\n\n");
  if (!prompt) {
    throw new Error("Prompt is required");
  }
  if (MOCK) {
    return {
      ok: true,
      mock: true,
      text: `Hello, this is a mock LinkedIn outreach message for: ${prompt.slice(0, 80)}`,
    };
  }
  return withRetry(async () => {
    const { Agent } = await import("@cursor/sdk");
    const options = {
      apiKey,
      cloud: { env: { type: "cloud" } },
    };
    if (modelId) {
      options.model = { id: modelId };
    }
    const result = await Agent.prompt(prompt, options);
    const text =
      typeof result?.text === "string"
        ? result.text
        : typeof result?.output === "string"
          ? result.output
          : "";
    if (!String(text).trim()) {
      throw new Error("The Cursor agent returned an empty message");
    }
    return { ok: true, mock: false, text: String(text).trim() };
  }, { attempts: 2 });
}

async function runAgentTest(apiKey, modelId, prompt) {
  if (MOCK) {
    return {
      ok: true,
      mock: true,
      message: `Mock Cursor agent completed for model ${modelId || "default"}.`,
    };
  }
  return withRetry(async () => {
    const { Agent } = await import("@cursor/sdk");
    const testPrompt = prompt || "Reply with exactly: POMLEAD_OK";
    const options = {
      apiKey,
      cloud: { env: { type: "cloud" } },
    };
    if (modelId) {
      options.model = { id: modelId };
    }
    const result = await Agent.prompt(testPrompt, options);
    const text =
      typeof result?.text === "string"
        ? result.text
        : typeof result?.output === "string"
          ? result.output
          : JSON.stringify(result).slice(0, 200);
    return {
      ok: true,
      mock: false,
      message: `Cursor agent test completed. Response preview: ${String(text).slice(0, 120)}`,
    };
  }, { attempts: 2 });
}

const server = http.createServer(async (req, res) => {
  if (req.headers["x-pomlead-internal"] !== "1") {
    return json(res, 403, errorPayload("forbidden", "Forbidden"));
  }

  if (req.method === "GET" && req.url === "/internal/health") {
    return json(res, 200, { ok: true, mock: MOCK });
  }

  if (req.method !== "POST") {
    return json(res, 405, errorPayload("method_not_allowed", "Method not allowed"));
  }

  let body = "";
  req.on("data", (chunk) => {
    body += chunk;
  });
  req.on("end", async () => {
    try {
      const data = JSON.parse(body || "{}");
      const apiKey = data.api_key;
      if (!apiKey && !MOCK) {
        return json(res, 400, errorPayload("missing_api_key", "API key required"));
      }
      if (req.url === "/internal/models") {
        const result = await listModels(apiKey);
        if (!result.models.length && result.source === "live") {
          return json(res, 200, {
            ...result,
            error_code: "empty_catalog",
            message: "Cursor returned no models for this API key.",
          });
        }
        return json(res, 200, result);
      }
      if (req.url === "/internal/test") {
        const result = await runAgentTest(apiKey, data.model_id, data.prompt);
        return json(res, 200, result);
      }
      if (req.url === "/internal/complete") {
        const result = await runComplete(apiKey, data.model_id, data.system, data.user);
        return json(res, 200, result);
      }
      return json(res, 404, errorPayload("not_found", "Not found"));
    } catch (err) {
      const payload = classifySdkError(err);
      let status = 502;
      if (payload.error_code === "authentication_failed") {
        status = 401;
      } else if (payload.error_code === "network_error") {
        status = 503;
      }
      return json(res, status, payload);
    }
  });
});

server.listen(PORT, "0.0.0.0", () => {
  console.log(`pomlead-cursor-worker listening on ${PORT} mock=${MOCK}`);
});
