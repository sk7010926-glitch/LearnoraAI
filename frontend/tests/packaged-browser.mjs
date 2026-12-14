import { spawn } from 'node:child_process';
import { setTimeout as delay } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { resolve } from 'node:path';
import assert from 'node:assert/strict';

const root = resolve(fileURLToPath(new URL('..', import.meta.url)));
const chrome = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', [
  '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
  '--disable-background-networking', '--disable-extensions', '--disable-sync',
  '--remote-debugging-port=9225', `--user-data-dir=${resolve(root, '..', '.chrome-test', 'packaged')}`,
  'about:blank',
], { stdio: 'ignore', windowsHide: true });
let socket;
try {
  let target;
  for (let i = 0; i < 60; i++) {
    try { target = (await (await fetch('http://127.0.0.1:9225/json')).json()).find(item => item.type === 'page'); if (target) break; } catch {}
    await delay(200);
  }
  assert.ok(target, 'Chrome DevTools did not start');
  socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((yes, no) => { socket.onopen = yes; socket.onerror = no; });
  let id = 0; const pending = new Map(), events = [];
  const send = (method, params = {}) => new Promise((yes, no) => { const key = ++id; pending.set(key, { yes, no }); socket.send(JSON.stringify({ id: key, method, params })); });
  socket.onmessage = event => { const data = JSON.parse(event.data); if (data.id) { const wait = pending.get(data.id); pending.delete(data.id); data.error ? wait.no(Error(data.error.message)) : wait.yes(data.result); } else events.push(data); };
  const evaluate = async expression => { const result = await send('Runtime.evaluate', { expression, returnByValue: true }); if (result.exceptionDetails) throw Error(result.exceptionDetails.text); return result.result.value; };
  await send('Network.enable'); await send('Runtime.enable'); await send('Page.enable');
  await send('Page.navigate', { url: 'http://127.0.0.1:8000/' });
  for (let i = 0; i < 60; i++) { if (await evaluate('document.body?.innerText.includes("Library") && !document.body.innerText.includes("Checking local services")')) break; await delay(250); }
  assert.equal(await evaluate('document.body.innerText.includes("Privacy checks pending. Use synthetic documents only.")'), true);
  assert.equal(await evaluate('document.body.innerText.includes("Library")'), true);
  assert.equal(await evaluate('localStorage.length + sessionStorage.length'), 0);
  const requests = events.filter(item => item.method === 'Network.requestWillBeSent').map(item => item.params.request.url);
  assert.ok(requests.every(url => url.startsWith('http://127.0.0.1:8000/')));
  assert.ok(requests.some(url => url.includes('/assets/')));
  assert.ok(requests.some(url => url.includes('/api/v1/session')));
  assert.ok(requests.some(url => url.includes('/api/v1/readiness')));
  const responses = events.filter(item => item.method === 'Network.responseReceived').map(item => item.params.response);
  assert.ok(responses.filter(item => item.url.includes('/api/v1/')).every(item => Object.entries(item.headers).some(([key, value]) => key.toLowerCase() === 'cache-control' && value === 'no-store')));
  assert.ok(responses.some(item => Object.entries(item.headers).some(([key, value]) => key.toLowerCase() === 'content-security-policy' && String(value).includes("connect-src 'self'"))));
  console.log(JSON.stringify({ browser: 'Chrome headless', packaged: true, requests: requests.length, api: responses.filter(item => item.url.includes('/api/v1/')).length, storage: 0 }));
} finally { socket?.close(); chrome.kill(); }
