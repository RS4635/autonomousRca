import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import ts from "typescript";

const source = await readFile(new URL("../src/api.ts", import.meta.url), "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText;
const api = await import(`data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`);

function jsonResponse(value, status = 200) {
  return new Response(JSON.stringify(value), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

test("list requests use the configured API origin and bearer token", async () => {
  const originalFetch = globalThis.fetch;
  let receivedUrl;
  let receivedInit;
  globalThis.fetch = async (url, init) => {
    receivedUrl = String(url);
    receivedInit = init;
    return jsonResponse([]);
  };
  try {
    await api.listAlerts("http://localhost:8000/", "read-secret");
    assert.equal(receivedUrl, "http://localhost:8000/api/v1/alerts?limit=100&offset=0");
    assert.equal(receivedInit.headers.Authorization, "Bearer read-secret");
    assert.equal(receivedInit.headers.Accept, "application/json");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("investigation creation sends only the bounded API request", async () => {
  const originalFetch = globalThis.fetch;
  let receivedUrl;
  let receivedInit;
  globalThis.fetch = async (url, init) => {
    receivedUrl = String(url);
    receivedInit = init;
    return jsonResponse({ id: "investigation-1" }, 202);
  };
  try {
    await api.createInvestigation("http://localhost:8000", "operator-secret", "alert/1");
    assert.equal(receivedUrl, "http://localhost:8000/api/v1/investigations");
    assert.equal(receivedInit.method, "POST");
    assert.deepEqual(JSON.parse(receivedInit.body), {
      alert_id: "alert/1",
      time_window_seconds: 3600,
      max_tool_calls: 10,
    });
    assert.equal(receivedInit.headers.Authorization, "Bearer operator-secret");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("investigation detail helpers address the matching API routes", async () => {
  const originalFetch = globalThis.fetch;
  const requested = [];
  globalThis.fetch = async (url) => {
    requested.push(String(url));
    return jsonResponse([]);
  };
  try {
    await api.getInvestigation("http://localhost:8000", "read-secret", "id 1");
    await api.getEvidence("http://localhost:8000", "read-secret", "id 1");
    await api.getReport("http://localhost:8000", "read-secret", "id 1");
    assert.deepEqual(requested, [
      "http://localhost:8000/api/v1/investigations/id%201",
      "http://localhost:8000/api/v1/investigations/id%201/evidence",
      "http://localhost:8000/api/v1/investigations/id%201/report",
    ]);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("API errors preserve the HTTP status and safe response detail", async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => jsonResponse({ detail: "Insufficient API role" }, 403);
  try {
    await assert.rejects(
      api.listInvestigations("http://localhost:8000", "read-secret"),
      (error) => error instanceof api.ApiError && error.status === 403 && error.message === "Insufficient API role",
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("bearer tokens are not sent to non-loopback HTTP API URLs", async () => {
  const originalFetch = globalThis.fetch;
  let called = false;
  globalThis.fetch = async () => {
    called = true;
    return jsonResponse([]);
  };
  try {
    await assert.rejects(
      api.listAlerts("http://api.example.test", "read-secret"),
      (error) => error instanceof api.ApiError && error.status === 0,
    );
    assert.equal(called, false);
  } finally {
    globalThis.fetch = originalFetch;
  }
});
