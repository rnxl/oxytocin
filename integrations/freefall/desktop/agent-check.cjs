/* Local scripted API fixture. Exercises the real Hermes loop; not a vision-model benchmark. */
'use strict';
const { _electron } = require(process.env.OXYTOCIN_PLAYWRIGHT);
const http = require('node:http');
const assert = require('node:assert/strict');
const path = require('node:path');
let observations = 0;
let screenshotReturned = false;
let completions = 0;
let scenario = 'observe';
let actions = 0;
const marker = 'Loopback fixture completed a real Hermes screenshot tool call.';
function respond(res, payload, message, finish = 'stop') {
  const packet = { id: 'fixture-response', created: Math.floor(Date.now() / 1000), model: payload.model,
    choices: [{ index: 0, message: { role: 'assistant', ...message }, finish_reason: finish }],
    usage: { prompt_tokens: 100, completion_tokens: 20, total_tokens: 120 } };
  if (!payload.stream) { res.setHeader('Content-Type', 'application/json'); return res.end(JSON.stringify(packet)); }
  res.setHeader('Content-Type', 'text/event-stream');
  const delta = { role: 'assistant', ...message };
  if (delta.tool_calls) delta.tool_calls = delta.tool_calls.map((call, index) => ({ index, ...call }));
  const chunk = { id: packet.id, object: 'chat.completion.chunk', created: packet.created, model: payload.model,
    choices: [{ index: 0, delta, finish_reason: null }] };
  res.write('data: ' + JSON.stringify(chunk) + '\n\n');
  chunk.choices = [{ index: 0, delta: {}, finish_reason: finish }];
  res.end('data: ' + JSON.stringify(chunk) + '\n\ndata: [DONE]\n\n');
}
const server = http.createServer(async (req, res) => {
  if (req.method === 'GET' && req.url === '/v1/models') {
    res.setHeader('Content-Type', 'application/json'); return res.end(JSON.stringify({ data: [{ id: 'oxytocin-test-fixture-32B' }] }));
  }
  if (req.method !== 'POST' || req.url !== '/v1/chat/completions') { res.statusCode = 404; return res.end('{}'); }
  try {
    const chunks = []; for await (const chunk of req) chunks.push(chunk);
    const payload = JSON.parse(Buffer.concat(chunks));
    const tools = payload.tools || [];
    if (tools.some(tool => tool.function.name === 'report_colors')) {
      return respond(res, payload, { content: null, tool_calls: [{ id: 'probe', type: 'function', function: { name: 'report_colors', arguments: '{"left":"red","right":"blue"}' } }] }, 'tool_calls');
    }
    if (tools.some(tool => tool.function.name === 'report_action')) {
      const target = payload.messages[0].content[0].text.includes('Save button');
      const args = { action: target ? 'click' : 'press', x: target ? 620 : 0, y: target ? 392 : 0, text: target ? '' : 'ctrl+l', complete: false };
      return respond(res, payload, { content: null, tool_calls: [{ id: 'benchmark', type: 'function', function: { name: 'report_action', arguments: JSON.stringify(args) } }] }, 'tool_calls');
    }
    if (tools.some(tool => tool.function.name === 'report_verification')) {
      return respond(res, payload, { content: null, tool_calls: [{ id: 'check', type: 'function', function: { name: 'report_verification', arguments: JSON.stringify({ status: 'complete', evidence: 'Scripted fixture check, not a model judgment', next_step: '' }) } }] }, 'tool_calls');
    }
    completions++;
    if (scenario === 'liar') return respond(res, payload, { content: 'Done. I opened Google Chrome and navigated to GitHub.' });
    if (scenario === 'move' && !actions) {
      const tool = tools.find(entry => entry.function.name.includes('desktop_act'));
      const frames = JSON.stringify(payload.messages).matchAll(/frame_id[^a-f0-9]+([a-f0-9]{32})/g);
      const frame = [...frames].at(-1)?.[1];
      assert.ok(frame, 'Initial real frame_id must reach Hermes'); actions++;
      return respond(res, payload, { content: null, tool_calls: [{ id: 'move', type: 'function', function: { name: tool.function.name, arguments: JSON.stringify({ frame_id: frame, lines: ['move 300 300', 'wait 1500'], settle_ms: 100 }) } }] }, 'tool_calls');
    }
    const hasResult = payload.messages.some(message => message.role === 'tool');
    if (!hasResult && scenario === 'observe') {
      const tool = tools.find(entry => entry.function.name.includes('desktop_observe'));
      assert.ok(tool, 'Real Hermes must expose the Freefall observation tool'); observations++;
      return respond(res, payload, { content: null, tool_calls: [{ id: 'capture', type: 'function', function: { name: tool.function.name, arguments: '{}' } }] }, 'tool_calls');
    }
    screenshotReturned ||= JSON.stringify(payload.messages).includes('data:image/');
    return respond(res, payload, { content: marker });
  } catch (error) { res.statusCode = 500; res.end(JSON.stringify({ error: { message: error.message } })); }
});
(async () => {
  await new Promise((resolve, reject) => { server.once('error', reject); server.listen(5000, '127.0.0.1', resolve); });
  let application;
  try {
    console.log('Launching isolated native app with scripted localhost model');
    application = await _electron.launch({ executablePath: path.resolve(process.argv[2] || 'release/Oxytocin/Oxytocin.exe'),
      env: { ...process.env, OXYTOCIN_USER_DATA: path.resolve('.build/oxytocin-agent-qa') }, timeout: 60000 });
    await application.firstWindow();
    const pages = application.windows();
    const page = pages.find(page => page.url().endsWith('/ui/index.html')) || pages.find(page => !page.url().endsWith('/cursor.html'));
    assert.ok(page, 'Main app window must load');
    await page.waitForURL('**/ui/index.html');
    page.setDefaultTimeout(30000);
    page.on('console', message => { if (message.text().startsWith('runtime:')) console.log(message.text()); });
    await page.waitForFunction(() => window.oxytocin, null, { timeout: 30000 });
    await page.evaluate(() => window.oxytocin.onEvent((event, data) => { if (event === 'error') console.log('runtime:' + data.message); }));
    async function waitState(predicate, timeout = 180000) { const deadline = Date.now() + timeout; while (Date.now() < deadline) { const s = await page.evaluate(() => window.oxytocin.request('state')); if (predicate(s)) return s; await page.waitForTimeout(100); } throw new Error('Native state condition timed out'); }
    await waitState(s => !s.busy);
    const preferences = await page.evaluate(() => window.oxytocin.request('state'));
    if (!preferences.model_preferences) {
      await page.locator('input[name="variant"][value="either"]').check();
      await page.locator('#benchmark-button').click();
    }
    await waitState(s => Boolean(s.selected) && !s.busy);
    if (await page.locator('#models-dialog').evaluate(el => el.open)) await page.getByRole('button', { name: 'Done', exact: true }).first().click();
    await page.waitForFunction(() => !document.querySelector('#scan-button').disabled, null, { timeout: 30000 });
    console.log('Discovered and verified scripted model');
    await page.locator('#new-task').click();
    assert.ok((await page.evaluate(() => window.oxytocin.request('state'))).chats.length, await page.locator('#toast').textContent());
    console.log('Created native chat');
    await page.locator('#prompt').fill('Describe the current screen when the capture is available.');
    await page.locator('#send-button').click();
    console.log('Sent typed task to Hermes');
    await page.getByText(marker, { exact: true }).waitFor({ timeout: 180000 });
    assert.ok(observations >= 1); assert.ok(completions >= 2); assert.equal(screenshotReturned, true);
    await page.waitForFunction(() => !document.querySelector('#real-screen').hidden, { timeout: 30000 });
    console.log('Testing rejection of fabricated browser completion');
    scenario = 'liar';
    await waitState(s => !s.busy);
    const liar = await page.evaluate(() => window.oxytocin.request('new_chat'));
    await page.evaluate(id => window.oxytocin.request('send', { chat_id: id, text: 'Open Google Chrome and navigate to GitHub' }), liar.chat.id);
    await waitState(s => !s.busy && s.chats.find(c => c.id === liar.chat.id)?.messages.at(-1)?.text.includes('could not verify'));
    console.log('Fabricated completion rejected');
    scenario = 'move';
    await application.evaluate(async ({ BrowserWindow }) => {
      const scratch = new BrowserWindow({ fullscreen: true, backgroundColor: '#303030', frame: false, title: 'Oxytocin native scratch verification' });
      await scratch.loadURL('data:text/html,<title>Oxytocin native scratch verification</title><style>html,body{margin:0;background:%23303030}</style>');
      scratch.focus();
    });
    await page.evaluate(() => { window.qaEvents = []; window.oxytocin.onEvent((event, data) => window.qaEvents.push({event, data})); });
    const move = await page.evaluate(() => window.oxytocin.request('new_chat'));
    await waitState(s => !s.busy);
    await page.evaluate(id => window.oxytocin.request('send', { chat_id: id, text: 'Move the pointer within the scratch window' }), move.chat.id);
    await page.waitForFunction(() => window.qaEvents.some(e => e.event === 'cursor' && e.data.active), null, { timeout: 60000 });
    const deadline = Date.now() + 10000;
    while (!(await application.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows().find(w => w.getTitle() === 'Oxytocin AI cursor').isVisible()))) { if (Date.now() > deadline) throw new Error('AI cursor did not appear between captures'); await page.waitForTimeout(30); }
    const cursorProof = await application.evaluate(({ BrowserWindow, screen }) => { const cursor = BrowserWindow.getAllWindows().find(w => w.getTitle() === 'Oxytocin AI cursor'); return { visible: cursor.isVisible(), focused: cursor.isFocused(), bounds: cursor.getBounds(), point: screen.getCursorScreenPoint() }; });
    assert.equal(cursorProof.visible, true); assert.equal(cursorProof.focused, false);
    assert.ok(Math.abs(cursorProof.bounds.x + 4 - cursorProof.point.x) < 4);
    await waitState(s => !s.busy && s.chats.find(c => c.id === move.chat.id)?.messages.at(-1)?.text === marker);
    const proof = await page.evaluate(() => window.qaEvents.findLast(e => e.event === 'verification').data);
    assert.equal(proof.executed, 1); assert.equal(proof.status, 'screen_checked');
    const imageClean = await page.evaluate(async () => { const image = new Image(); image.src = window.qaEvents.findLast(e => e.event === 'frame').data.url; await image.decode(); const canvas = document.createElement('canvas'); canvas.width = image.width; canvas.height = image.height; const ctx = canvas.getContext('2d'); ctx.drawImage(image, 0, 0); const pixels = ctx.getImageData(300, 300, 35, 45).data; let max = 0; for (let i = 0; i < pixels.length; i += 4) max = Math.max(max, Math.abs(pixels[i] - 48), Math.abs(pixels[i + 1] - 48), Math.abs(pixels[i + 2] - 48)); return { maxDeviation: max, width: image.width, height: image.height }; });
    require('node:fs').writeFileSync('.build/oxytocin-cursor-frame.jpg', Buffer.from((await page.evaluate(() => window.qaEvents.findLast(e => e.event === 'frame').data.url)).split(',')[1], 'base64'));
    console.log(JSON.stringify({ cursorProof, imageClean }));
    assert.ok(imageClean.maxDeviation < 15, JSON.stringify(imageClean));
    console.log(JSON.stringify({ cursorProof, captureExclusion: imageClean, receipt: proof }));
    await application.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows().find(w => w.getTitle() === 'Oxytocin native scratch verification')?.destroy());
    console.log(JSON.stringify({ engine: 'real Hermes AIAgent', model: 'scripted loopback fixture',
      checks: ['discovery and image/tool protocol', 'typed native chat', 'actual MCP observation', 'screenshot returned to Hermes', 'tool screenshot displayed', 'final assistant message'], observations, completions }));
  } catch (error) { console.error('Native agent check failed:', error); throw error; }
  finally { if (application) { const closing = application.close(); const timer = setTimeout(() => application.process().kill(), 15000); await closing; clearTimeout(timer); } server.closeAllConnections(); server.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; server.close(); });
