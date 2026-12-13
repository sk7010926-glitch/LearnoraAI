const base = '/api/v1';
let token = null;
let launchId = null;

export class ApiError extends Error {
  constructor(code, message, status) { super(message); this.code = code; this.status = status; }
}
export function clearSession() { token = null; launchId = null; }
export function currentLaunch() { return launchId; }
async function parse(response) {
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(body.error?.code || 'unavailable', body.error?.message || 'Local service unavailable. Check the service and retry.', response.status);
  return body;
}
export async function bootstrap() {
  clearSession();
  const body = await parse(await fetch(base + '/session', { method: 'POST', headers: { 'X-Learnora-Bootstrap': '1' }, cache: 'no-store' }));
  token = body.token; launchId = body.launchId;
}
export async function request(path, options = {}) {
  if (!token) throw new ApiError('unauthorized', 'Start a new local session.', 401);
  const response = await fetch(base + path, { ...options, cache: 'no-store', credentials: 'same-origin',
    headers: { Authorization: `Bearer ${token}`, ...options.headers } });
  return { body: await parse(response), etag: response.headers.get('ETag') };
}
export function upload(file, onProgress, signal) {
  if (!token) return Promise.reject(new ApiError('unauthorized', 'Start a new local session.', 401));
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', base + '/documents');
    xhr.setRequestHeader('Authorization', `Bearer ${token}`);
    xhr.responseType = 'json';
    xhr.upload.onprogress = event => onProgress(event.loaded, event.total || file.size, event.lengthComputable);
    xhr.onerror = () => reject(new ApiError('unavailable', 'Upload connection interrupted. Refresh the library before retrying.', 0));
    xhr.onabort = () => reject(new ApiError('interrupted', 'Transfer interrupted. Refresh the library before retrying; server processing may continue.', 0));
    xhr.onload = () => {
      const body = xhr.response || {};
      if (xhr.status < 200 || xhr.status >= 300) reject(new ApiError(body.error?.code || 'unavailable', body.error?.message || 'Upload failed.', xhr.status));
      else resolve(body);
    };
    signal?.addEventListener('abort', () => xhr.abort(), { once: true });
    const form = new FormData(); form.append('file', file, file.name); xhr.send(form);
  });
}
