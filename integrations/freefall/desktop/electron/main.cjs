'use strict';
const { app, BrowserWindow, ipcMain, session } = require('electron');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const readline = require('node:readline');
const { pathToFileURL } = require('node:url');
const createAICursor = require('./cursor.cjs');
const methods = new Set(['state', 'new_chat', 'scan', 'advise', 'download_model', 'select_model', 'send', 'answer', 'stop', 'capture', 'resume', 'mode', 'quality']);
app.setName('Oxytocin');
app.setAppUserModelId('site.rnxl.oxytocin');
if (process.env.OXYTOCIN_USER_DATA && path.isAbsolute(process.env.OXYTOCIN_USER_DATA)) app.setPath('userData', process.env.OXYTOCIN_USER_DATA);
const single = app.requestSingleInstanceLock();
if (!single) app.quit();
let window;
let backend;
let backendReady;
let nextId = 0;
let quitting = false;
let aiCursor;
let controlMode = 'drive';
let yielded = false;
const pending = new Map();
const ui = path.join(__dirname, 'ui', 'index.html');
const uiUrl = pathToFileURL(ui).href;
function push(event, data) {
  if (data?.mode) controlMode = data.mode;
  if (event === 'cursor') aiCursor?.update(data);
  if (event === 'error') aiCursor?.update({ active: false, immediate: true });
  if (window && !window.isDestroyed()) {
    if (event === 'question' || (event === 'error' && yielded)) { window.restore(); window.show(); window.focus(); }
    if (event === 'state' && !data.busy && yielded) window.flashFrame(true);
  }
  if (window && !window.isDestroyed()) window.webContents.send('oxytocin:event', { event, data });
}
function startBackend() {
  const runtimeFile = path.join(__dirname, 'runtime.json');
  const descriptor = JSON.parse(fs.readFileSync(runtimeFile, 'utf8'));
  const resolve = key => path.resolve(__dirname, descriptor[key]);
  const source = resolve('hermes_source');
  const home = path.join(app.getPath('userData'), 'profile');
  fs.mkdirSync(home, { recursive: true });
  const env = { ...process.env, HERMES_HOME: home, HERMES_RUNTIME_DIR: path.join(home, 'tools'),
    HERMES_INSTALL_STATE_DIR: path.join(home, 'runtime-state'),
    PYTHONPATH: [source, resolve('hermes_dependencies')].join(path.delimiter), PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8',
    OXYTOCIN_RUNTIME_FILE: runtimeFile, OXYTOCIN_APP_ROOT: __dirname,
    OXYTOCIN_CURSOR_HWND: aiCursor.handle(), OXYTOCIN_CURSOR_PID: String(process.pid) };
  delete env.PYTHONHOME; delete env.VIRTUAL_ENV; delete env.__HERMES_ACTIVATED; delete env.ELECTRON_RUN_AS_NODE;
  const logPath = path.join(app.getPath('userData'), 'backend.log');
  const log = fs.createWriteStream(logPath, { flags: 'a' });
  backendReady = new Promise((resolveReady, rejectReady) => {
    const timer = setTimeout(() => rejectReady(new Error('Hermes startup timed out. See backend.log in the app data folder.')), 60000);
    backend = spawn(resolve('python'), ['-u', path.join(__dirname, 'launch.py')], { cwd: source, env, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'] });
    backend.stderr.pipe(log);
    readline.createInterface({ input: backend.stdout, crlfDelay: Infinity }).on('line', line => {
      let packet; try { packet = JSON.parse(line); } catch { log.write(line + '\n'); return; }
      if (packet.event === 'ready') { clearTimeout(timer); resolveReady(packet.data); }
      if (packet.event === 'response') {
        const task = pending.get(packet.data.id);
        if (task) { clearTimeout(task.timer); pending.delete(packet.data.id); if (packet.data.error) task.reject(new Error(packet.data.error)); else task.resolve(packet.data.result); }
      } else push(packet.event, packet.data);
    });
    backend.on('error', error => { clearTimeout(timer); rejectReady(error); push('error', { message: error.message }); });
    backend.on('exit', code => {
      clearTimeout(timer); rejectReady(new Error(`Hermes exited (${code}). See backend.log for details.`));
      for (const task of pending.values()) { clearTimeout(task.timer); task.reject(new Error('Hermes connection closed')); } pending.clear();
      if (!quitting) push('error', { message: 'Hermes disconnected. Close and reopen Oxytocin to reconnect.' });
    });
  });
  backendReady.catch(error => push('error', { message: error.message }));
}
async function request(method, params) {
  const initial = await backendReady;
  if (method === 'state' && !backend?.stdin.writable) return initial;
  // Let the model see the desktop instead of the chat window that sent the task.
  const desktopTask = method === 'send' && controlMode === 'drive' && /\b(open|launch|navigate|visit|go to|click|type|write|create|delete|move|drag|scroll|find|search|organize|download|upload|send|save|change|close|check)\b|https?:\/\//i.test(params.text || '');
  if (method === 'new_chat' || (method === 'send' && !desktopTask)) yielded = false;
  if (desktopTask || (method === 'answer' && yielded && params.answer?.outcome === 'submitted')) {
    yielded = true;
    window.minimize();
    await new Promise(resolve => setTimeout(resolve, 120));
  }
  return new Promise((resolve, reject) => {
    const id = ++nextId;
    const timer = setTimeout(() => { pending.delete(id); reject(new Error('Hermes did not acknowledge this request')); }, 30000);
    pending.set(id, { resolve, reject, timer });
    backend.stdin.write(JSON.stringify({ id, method, params }) + '\n');
  });
}
app.whenReady().then(() => {
  if (!single) return;
  session.defaultSession.setPermissionRequestHandler((_wc, _permission, callback) => callback(false));
  window = new BrowserWindow({ width: 1440, height: 960, minWidth: 960, minHeight: 680, title: 'Oxytocin',
    backgroundColor: '#141415', autoHideMenuBar: true, icon: path.join(__dirname, 'ui', 'icon.png'),
    webPreferences: { preload: path.join(__dirname, 'preload.cjs'), contextIsolation: true, nodeIntegration: false, sandbox: true } });
  window.removeMenu(); window.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  window.on('focus', () => window.flashFrame(false));
  aiCursor = createAICursor();
  window.on('closed', () => { aiCursor?.close(); app.quit(); });
  window.webContents.on('will-navigate', (event, url) => { if (url !== uiUrl) event.preventDefault(); });
  ipcMain.handle('oxytocin:request', (event, input) => {
    if (event.sender !== window.webContents || event.senderFrame.url !== uiUrl || !methods.has(input?.method)) throw new Error('Invalid app request');
    if (JSON.stringify(input).length > 65536) throw new Error('Request is too large');
    return request(input.method, input.params || {});
  });
  startBackend(); window.loadFile(ui);
});
app.on('second-instance', () => { if (window) { if (window.isMinimized()) window.restore(); window.focus(); } });
app.on('window-all-closed', () => app.quit());
app.on('will-quit', () => aiCursor?.close());
app.on('before-quit', event => {
  aiCursor?.update({ active: false, immediate: true });
  if (quitting || !backend || backend.exitCode !== null) return;
  event.preventDefault(); quitting = true;
  if (backend?.stdin.writable) { backend.stdin.write(JSON.stringify({ id: ++nextId, method: 'stop', params: {} }) + '\n'); backend.stdin.end(); }
  const timer = setTimeout(() => { const kill = spawn('taskkill.exe', ['/PID', String(backend.pid), '/T', '/F'], { windowsHide: true, stdio: 'ignore' }); kill.once('exit', () => app.exit(0)); kill.once('error', () => app.exit(0)); }, 2000);
  backend.once('exit', () => { clearTimeout(timer); app.exit(0); });
});
