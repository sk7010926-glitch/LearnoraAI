import { spawn } from 'node:child_process';
import { setTimeout as delay } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { resolve } from 'node:path';
import { mkdir, writeFile } from 'node:fs/promises';
import assert from 'node:assert/strict';

const root = resolve(fileURLToPath(new URL('..', import.meta.url)));
const profile = resolve(root, '..', '.chrome-test', 'study');
const chrome = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', [
  '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
  '--disable-background-networking', '--disable-extensions', '--disable-sync',
  '--remote-debugging-port=9224', `--user-data-dir=${profile}`, 'about:blank',
], { stdio: 'ignore', windowsHide: true });
let socket;
try {
  let target;
  for (let i = 0; i < 60; i++) {
    try { target = (await (await fetch('http://127.0.0.1:9224/json')).json()).find(item => item.type === 'page'); if (target) break; } catch {}
    await delay(200);
  }
  assert.ok(target, 'Chrome DevTools did not start');
  socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((yes, no) => { socket.onopen = yes; socket.onerror = no; });
  let id = 0, launchId, studyKind, documentId, mode = 'normal', fakeResult, cancelled = false;
  const pending = new Map(), events = [];
  const send = (method, params = {}) => new Promise((yes, no) => { const key = ++id; pending.set(key, { yes, no }); socket.send(JSON.stringify({ id: key, method, params })); });
  const reply = (requestId, value, status = 200) => send('Fetch.fulfillRequest', { requestId, responseCode: status,
    responseHeaders: [{ name: 'Content-Type', value: 'application/json' }, { name: 'Cache-Control', value: 'no-store' }],
    body: Buffer.from(JSON.stringify(value)).toString('base64') });
  const first = 'Synthetic M9 orbit 😀.';
  const span = { ordinal: 1, startCp: 0, endCp: Array.from(first).length };
  const coverage = { partial: true, reviewed: [span], omitted: [{ ordinal: 2, startCp: span.endCp + 2, endCp: span.endCp + 32 }], unreadable: [] };
  socket.onmessage = event => {
    const data = JSON.parse(event.data);
    if (data.id) { const waiter = pending.get(data.id); pending.delete(data.id); data.error ? waiter.no(Error(data.error.message)) : waiter.yes(data.result); return; }
    events.push(data);
    if (data.method !== 'Fetch.requestPaused') return;
    const { requestId, request } = data.params;
    if (request.url.endsWith('/api/v1/readiness')) { reply(requestId, { storage: 'ready', inference: 'ready' }).catch(() => {}); return; }
    const match = request.url.match(/\/api\/v1\/documents\/([^/]+)\/(summaries|questions)$/);
    if (match) {
      documentId = match[1]; studyKind = match[2];
      const supported = studyKind === 'summaries';
      fakeResult = { outcome: supported ? 'supported' : 'uncertain', points: supported ? [{ documentId, version: 1, range: span, excerpt: first }] : [], coverage, aiWarning: true, ...(supported ? {} : { reason: 'missing_evidence' }) };
      cancelled = false;
      reply(requestId, { id: `synthetic-${studyKind}`, launchId, kind: supported ? 'summary' : 'question', documentId, version: 1, state: supported ? 'running' : 'succeeded', stage: supported ? 'selecting' : 'committing', completed: 1, cancellable: supported, warnings: [], ...(supported ? {} : { result: fakeResult }) }, 202).catch(() => {});
      return;
    }
    if (request.url.includes('/api/v1/operations/synthetic-')) {
      const cancelling = request.url.endsWith('/cancel');
      if (cancelling) cancelled = true;
      const state = cancelled ? 'cancelled' : mode === 'stale' ? 'running' : 'succeeded';
      reply(requestId, { id: 'synthetic-summaries', launchId, kind: 'summary', documentId, version: 1, state, stage: state === 'running' ? 'selecting' : 'committing', completed: 1, cancellable: state === 'running', warnings: [], ...(state === 'succeeded' ? { result: fakeResult } : {}) }, cancelling ? 200 : 200).catch(() => {});
      return;
    }
    send('Fetch.continueRequest', { requestId }).catch(() => {});
  };
  const evalJs = async expression => { const result = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true }); if (result.exceptionDetails) throw Error(result.exceptionDetails.text); return result.result.value; };
  const until = async expression => { for (let i = 0; i < 80; i++) { if (await evalJs(expression)) return; await delay(250); } throw Error(`Timed out: ${expression}; UI: ${await evalJs('document.body.innerText')}`); };
  await send('Network.enable'); await send('Runtime.enable'); await send('Page.enable');
  await send('Fetch.enable', { patterns: [{ urlPattern: '*api/v1/readiness', requestStage: 'Request' }] });
  await send('Page.navigate', { url: 'http://127.0.0.1:5173/' });
  await until('document.body?.innerText.includes("Library")');
  const sessionEvent = events.find(item => item.method === 'Network.responseReceived' && item.params.response.url.endsWith('/api/v1/session'));
  assert.ok(sessionEvent, 'real session response missing');
  launchId = JSON.parse((await send('Network.getResponseBody', { requestId: sessionEvent.params.requestId })).body).launchId;
  const fixtureDir = resolve(profile, 'fixtures'); await mkdir(fixtureDir, { recursive: true });
  const fixture = resolve(fixtureDir, 'synthetic-m9.txt');
  await writeFile(fixture, `${first}\n\nSecond paragraph has evidence.`, 'utf8');
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Import document").click()');
  const dom = await send('DOM.getDocument');
  const input = await send('DOM.querySelector', { nodeId: dom.root.nodeId, selector: 'input[type=file]' });
  await send('DOM.setFileInputFiles', { nodeId: input.nodeId, files: [fixture] });
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Import").click()');
  await until('document.querySelector("#reader-heading") && document.querySelector(".source")?.textContent.includes("Synthetic M9 orbit")');
  await send('Fetch.enable', { patterns: [
    { urlPattern: '*api/v1/documents/*/summaries', requestStage: 'Request' },
    { urlPattern: '*api/v1/documents/*/questions', requestStage: 'Request' },
    { urlPattern: '*api/v1/operations/synthetic-*', requestStage: 'Request' },
  ] });
  await evalJs('document.querySelector("#summary-tab").click()');
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Generate summary").click()');
  await until('document.querySelector(".study-progress")?.textContent.includes("selecting")');
  await until('document.body.innerText.includes("Partial coverage") && document.body.innerText.includes("View paragraph 1")');
  assert.equal(studyKind, 'summaries');
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="View paragraph 1").click()');
  await until('document.activeElement?.id === "cited-passage"');
  assert.equal(await evalJs('document.querySelector("#cited-passage")?.textContent'), first);
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Return to point 1").click()');
  await until('document.activeElement?.id === "citation-0"');
  await evalJs('document.querySelector("#ask-tab").click()');
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Ask document").click()');
  assert.equal(await evalJs('document.body.innerText.includes("Enter a question about this document")'), true);
  await evalJs('HTMLTextAreaElement.prototype.__lookupSetter__("value").call(document.querySelector("#study-question"), "What is missing?"); document.querySelector("#study-question").dispatchEvent(new Event("input", { bubbles: true }))');
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Ask document").click()');
  await until('document.body.innerText.includes("Uncertain result")');
  assert.equal(studyKind, 'questions');
  assert.equal(await evalJs('document.body.innerText.includes("couldn\'t establish this")'), true);
  mode = 'stale';
  await evalJs('document.querySelector("#summary-tab").click()');
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Generate summary").click()');
  await until('document.querySelector(".study-progress")?.textContent.includes("selecting")');
  await evalJs('document.querySelector("#ask-tab").click()');
  await evalJs('document.querySelector("#summary-tab").click()');
  await delay(1200);
  assert.equal(await evalJs('document.body.innerText.includes("Source extracts")'), false);
  assert.equal(cancelled, true, 'superseded study request was not cancelled');
  await send('Emulation.setDeviceMetricsOverride', { width: 320, height: 720, deviceScaleFactor: 1, mobile: false });
  assert.equal(await evalJs('document.documentElement.scrollWidth <= window.innerWidth'), true);
  await evalJs('document.documentElement.style.fontSize = "32px"');
  assert.equal(await evalJs('document.documentElement.scrollWidth <= window.innerWidth'), true);
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'forced-colors', value: 'active' }] });
  assert.equal(await evalJs('document.documentElement.scrollWidth <= window.innerWidth'), true);
  await evalJs('document.querySelector("#summary-tab").focus()');
  await send('Input.dispatchKeyEvent', { type: 'rawKeyDown', key: 'ArrowRight', code: 'ArrowRight', windowsVirtualKeyCode: 39 });
  await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'ArrowRight', code: 'ArrowRight', windowsVirtualKeyCode: 39 });
  assert.equal(await evalJs('document.querySelector("#ask-tab").getAttribute("aria-selected")'), 'true');
  const requests = events.filter(item => item.method === 'Network.requestWillBeSent').map(item => item.params.request.url);
  assert.ok(requests.every(url => url.startsWith('http://127.0.0.1:5173/')));
  assert.equal(await evalJs('localStorage.length + sessionStorage.length'), 0);
  console.log(JSON.stringify({ browser: 'Chrome headless', summary: true, citation: true, uncertainty: true, width: 320, requests: requests.length }));
} finally { socket?.close(); chrome.kill(); }
