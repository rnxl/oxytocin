/* Local scripted API fixture. Exercises the real Hermes loop; not a vision-model benchmark. */
'use strict';
const { _electron } = require(process.env.OXYTOCIN_PLAYWRIGHT);
const http = require('node:http');
const assert = require('node:assert/strict');
const path = require('node:path');
let observations = 0;
let screenshotReturned = false;
let completions = 0;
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
    completions++;
    const hasResult = payload.messages.some(message => message.role === 'tool');
    if (!hasResult) {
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
    const page = await application.firstWindow();
    page.setDefaultTimeout(30000);
    page.on('console', message => { if (message.text().startsWith('runtime:')) console.log(message.text()); });
    await page.waitForFunction(() => window.oxytocin, null, { timeout: 30000 });
    await page.evaluate(() => window.oxytocin.onEvent((event, data) => { if (event === 'error') console.log('runtime:' + data.message); }));
    await page.waitForFunction(async () => { const state = await window.oxytocin.request('state'); return Boolean(state.selected) && !state.busy; }, null, { timeout: 180000 });
    await page.waitForFunction(() => !document.querySelector('#scan-button').disabled, null, { timeout: 30000 });
    console.log('Discovered and verified scripted model');
    await page.locator('#new-task').click();
    assert.ok((await page.evaluate(() => window.oxytocin.request('state'))).chats.length, await page.locator('#toast').textContent());
    console.log('Created native chat');
    await page.locator('#prompt').fill('Inspect the current screen and report when the capture is available. Do not click or type.');
    await page.locator('#send-button').click();
    console.log('Sent typed task to Hermes');
    await page.getByText(marker, { exact: true }).waitFor({ timeout: 180000 });
    assert.ok(observations >= 1); assert.ok(completions >= 2); assert.equal(screenshotReturned, true);
    await page.waitForFunction(() => !document.querySelector('#real-screen').hidden, { timeout: 30000 });
    console.log(JSON.stringify({ engine: 'real Hermes AIAgent', model: 'scripted loopback fixture',
      checks: ['discovery and image/tool protocol', 'typed native chat', 'actual MCP observation', 'screenshot returned to Hermes', 'tool screenshot displayed', 'final assistant message'], observations, completions }));
  } catch (error) { console.error('Native agent check failed:', error); throw error; }
  finally { if (application) { const closing = application.close(); const timer = setTimeout(() => application.process().kill(), 15000); await closing; clearTimeout(timer); } server.closeAllConnections(); server.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; server.close(); });
