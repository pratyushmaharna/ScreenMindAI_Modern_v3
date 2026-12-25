const OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions";
const BYTEZ_URL = "https://api.bytez.com/models/v2/openai/v1/chat/completions";

const OPENROUTER_KEY_BINDINGS = [
  "SCREEN-MIND-AI-1",
  "SCREENMIND_AI_3",
];
const UPSTREAM_TIMEOUT_MS = 8000;

function parseJsonBody(rawBody) {
  try {
    return JSON.parse(rawBody);
  } catch {
    return null;
  }
}

function hasImageInput(messages) {
  return Array.isArray(messages) && messages.some((message) =>
    Array.isArray(message?.content) && message.content.some((part) =>
      part?.type === "image_url" || part?.type === "input_image",
    ),
  );
}

async function callOnce(url, headers, bodyText, providerName, failures, state) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), UPSTREAM_TIMEOUT_MS);
  let response;
  try {
    response = await fetch(url, {
      method: "POST",
      headers,
      body: bodyText,
      signal: controller.signal,
    });
  } catch (error) {
    failures.push({
      provider: providerName,
      error: `Network error: ${String(error)}`,
    });
    return null;
  } finally {
    clearTimeout(timer);
  }

  if (response.ok) return response;

  let errorBody = "Provider returned an unreadable error response";
  try {
    errorBody = await response.text();
  } catch (error) {
    errorBody = `Could not read provider response: ${String(error)}`;
  }
  if (response.status === 429) state.rateLimited = true;
  failures.push({
    provider: providerName,
    status: response.status,
    error: errorBody.slice(0, 800),
  });
  return null;
}

export default {
  async fetch(request, env) {
    if (request.method === "GET") {
      return new Response("v3 live");
    }

    if (request.method !== "POST") {
      return new Response("Method not allowed", { status: 405 });
    }

    const rawBody = await request.text();
    const parsed = parseJsonBody(rawBody);
    const preferredProvider =
      (parsed?.provider || request.headers.get("X-Provider") || "").toLowerCase();

    const orKeys = [
      ...new Set(OPENROUTER_KEY_BINDINGS.map((name) => env[name]).filter(Boolean)),
    ];
    const bytezKey = env.BYTEZ_API_KEY;

    if (orKeys.length === 0 && !bytezKey) {
      return Response.json(
        { error: "No OpenRouter or Bytez API keys configured" },
        { status: 500 },
      );
    }

    const failures = [];
    const state = { rateLimited: false };
    const visionRequest = hasImageInput(parsed?.messages);

    const bytezPayload = parsed
      ? JSON.stringify({
          model: visionRequest
            ? env.BYTEZ_VISION_MODEL || "Qwen/Qwen2.5-VL-7B-Instruct"
            : env.BYTEZ_MODEL || "Qwen/Qwen3-4B",
          messages: parsed.messages,
          ...(parsed.temperature !== undefined ? { temperature: parsed.temperature } : {}),
          ...(parsed.max_tokens !== undefined ? { max_tokens: parsed.max_tokens } : {}),
        })
      : rawBody;

    const runBytez = async () => {
      if (!bytezKey) return null;
      return callOnce(
        BYTEZ_URL,
        {
          Authorization: bytezKey,
          "Content-Type": "application/json",
        },
        bytezPayload,
        "bytez",
        failures,
        state,
      );
    };

    const runOpenRouter = async () => {
      for (const key of orKeys) {
        const res = await callOnce(
          OPENROUTER_URL,
          {
            Authorization: `Bearer ${key}`,
            "Content-Type": "application/json",
          },
          rawBody,
          "openrouter",
          failures,
          state,
        );
        if (res) return res;
      }
      return null;
    };

    const providers =
      preferredProvider === "bytez"
        ? [runBytez, runOpenRouter]
        : [runOpenRouter, runBytez];

    for (const runProvider of providers) {
      const response = await runProvider();
      if (response) {
        return response;
      }
    }

    return Response.json(
      { error: "All OpenRouter and Bytez attempts failed", details: failures },
      { status: state.rateLimited ? 429 : 502 },
    );
  },
};
