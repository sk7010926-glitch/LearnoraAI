import { spawn } from 'node:child_process';
import { setTimeout as delay } from 'node:timers/promises';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';

const root = resolve(fileURLToPath(new URL('../..', import.meta.url)));
const chrome = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', [
  '--headless=new', '--disable-gpu', '--no-first-run', '--disable-background-networking',
  '--disable-extensions', '--disable-sync', '--remote-debugging-port=9226',
  `--user-data-dir=${resolve(root, '.chrome-test', 'm11-live')}`, 'about:blank',
], { stdio: 'ignore', windowsHide: true });
let socket;
try {
  let target;
  for (let i = 0; i < 80; i++) {
    try { target = (await (await fetch('http://127.0.0.1:9226/json')).json()).find(item => item.type === 'page'); if (target) break; } catch {}
    await delay(200);
  }
  assert.ok(target, 'Chrome did not start');
  socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((yes, no) => { socket.onopen = yes; socket.onerror = no; });
  let id = 0; const pending = new Map(); const requests = [];
  socket.onmessage = event => {
    const data = JSON.parse(event.data);
    if (data.id) { const wait = pending.get(data.id); pending.delete(data.id); data.error ? wait.no(Error(data.error.message)) : wait.yes(data.result); }
    else if (data.method === 'Network.requestWillBeSent') requests.push(data.params.request.url);
  };
  const send = (method, params = {}) => new Promise((yes, no) => { const key = ++id; pending.set(key, { yes, no }); socket.send(JSON.stringify({ id: key, method, params })); });
  const evaluate = async expression => { const result = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true }); if (result.exceptionDetails) throw Error(result.exceptionDetails.text); return result.result.value; };
  const until = async (expression, seconds = 35) => { for (let i = 0; i < seconds * 4; i++) { if (await evaluate(expression)) return; await delay(250); } throw Error(`Timed out: ${expression}; ${await evaluate('document.body.innerText')}`); };
  const click = expression => evaluate(`(() => { const el = ${expression}; if (!el) return false; el.click(); return true; })()`);
  const button = label => `[...document.querySelectorAll('button')].find(x => x.textContent.trim() === ${JSON.stringify(label)})`;
  await send('Network.enable'); await send('Runtime.enable'); await send('Page.enable');
  await send('Page.navigate', { url: 'http://127.0.0.1:8000/' });
  await until('document.body?.innerText.includes("Library") && !document.body.innerText.includes("Checking local services")');
  await send('Emulation.setDeviceMetricsOverride', { width: 320, height: 700, deviceScaleFactor: 1, mobile: true });
  assert.equal(await evaluate('document.documentElement.scrollWidth <= window.innerWidth'), true);
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'forced-colors', value: 'active' }] });
  assert.equal(await evaluate('matchMedia("(forced-colors: active)").matches'), true);
  await send('Emulation.setEmulatedMedia', { features: [] });
  await send('Emulation.clearDeviceMetricsOverride');
  assert.ok(await click(button('Import document')));
  await until('!!document.querySelector("#file")');
  assert.equal(await evaluate(`(() => { const file = new File(['M11 synthetic river survey meets on Friday in Blue Hall.\\n\\nThe guide is Mira Vale.'], 'm11-browser.txt', {type:'text/plain'}); const data = new DataTransfer(); data.items.add(file); const input = document.querySelector('#file'); input.files = data.files; input.dispatchEvent(new Event('change', {bubbles:true})); return input.files[0].name; })()`), 'm11-browser.txt');
  assert.ok(await click(button('Import')));
  await until('document.body.innerText.includes("m11-browser.txt") && !!document.querySelector("#reader-heading")', 45);
  assert.equal(await evaluate('document.querySelector(".reader-panel")?.innerText.includes("M11 synthetic river survey")'), true);
  assert.ok(await click(button('Generate summary')));
  await until('!!document.querySelector(".study-result .extracts button")', 45);
  assert.ok(await click('document.querySelector(".study-result .extracts button")'));
  await until('!!document.querySelector("#cited-passage")');
  assert.equal(await evaluate('document.activeElement.id'), 'cited-passage');
  assert.ok(await click('[...document.querySelectorAll("button")].find(x => x.textContent.startsWith("Return to point"))'));
  await until('document.activeElement.id.startsWith("citation-")');
  assert.ok(await click('document.querySelector("#ask-tab")'));
  assert.equal(await evaluate(`(() => { const q = document.querySelector('#study-question'); const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set; setter.call(q, 'Who is the guide?'); q.dispatchEvent(new Event('input', {bubbles:true})); return q.value; })()`), 'Who is the guide?');
  assert.ok(await click(button('Ask document')));
  await until('document.body.innerText.includes("Evidence from this document")', 45);
  assert.equal(await evaluate('document.querySelector(".study-result")?.innerText.includes("Mira Vale")'), true);
  assert.ok(await click(button('Delete document')));
  await until('!!document.querySelector("[role=alertdialog]")');
  assert.ok(await click(button('Delete from Learnora')));
  await until('document.body.innerText.includes("Document removed from Learnora")', 45);
  assert.equal(await evaluate('localStorage.length + sessionStorage.length'), 0);
  assert.ok(requests.every(url => url.startsWith('http://127.0.0.1:8000/')));
  console.log(JSON.stringify({ live_model: true, imported: true, reader: true, summary: true, citation_navigation: true, question: true, deleted: true, browser_storage: 0, requests: requests.length }));
} finally { socket?.close(); chrome.kill(); }
