import assert from "node:assert/strict";
import fs from "node:fs";

const source = fs.readFileSync(new URL("../worker.js", import.meta.url), "utf8");
const worker = (await import(`data:text/javascript;base64,${Buffer.from(source).toString("base64")}`)).default;

const attempts = [];
globalThis.fetch = async (url, init) => {
  const authorization = new Headers(init.headers).get("Authorization");
  const body = JSON.parse(init.body);
  attempts.push({ url: String(url), authorization, model: body.model });
  if (String(url).includes("api.bytez.com") && authorization === "bytez-test-key") {
    return Response.json({ choices: [{ message: { content: "Bytez fallback succeeded" } }] });
  }
  const status = authorization === "Bearer test-key-1" ? 400 : 401;
  return Response.json({ error: "key or provider rejected request" }, { status });
};

const env = {
  "SCREEN-MIND-AI-1": "test-key-1",
  SCREENMIND_AI_3: "test-key-2",
  BYTEZ_API_KEY: "bytez-test-key",
};
const response = await worker.fetch(
  new Request("https://local.test", {
    method: "POST",
    body: JSON.stringify({ model: "test-model", messages: [] }),
  }),
  env,
);

assert.equal(response.status, 200);
assert.equal((await response.json()).choices[0].message.content, "Bytez fallback succeeded");
assert.deepEqual(attempts.map(({ authorization }) => authorization), [
  "Bearer test-key-1",
  "Bearer test-key-2",
  "bytez-test-key",
]);
assert.ok(attempts[0].url.includes("openrouter.ai"));
assert.ok(attempts[1].url.includes("openrouter.ai"));
assert.ok(attempts[2].url.includes("api.bytez.com"));
assert.equal(attempts[2].model, "Qwen/Qwen3-4B");

attempts.length = 0;
const visionResponse = await worker.fetch(
  new Request("https://local.test", {
    method: "POST",
    body: JSON.stringify({
      model: "nvidia/nemotron-3.5-super-vl:free",
      messages: [{
        role: "user",
        content: [
          { type: "text", text: "Describe this screenshot." },
          { type: "image_url", image_url: { url: "data:image/jpeg;base64,AA==" } },
        ],
      }],
    }),
  }),
  env,
);
assert.equal(visionResponse.status, 200);
assert.equal(attempts[2].model, "Qwen/Qwen2.5-VL-7B-Instruct");
console.log("Worker rotation passed: two OpenRouter keys failed, then Bytez succeeded.");
