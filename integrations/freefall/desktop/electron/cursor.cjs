'use strict';
const { BrowserWindow, screen } = require('electron');
const path = require('node:path');

module.exports = function createAICursor() {
  const cursor = new BrowserWindow({
    width: 88, height: 72, frame: false, transparent: true, show: false,
    focusable: false, skipTaskbar: true, resizable: false, hasShadow: false,
    title: 'Oxytocin AI cursor',
    webPreferences: { sandbox: true, contextIsolation: true, nodeIntegration: false }
  });
  cursor.setIgnoreMouseEvents(true);
  cursor.setAlwaysOnTop(true, 'screen-saver');
  cursor.setContentProtection(true);
  cursor.removeMenu();
  cursor.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  let ready = false;
  let active = false;
  let paused = false;
  let polling;
  let hiding;
  const place = () => {
    if (!active || paused || !ready || cursor.isDestroyed()) return;
    const point = screen.getCursorScreenPoint();
    cursor.setPosition(Math.round(point.x - 4), Math.round(point.y - 4), false);
    if (!cursor.isVisible()) cursor.showInactive();
  };
  cursor.webContents.once('did-finish-load', () => { ready = true; place(); });
  // Freefall pauses this window synchronously while grabbing the real desktop.
  // Content protection alone can produce black rectangles on some Windows builds.
  cursor.hookWindowMessage(0x8116, wParam => {
    paused = wParam.readUInt32LE(0) === 1;
    if (paused) cursor.hide(); else place();
  });
  cursor.loadFile(path.join(__dirname, 'cursor.html'));
  function hide() {
    active = false; clearInterval(polling); polling = undefined;
    if (!cursor.isDestroyed()) cursor.hide();
  }
  return {
    handle() { return cursor.getNativeWindowHandle().readBigUInt64LE(0).toString(); },
    update(event) {
      clearTimeout(hiding);
      if (event.active) {
        active = true; place();
        if (!polling) polling = setInterval(place, 16);
      } else if (event.immediate) hide();
      else hiding = setTimeout(hide, 500);
    },
    close() { clearTimeout(hiding); hide(); if (!cursor.isDestroyed()) cursor.destroy(); }
  };
};
