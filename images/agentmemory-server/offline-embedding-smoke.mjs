import assert from "node:assert/strict";
import { readFile, readdir } from "node:fs/promises";

const dist = new URL("./node_modules/@agentmemory/agentmemory/dist/", import.meta.url);
const bundles = (await readdir(dist)).filter((file) => file.endsWith(".mjs"));
let guardedBundles = 0;
for (const file of bundles) {
  const contents = await readFile(new URL(file, dist), "utf8");
  assert.ok(!contents.includes('\n\t\tfireVoid("mem::graph-extract", { sessionId: data.sessionId });'), `unguarded graph extraction in ${file}`);
  if (contents.includes('if (isGraphExtractionEnabled()) fireVoid("mem::graph-extract", { sessionId: data.sessionId });')) guardedBundles++;
}
assert.equal(guardedBundles, 2, "both session-stop bundles must gate graph extraction");
console.log("AgentMemory graph extraction bundle gate OK (2 bundles)");

import { env, pipeline } from "@huggingface/transformers";

const modelId = "Xenova/all-MiniLM-L6-v2";
const expectedDimension = 384;

if (env.allowRemoteModels !== false) {
  throw new Error("Transformers.js remote model loading is not disabled");
}

const extractor = await pipeline("feature-extraction", modelId, { dtype: "q8" });
const output = await extractor(["air-gapped AgentMemory local embedding test"], {
  pooling: "mean",
  normalize: true,
});
const vectors = output.tolist();

if (vectors.length !== 1 || vectors[0].length !== expectedDimension) {
  throw new Error(
    `Unexpected embedding shape: ${JSON.stringify(output.dims)}; expected [1, ${expectedDimension}]`,
  );
}

console.log(
  `offline local embedding OK: model=${modelId} dimensions=${vectors[0].length} remote_models=${env.allowRemoteModels}`,
);
