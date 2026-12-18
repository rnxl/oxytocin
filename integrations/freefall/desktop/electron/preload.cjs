'use strict';
const { contextBridge, ipcRenderer } = require('electron');
const methods = new Set(['state', 'new_chat', 'scan', 'advise', 'download_model', 'select_model', 'send', 'answer', 'stop', 'capture', 'resume', 'mode', 'quality']);
contextBridge.exposeInMainWorld('oxytocin', {
  request(method, params = {}) {
    if (!methods.has(method)) return Promise.reject(new Error('Unsupported app request'));
    return ipcRenderer.invoke('oxytocin:request', { method, params });
  },
  onEvent(callback) {
    const handler = (_event, envelope) => callback(envelope.event, envelope.data);
    ipcRenderer.on('oxytocin:event', handler);
    return () => ipcRenderer.removeListener('oxytocin:event', handler);
  }
});
