'use strict';
const { _electron } = require(process.env.OXYTOCIN_PLAYWRIGHT);
const assert = require('node:assert/strict');
const path = require('node:path');
(async () => {
  const application = await _electron.launch({ executablePath: path.resolve(process.argv[2] || 'release/Oxytocin/Oxytocin.exe'),
    env: { ...process.env, OXYTOCIN_USER_DATA: path.resolve('.build/oxytocin-native-qa') }, timeout: 60000 });
  try {
    const page = await application.firstWindow();
    await page.waitForFunction(() => window.oxytocin, { timeout: 30000 });
    assert.equal(await page.title(), 'Oxytocin');
    assert.equal(await page.locator('#preview-strip').isHidden(), true);
    const info = await page.evaluate(() => window.oxytocin.request('state'));
    assert.equal(info.mode, 'drive'); assert.equal(typeof info.computer, 'string');
    await page.waitForFunction(() => !document.querySelector('#scan-button').disabled, { timeout: 180000 });
    if (await page.locator('#models-dialog').evaluate(el => el.open)) await page.getByRole('button', { name: 'Done', exact: true }).first().click();
    await page.locator('#new-task').click();
    const state = await page.evaluate(() => window.oxytocin.request('state'));
    assert.ok(state.chats.length > 0);
    await page.locator('#models-button').click();
    await page.locator('#models-dialog').waitFor({ state: 'visible' });
    await page.getByRole('button', { name: 'Done', exact: true }).first().click();
    await page.locator('#capture-button').click();
    await page.waitForFunction(() => !document.querySelector('#real-screen').hidden, { timeout: 30000 });
    const capture = await page.locator('#real-screen').getAttribute('src');
    assert.ok(capture.startsWith('data:image/'));
    await page.locator('#stop-button').click();
    await page.waitForFunction(() => document.querySelector('#stop-label').textContent === 'Resume control');
    const stopped = await page.evaluate(() => window.oxytocin.request('state'));
    assert.equal(stopped.stopped, true);
    console.log(JSON.stringify({ native_app: 'exercised', computer: info.computer, model_found: Boolean(state.selected),
      checks: ['packaged executable startup', 'private preload bridge', 'real Python runtime', 'automatic discovery', 'saved chat creation', 'model drawer', 'real desktop capture', 'stop control'] }));
  } finally { await application.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
