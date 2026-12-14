import { spawn, spawnSync } from 'node:child_process';
import { setTimeout as delay } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { resolve } from 'node:path';
import assert from 'node:assert/strict';
import { mkdir, writeFile } from 'node:fs/promises';

const root = resolve(fileURLToPath(new URL('..', import.meta.url)));
const chrome = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', [
  '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
  '--disable-background-networking', '--disable-extensions', '--disable-sync',
  '--remote-debugging-port=9223', `--user-data-dir=${resolve(root, '..', '.chrome-test')}`,
  'http://127.0.0.1:5173/'
], { stdio: 'ignore', windowsHide: true });
let socket;
try {
  let target;
  for (let i = 0; i < 60; i++) {
    try { target = (await (await fetch('http://127.0.0.1:9223/json')).json()).find(x => x.type === 'page'); if (target) break; } catch {}
    await delay(200);
  }
  assert.ok(target, 'Chrome DevTools did not start');
  socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = reject; });
  let id = 0; const pending = new Map(), events = [];
  socket.onmessage = event => {
    const data = JSON.parse(event.data);
    if (data.id) { const wait = pending.get(data.id); pending.delete(data.id); data.error ? wait.reject(Error(data.error.message)) : wait.resolve(data.result); }
    else events.push(data);
  };
  const send = (method, params = {}) => new Promise((resolve, reject) => { const key = ++id; pending.set(key, { resolve, reject }); socket.send(JSON.stringify({ id: key, method, params })); });
  const evalJs = async expression => { const result = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true }); if (result.exceptionDetails) throw Error(result.exceptionDetails.text); return result.result.value; };
  await send('Network.enable'); await send('Runtime.enable');
  for (let i = 0; i < 60; i++) { if (await evalJs('document.body?.innerText.includes("Library") && !document.body.innerText.includes("Checking local services")')) break; await delay(250); }
  assert.equal(await evalJs('document.body.innerText.includes("Privacy checks pending")'), true);
  assert.equal(await evalJs('document.body.innerText.includes("Library")'), true);
  const state = await evalJs('({ title:document.title, text:document.body.innerText, local:localStorage.length, session:sessionStorage.length, url:location.href })');
  assert.equal(state.title, 'Learnora AI'); assert.equal(state.local, 0); assert.equal(state.session, 0);
  assert.equal(state.url, 'http://127.0.0.1:5173/');
  assert.ok(!state.text.includes('Checking local services'), 'session did not settle');
  await evalJs('document.activeElement?.blur()');
  await send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
  await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
  assert.equal(await evalJs('document.activeElement?.textContent'), 'Skip to content');
  await send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
  await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
  assert.equal(await evalJs('document.activeElement?.className'), 'privacy');
  const requests = events.filter(x => x.method === 'Network.requestWillBeSent').map(x => x.params.request.url);
  assert.ok(requests.every(x => x.startsWith('http://127.0.0.1:5173/')), `external request: ${requests.find(x => !x.startsWith('http://127.0.0.1:5173/'))}`);
  const api = events.filter(x => x.method === 'Network.responseReceived' && x.params.response.url.includes('/api/v1/'));
  assert.ok(api.length >= 2, 'session/readiness responses not observed');
  assert.ok(api.every(x => Object.entries(x.params.response.headers).some(([key, value]) => key.toLowerCase() === 'cache-control' && value === 'no-store')),
    JSON.stringify(api.map(x => x.params.response.headers)));
  const fixtureDir = resolve(root, '..', '.chrome-test', 'fixtures');
  await mkdir(fixtureDir, { recursive: true });
  const file = resolve(fixtureDir, `m8-${Date.now()}.txt`);
  const marker = 'Synthetic M8 orbit 😀.\n\nSecond paragraph has an exact source.';
  await writeFile(file, marker, 'utf8');
  const oversized = resolve(fixtureDir, 'oversized.txt');
  await writeFile(oversized, Buffer.alloc(5242881, 65));
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Import document").click()');
  const dom = await send('DOM.getDocument');
  const input = await send('DOM.querySelector', { nodeId: dom.root.nodeId, selector: 'input[type=file]' });
  await send('DOM.setFileInputFiles', { nodeId: input.nodeId, files: [oversized] });
  assert.equal(await evalJs('document.body.innerText.includes("no larger than 5 MiB")'), true);
  assert.equal(await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Import").disabled'), true);
  await send('DOM.setFileInputFiles', { nodeId: input.nodeId, files: [file] });
  assert.equal(await evalJs('document.body.innerText.includes("Second paragraph")'), false);
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Import").click()');
  let opened = false;
  for (let i = 0; i < 60; i++) { opened = await evalJs('document.body.innerText.includes("Synthetic M8 orbit")'); if (opened) break; await delay(250); }
  assert.ok(opened, `uploaded TXT did not open: ${await evalJs('document.body.innerText')}`);
  assert.equal(await evalJs('document.body.innerText.includes("Second paragraph has an exact source")'), false);
  for (let i = 0; i < 20; i++) { if (await evalJs('document.activeElement?.id === "reader-heading"')) break; await delay(100); }
  assert.equal(await evalJs('document.activeElement?.id'), 'reader-heading');
  await send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
  await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
  assert.equal(await evalJs('document.activeElement?.textContent'), 'Next');
  await send('Input.dispatchKeyEvent', { type: 'rawKeyDown', key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13 });
  await send('Input.dispatchKeyEvent', { type: 'char', key: 'Enter', code: 'Enter', text: '\r', unmodifiedText: '\r', windowsVirtualKeyCode: 13 });
  await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13 });
  let keyboardOpened = false;
  for (let i = 0; i < 20; i++) { keyboardOpened = await evalJs('document.body.innerText.includes("Second paragraph has an exact source")'); if (keyboardOpened) break; await delay(100); }
  assert.ok(keyboardOpened, 'Enter did not activate Next');
  for (let i = 0; i < 20; i++) { if (await evalJs('document.activeElement?.id === "previous-unit"')) break; await delay(100); }
  assert.equal(await evalJs('document.activeElement?.id'), 'previous-unit');
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Delete document").click()');
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Cancel").click()');
  assert.equal(await evalJs('document.body.innerText.includes("Second paragraph has an exact source")'), true);
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Back to Library").click()');
  const firstName = file.split(/[\\/]/).at(-1);
  await evalJs(`[...document.querySelectorAll('.row button')].find(x=>x.textContent===${JSON.stringify(firstName)}).click()`);
  for (let i = 0; i < 20; i++) { if (await evalJs('document.activeElement?.id === "reader-heading"')) break; await delay(100); }
  assert.equal(await evalJs('document.activeElement?.id'), 'reader-heading');
  await send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
  await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
  assert.equal(await evalJs('document.activeElement?.textContent'), 'Next');
  for (const expected of ['Reader', 'Delete document', 'Back to Library']) {
    await send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9, modifiers: 8 });
    await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9, modifiers: 8 });
    assert.equal(await evalJs('document.activeElement?.textContent'), expected);
  }
  await send('Input.dispatchKeyEvent', { type: 'rawKeyDown', key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13 });
  await send('Input.dispatchKeyEvent', { type: 'char', key: 'Enter', code: 'Enter', text: '\r', unmodifiedText: '\r', windowsVirtualKeyCode: 13 });
  await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13 });
  for (let i = 0; i < 20; i++) { if (await evalJs('document.body.innerText.includes("Library") && !document.body.innerText.includes("Back to Library")')) break; await delay(100); }
  assert.equal(await evalJs('document.body.innerText.includes("Back to Library")'), false);
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Import document").click()');
  const nextDom = await send('DOM.getDocument');
  const nextInput = await send('DOM.querySelector', { nodeId: nextDom.root.nodeId, selector: 'input[type=file]' });
  await send('DOM.setFileInputFiles', { nodeId: nextInput.nodeId, files: [file] });
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Import").click()');
  for (let i = 0; i < 60; i++) { opened = await evalJs('document.body.innerText.includes("Synthetic M8 orbit")'); if (opened) break; await delay(250); }
  assert.ok(opened, 'duplicate-name TXT did not open');
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Back to Library").click()');
  const name = file.split(/[\\/]/).at(-1);
  assert.equal(await evalJs(`[...document.querySelectorAll('.row button')].filter(x=>x.textContent===${JSON.stringify(name)}).length`), 2);
  assert.equal(await evalJs('[...document.querySelectorAll(".row time")].every(x => new Date(x.dateTime).getFullYear() >= 2025 && !x.textContent.includes("1970"))'), true);
  await evalJs(`[...document.querySelectorAll('.row button')].find(x=>x.textContent===${JSON.stringify(name)}).click()`);
  for (let i = 0; i < 20; i++) { if (await evalJs('document.body.innerText.includes("Delete document")')) break; await delay(100); }
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Delete document").click()');
  assert.equal(await evalJs('document.body.innerText.includes("Your original file stays")'), true);
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Delete from Learnora").click()');
  let removed = false;
  for (let i = 0; i < 60; i++) { removed = await evalJs('document.body.innerText.includes("Document removed from Learnora")'); if (removed) break; await delay(250); }
  assert.ok(removed, 'delete did not report completed cleanup');
  assert.equal(await evalJs(`[...document.querySelectorAll('.row button')].filter(x=>x.textContent===${JSON.stringify(name)}).length`), 1);
  await evalJs(`[...document.querySelectorAll('.row button')].find(x=>x.textContent===${JSON.stringify(name)}).click()`);
  for (let i = 0; i < 20; i++) { if (await evalJs('document.body.innerText.includes("Delete document")')) break; await delay(100); }
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Delete document").click()');
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Delete from Learnora").click()');
  for (let i = 0; i < 60; i++) { if (await evalJs(`[...document.querySelectorAll('.row button')].filter(x=>x.textContent===${JSON.stringify(name)}).length===0`)) break; await delay(250); }
  assert.equal(await evalJs(`[...document.querySelectorAll('.row button')].filter(x=>x.textContent===${JSON.stringify(name)}).length`), 0);
  const pdfFile = resolve(fixtureDir, `m8-${Date.now()}.pdf`);
  const py = resolve(root, '..', 'backend', '.venv', 'Scripts', 'python.exe');
  const pdfCode = `from pypdf import PdfWriter\nfrom pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject\nimport sys\nw=PdfWriter()\np=w.add_blank_page(width=612,height=792)\nf=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})\np[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):f})})\ns=DecodedStreamObject();s.set_data(b'BT /F1 12 Tf 30 730 Td (Synthetic PDF source page.) Tj ET');p[NameObject('/Contents')]=w._add_object(s)\nwith open(sys.argv[1],'wb') as out:w.write(out)`;
  const generated = spawnSync(py, ['-B', '-c', pdfCode, pdfFile], { encoding: 'utf8' });
  assert.equal(generated.status, 0, generated.stderr);
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Import document").click()');
  const pdfDom = await send('DOM.getDocument');
  const pdfInput = await send('DOM.querySelector', { nodeId: pdfDom.root.nodeId, selector: 'input[type=file]' });
  await send('DOM.setFileInputFiles', { nodeId: pdfInput.nodeId, files: [pdfFile] });
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Import").click()');
  let pdfOpened = false;
  for (let i = 0; i < 60; i++) { pdfOpened = await evalJs('document.body.innerText.includes("Synthetic PDF source page.")'); if (pdfOpened) break; await delay(250); }
  assert.ok(pdfOpened, 'synthetic PDF did not open');
  assert.equal(await evalJs('document.body.innerText.includes("Page 1 of 1")'), true);
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Delete document").click()');
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Delete from Learnora").click()');
  await delay(1200);
  for (let i = 0; i < 60; i++) { if (await evalJs('document.body.innerText.includes("Document removed from Learnora") && !document.body.innerText.includes("Removing document and linked data")')) break; await delay(250); }
  const invalid = resolve(fixtureDir, 'invalid-utf8.txt');
  await writeFile(invalid, Buffer.from([0xff, 0xfe, 0x00]));
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Import document").click()');
  assert.equal(await evalJs('document.activeElement?.id'), 'file');
  const badDom = await send('DOM.getDocument');
  const badInput = await send('DOM.querySelector', { nodeId: badDom.root.nodeId, selector: 'input[type=file]' });
  await send('DOM.setFileInputFiles', { nodeId: badInput.nodeId, files: [invalid] });
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Import").click()');
  let rejected = false;
  for (let i = 0; i < 60; i++) { rejected = await evalJs('document.body.innerText.includes("Save the text as UTF-8")'); if (rejected) break; await delay(250); }
  assert.ok(rejected, 'invalid UTF-8 feedback missing: ' + await evalJs('document.body.innerText'));
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Import document").click()');
  await send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 });
  await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 });
  assert.equal(await evalJs('!!document.querySelector("[role=dialog]")'), false);
  assert.equal(await evalJs('document.activeElement?.textContent'), 'Import document');
  const transferFile = resolve(fixtureDir, 'transfer-abort.txt');
  await writeFile(transferFile, Buffer.alloc(1048576, 65));
  await send('Network.emulateNetworkConditions', { offline: false, latency: 100, downloadThroughput: 100000, uploadThroughput: 8192 });
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Import document").click()');
  const transferDom = await send('DOM.getDocument');
  const transferInput = await send('DOM.querySelector', { nodeId: transferDom.root.nodeId, selector: 'input[type=file]' });
  await send('DOM.setFileInputFiles', { nodeId: transferInput.nodeId, files: [transferFile] });
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Import").click()');
  let stopping = false;
  for (let i = 0; i < 20; i++) { stopping = await evalJs('!![...document.querySelectorAll("button")].find(x=>x.textContent==="Stop transfer")'); if (stopping) break; await delay(100); }
  assert.ok(stopping, 'transfer stop control unavailable');
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Stop transfer").click()');
  await send('Network.emulateNetworkConditions', { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
  let interrupted = false;
  for (let i = 0; i < 60; i++) { interrupted = await evalJs('document.body.innerText.includes("Transfer interrupted")'); if (interrupted) break; await delay(250); }
  assert.ok(interrupted, 'transfer interruption feedback missing');
  await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Cancel").click()');
  if (process.env.LEARNORA_TEST_DEADLINE === '1') {
    await send('Network.emulateNetworkConditions', { offline: false, latency: 100, downloadThroughput: 100000, uploadThroughput: 8192 });
    await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Import document").click()');
    const slowDom = await send('DOM.getDocument');
    const slowInput = await send('DOM.querySelector', { nodeId: slowDom.root.nodeId, selector: 'input[type=file]' });
    await send('DOM.setFileInputFiles', { nodeId: slowInput.nodeId, files: [transferFile] });
    const started = performance.now();
    await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Import").click()');
    let deadlineResult = '';
    for (let i = 0; i < 360; i++) {
      deadlineResult = await evalJs('document.body.innerText.includes("The operation timed out") ? "timeout" : document.body.innerText.includes("Upload connection interrupted") ? "interrupted" : ""');
      if (deadlineResult) break;
      await delay(250);
    }
    await send('Network.emulateNetworkConditions', { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
    assert.ok(deadlineResult, 'slow browser upload gave no recovery feedback: ' + await evalJs('document.body.innerText'));
    console.log(JSON.stringify({ slowUpload: deadlineResult, elapsedSeconds: Math.round((performance.now() - started) / 1000) }));
    await evalJs('[...document.querySelectorAll("button")].find(x=>x.textContent==="Cancel").click()');
  }
  await send('Emulation.setDeviceMetricsOverride', { width: 320, height: 720, deviceScaleFactor: 1, mobile: false });
  assert.equal(await evalJs('document.documentElement.scrollWidth<=innerWidth'), true);
  await evalJs('document.documentElement.style.fontSize="32px"');
  assert.equal(await evalJs('document.documentElement.scrollWidth<=innerWidth'), true);
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'forced-colors', value: 'active' }] });
  assert.equal(await evalJs('matchMedia("(forced-colors: active)").matches'), true);
  assert.equal(await evalJs('document.documentElement.scrollWidth<=innerWidth'), true);
  const allRequests = events.filter(x => x.method === 'Network.requestWillBeSent').map(x => x.params.request.url);
  assert.ok(allRequests.every(x => x.startsWith('http://127.0.0.1:5173/')));
  assert.ok(allRequests.every(x => !/m8-|Synthetic|\.txt|\.pdf/i.test(x)));
  const allApi = events.filter(x => x.method === 'Network.responseReceived' && x.params.response.url.includes('/api/v1/'));
  assert.ok(allApi.every(x => Object.entries(x.params.response.headers).some(([key, value]) => key.toLowerCase() === 'cache-control' && value === 'no-store')));
  assert.equal(events.filter(x => x.method === 'Runtime.exceptionThrown').length, 0);
  assert.ok(events.filter(x => x.method === 'Runtime.consoleAPICalled').every(x => !/Synthetic M8 orbit|m8-\d+\.txt/.test(JSON.stringify(x.params.args))));
  const finalState = await evalJs('({local:localStorage.length,session:sessionStorage.length,url:location.href,nav:performance.getEntriesByType("navigation")[0]?.duration,heap:performance.memory?.usedJSHeapSize})');
  assert.equal(finalState.local + finalState.session, 0);
  assert.equal(finalState.url, 'http://127.0.0.1:5173/');
  await send('Accessibility.enable');
  const ax = (await send('Accessibility.getFullAXTree')).nodes;
  assert.ok(ax.some(x => x.role?.value === 'heading' && x.name?.value === 'Library'));
  assert.ok(ax.some(x => x.role?.value === 'button' && x.name?.value === 'Import document'));
  assert.ok(ax.some(x => x.role?.value === 'status'), JSON.stringify(ax.filter(x => x.role?.value === 'status')));
  assert.ok(ax.some(x => x.role?.value === 'StaticText' && x.name?.value?.includes('Privacy checks pending')));
  console.log(JSON.stringify({ browser: 'Chrome headless', library: true, requests: allRequests.length, apiResponses: allApi.length, storage: finalState.local + finalState.session, url: finalState.url, navigationMs: Math.round(finalState.nav), heapMiB: Math.round(finalState.heap / 1048576) }));
} finally { socket?.close(); chrome.kill(); }
