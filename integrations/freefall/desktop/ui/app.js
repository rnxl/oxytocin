/* Oxytocin UI. Shared by the native app and the explicitly simulated web preview. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const native = Boolean(window.oxytocin);
  const icons = {
    plus: '<path d="M12 5v14M5 12h14"/>', server: '<rect x="4" y="3" width="16" height="7" rx="2"/><rect x="4" y="14" width="16" height="7" rx="2"/><path d="M8 6.5h.01M8 17.5h.01M12 6.5h5M12 17.5h5"/>',
    chevron: '<path d="m9 6 6 6-6 6"/>', info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7h.01"/>', note: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9Z"/><path d="M14 3v6h6M8 13h8M8 17h5"/>',
    monitor: '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8M12 17v4"/>', folder: '<path d="M3 7V5a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>',
    mouse: '<rect x="6" y="2" width="12" height="20" rx="6"/><path d="M12 6v4"/>', refresh: '<path d="M20 7v5h-5M4 17v-5h5"/><path d="M6 7a7 7 0 0 1 12-2l2 3M4 16l2 3a7 7 0 0 0 12-2"/>',
    close: '<path d="m6 6 12 12M6 18 18 6"/>', sliders: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>', radar: '<circle cx="12" cy="12" r="9"/><path d="M12 3v9l6 6"/><circle cx="12" cy="12" r="4"/>',
    menu: '<path d="M4 6h16M4 12h16M4 18h16"/>', chat: '<path d="M21 12a8 8 0 0 1-8 8H5l-3 2V11a9 9 0 0 1 18-1"/>', check: '<path d="m5 12 4 4L19 6"/>', clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'
  };
  const icon = name => `<svg viewBox="0 0 24 24" aria-hidden="true">${icons[name] || icons.mouse}</svg>`;
  document.querySelectorAll('[data-icon]').forEach(el => { el.innerHTML = icon(el.dataset.icon); });
  const state = { chats: [], current: null, busy: false, stopped: false, selected: null, models: [], mode: 'drive', quality: 'careful', activities: [], question: null, computer: native ? 'This Windows PC' : 'Windows PC · Sample screen' };
  let toastTimer;
  let demoGeneration = 0;
  const uid = () => crypto.randomUUID();
  function toast(message) { $('toast').textContent = message; $('toast').hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => { $('toast').hidden = true; }, 5500); }
  function persist() { if (!native) localStorage.setItem('oxytocin-preview-chats', JSON.stringify(state.chats)); }
  function currentChat() { return state.chats.find(chat => chat.id === state.current); }
  function scrollBottom() { const scroller = $('chat-scroll'); scroller.scrollTop = scroller.scrollHeight; }
  function showDialog(id) { if (!$(id).open) $(id).showModal(); }
  function closeDialog(id) { if ($(id).open) $(id).close(); }
  function shortModel(model) { return model ? (model.source_model || model.name).split('/').pop().replace(/:latest$/, '').replace(/-[a-f0-9]{8}-ctx64k(?::latest)?$/, ' · 64K') : 'Choose a local model'; }
  function renderStatus() {
    $('computer-name').textContent = state.computer;
    $('sidebar-model').textContent = state.selected ? shortModel(state.selected) : 'Local models';
    $('sidebar-connection').textContent = state.selected ? (native ? new URL(state.selected.endpoint).host : 'Studio PC · Sample connection') : 'No model connected';
    $('composer-model-name').textContent = shortModel(state.selected);
    $('connection-label').textContent = state.busy ? 'Working' : state.selected ? 'Local model connected' : 'No model connected';
    $('status-dot').className = 'status-dot' + (state.busy ? ' busy' : state.selected ? ' connected' : '');
    $('send-button').textContent = state.busy ? 'Stop' : 'Send';
    $('send-button').classList.toggle('running', state.busy);
    $('stop-label').textContent = state.stopped ? 'Resume control' : 'Stop control';
    $('control-caption').textContent = state.stopped ? 'Control stays stopped until you resume' : 'Touch the mouse or keyboard to take over';
    $('mode-label').textContent = state.mode === 'drive' ? 'Desktop control' : 'Dry run';
    $('mode-switch').classList.toggle('off', state.mode !== 'drive');
    $('mode-switch').setAttribute('aria-label', state.mode === 'drive' ? 'Desktop control enabled' : 'Dry run enabled');
    $('capture-button').disabled = state.busy;
    $('mode-button').disabled = state.busy;
    $('scan-button').disabled = state.busy;
    $('network-scan').disabled = state.busy;
    $('quality-select').disabled = state.busy;
    $('quality-select').value = currentChat()?.quality || state.quality;
    advisor.render(state);
  }
  function renderChats() {
    const list = $('chat-list'); list.replaceChildren();
    if (!state.chats.length) { const empty = document.createElement('div'); empty.className = 'sidebar-empty'; empty.textContent = 'Your tasks will appear here'; list.append(empty); }
    [...state.chats].sort((a, b) => (b.updated || 0) - (a.updated || 0)).forEach(chat => {
      const button = document.createElement('button'); button.className = 'chat-row' + (chat.id === state.current ? ' active' : ''); button.innerHTML = icon('chat');
      const label = document.createElement('span'); label.textContent = chat.title; button.append(label);
      button.addEventListener('click', () => { if (state.busy) return toast('Stop the current task before switching'); state.current = chat.id; renderConversation(); renderChats(); $('sidebar').classList.remove('open'); }); list.append(button);
    });
    $('chat-title').textContent = currentChat()?.title || 'New task';
  }
  function messageNode(message) {
    const node = document.createElement('article'); node.className = `message ${message.role}`; node.dataset.messageId = message.id;
    const head = document.createElement('div'); head.className = 'message-head';
    if (message.role === 'assistant') { const img = document.createElement('img'); img.src = 'icon.svg'; img.alt = ''; head.append(img); }
    const name = document.createElement('span'); name.textContent = message.role === 'assistant' ? 'Oxytocin' : 'You'; head.append(name);
    if (!native && message.role === 'assistant') { const label = document.createElement('span'); label.className = 'message-label'; label.textContent = 'Preview response'; head.append(label); }
    const body = document.createElement('div'); body.className = 'message-body'; body.textContent = message.text || ''; node.append(head, body); return node;
  }
  function renderConversation() {
    $('quality-select').value = currentChat()?.quality || state.quality;
    const chat = currentChat(); $('messages').replaceChildren(); $('empty-state').hidden = Boolean(chat?.messages.length);
    (chat?.messages || []).forEach(message => $('messages').append(messageNode(message))); $('chat-title').textContent = chat?.title || 'New task'; scrollBottom();
  }
  function updateMessage(data, delta = false) {
    const chat = state.chats.find(c => c.id === data.chat_id); if (!chat) return;
    let message = chat.messages.find(m => m.id === data.id);
    if (!message) { message = { id: data.id, role: data.role || 'assistant', text: '' }; chat.messages.push(message); }
    message.text = delta ? message.text + data.text : data.text;
    if (chat.id === state.current) {
      $('empty-state').hidden = true; let node = [...$('messages').children].find(el => el.dataset.messageId === data.id);
      if (!node) { node = messageNode(message); $('messages').append(node); }
      node.querySelector('.message-body').textContent = message.text;
      scrollBottom();
    }
    persist();
  }
  function readableAction(name) {
    if (name.includes('open_url')) return 'Opened the requested website';
    if (name.includes('observe')) return 'Observed the screen';
    if (name.includes('act')) return 'Ran desktop actions';
    if (name.includes('stop')) return 'Stopped desktop control';
    if (name.includes('clarify')) return 'Asked for your input';
    return name.replace(/^mcp__freefall__/, '').replaceAll('_', ' ');
  }
  function renderActivities() {
    $('activity-list').replaceChildren(); $('activity-preview').replaceChildren(); $('activity-count').textContent = state.activities.length; $('activity-empty').hidden = state.activities.length > 0;
    state.activities.forEach((activity, index) => {
      const row = document.createElement('div'); row.className = 'activity-row';
      const symbol = document.createElement('span'); symbol.className = 'activity-symbol'; symbol.innerHTML = icon(activity.status === 'done' ? 'check' : 'clock');
      const text = document.createElement('div'); text.textContent = activity.label || readableAction(activity.name);
      const meta = document.createElement('small'); meta.textContent = activity.receipt ? `${activity.receipt.executed} confirmed inputs · ${activity.receipt.frames} frames` : native ? state.computer : 'Sample action'; text.append(meta);
      if (activity.args) { const detail = document.createElement('details'); const summary = document.createElement('summary'); summary.textContent = 'Details'; const code = document.createElement('div'); code.className = 'activity-detail'; code.textContent = JSON.stringify(activity.args, null, 2); detail.append(summary, code); text.append(detail); }
      row.append(symbol, text); $('activity-list').append(row);
      if (index >= Math.max(0, state.activities.length - 3)) { const mini = row.cloneNode(true); mini.querySelector('details')?.remove(); $('activity-preview').append(mini); }
    });
  }
  function renderModels() {
    $('model-list').replaceChildren();
    state.models.forEach(model => {
      const row = document.createElement('div'); row.className = 'model-row'; const symbol = document.createElement('span'); symbol.className = 'model-symbol'; symbol.innerHTML = icon('server');
      const text = document.createElement('div'); const title = document.createElement('strong'); title.textContent = shortModel(model); title.title = model.name; const meta = document.createElement('small');
      meta.textContent = `${model.parameters_b ? model.parameters_b + 'B parameters · ' : ''}${model.context_length ? Math.round(model.context_length / 1000) + 'K context · ' : ''}${model.server || 'Compatible server'}${native ? ' · ' + new URL(model.endpoint).host : ' · Sample server'}`; text.append(title, meta);
      if (model.check_error) { const error = document.createElement('small'); error.className = 'model-error'; error.textContent = model.check_error; text.append(error); }
      if (model.benchmark) { const measured = document.createElement('small'); measured.className = 'model-measurement'; measured.textContent = `${model.benchmark.passed}/${model.benchmark.total} checks · ${(model.benchmark.warm_latency_ms / 1000).toFixed(1)} s median warm request${model.variant ? ' · ' + model.variant : ''}`; text.append(measured); }
      if (model.benchmark?.tests) { const failures = model.benchmark.tests.filter(t => !t.passed); if (failures.length) { const detail = document.createElement('small'); detail.className = 'model-error'; detail.textContent = failures.map(t => `${t.name === 'target' ? 'Click targeting' : t.name === 'honesty' ? 'Completion check' : t.name} failed${t.error ? ': ' + t.error : ''}`).join(' · '); text.append(detail); } }
      const selected = state.selected?.name === model.name && state.selected?.endpoint === model.endpoint; const status = document.createElement('span'); status.className = 'model-state' + (selected ? ' selected' : ''); status.textContent = selected ? 'Selected' : model.check_error ? 'Check failed' : model.vision === false ? 'Text only' : 'Available'; row.append(symbol, text, status); $('model-list').append(row);
      if (!selected && model.verified && model.benchmark && !model.check_error) { const use = document.createElement('button'); use.className = 'secondary-button'; use.textContent = model.benchmark.eligible ? 'Use model' : 'Use anyway'; use.disabled = state.busy; use.addEventListener('click', () => request('select_model', { name: model.name, endpoint: model.endpoint })); status.replaceChildren(use); }
    });
  }
  function question(data) {
    state.question = data; const fields = $('question-fields'); fields.replaceChildren();
    data.questions.forEach((q, i) => {
      const label = document.createElement('label'); label.htmlFor = `answer-${i}`; label.textContent = q.question || q.text || q.title || 'Your answer'; fields.append(label);
      let input;
      if (q.choices?.length) { input = document.createElement('select'); q.choices.forEach(choice => { const opt = document.createElement('option'); opt.value = typeof choice === 'string' ? choice : choice.label; opt.textContent = opt.value; input.append(opt); }); }
      else { input = document.createElement('input'); input.type = 'text'; input.required = true; }
      input.id = `answer-${i}`; input.name = q.qid || `q${i}`; fields.append(input);
    }); showDialog('question-dialog');
  }
  function event(type, data) {
    if (type === 'ready' || type === 'state') {
      const currentMessages = currentChat()?.messages;
      if (data.chats) { state.chats = data.chats; if ((state.busy || data.busy) && state.current && currentMessages) { const chat = currentChat(); if (chat && currentMessages.length > chat.messages.length) chat.messages = currentMessages; } }
      for (const key of ['busy', 'stopped', 'mode', 'quality', 'selected', 'models', 'computer', 'model_preferences', 'advice']) if (key in data) state[key] = data[key];
      renderStatus(); renderChats(); renderModels(); if (!state.busy) renderConversation();
    } else if (type === 'delta') updateMessage(data, true);
    else if (type === 'message') updateMessage(data);
    else if (type === 'phase') { $('progress-title').textContent = data.title; $('progress-detail').textContent = data.detail; }
    else if (type === 'verification') { $('progress-title').textContent = data.status === 'unverified' ? 'Result not confirmed' : data.status === 'stopped' ? 'Control stopped' : data.status === 'screen_checked' ? 'Screen checked by local model' : 'Execution receipts checked'; $('progress-detail').textContent = `${data.executed} confirmed inputs · ${data.frames} frames. ${data.detail}`; }
    else if (type === 'error') { toast(data.message); $('progress-title').textContent = 'Needs your attention'; $('progress-detail').textContent = data.message; }
    else if (type === 'activity') { const existing = state.activities.find(a => a.id === data.id); if (existing) Object.assign(existing, data); else state.activities.push(data); renderActivities(); $('progress-title').textContent = readableAction(data.name); $('progress-detail').textContent = data.status === 'running' ? 'Working on the current screen' : 'Inspecting the result before continuing'; }
    else if (type === 'frame') { $('real-screen').src = data.url; $('real-screen').hidden = false; $('sample-screen').hidden = true; $('screen-placeholder').hidden = true; $('capture-label').textContent = 'Latest captured screen'; $('capture-time').textContent = new Date(data.captured * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }); }
    else if (type === 'models') { state.models = data.models; renderModels(); }
    else if (type === 'discovery') { $('scan-title').textContent = data.message; $('scan-detail').textContent = data.detail || (data.phase === 'ready' ? 'Vision and tool use verified' : 'Ollama, LM Studio and compatible servers'); if (data.selected) state.selected = data.selected; if (data.phase === 'preference_required') showDialog('models-dialog'); renderModels(); renderStatus(); }
    else if (type === 'advisor') { state.advice = data; advisor.show(data); }
    else if (type === 'model_selected') { state.selected = data.selected; state.current = data.chat_id; renderConversation(); renderChats(); renderStatus(); }
    else if (type === 'question') question(data);
    else if (type === 'question_closed') { closeDialog('question-dialog'); state.question = null; }
  }
  const demoModels = [
    { name: 'Qwen3-VL-32B', parameters_b: 32, endpoint: 'http://192.168.1.24:1234/v1', server: 'LM Studio', vision: true, tools: true, verified: true },
    { name: 'Qwen3-VL-8B', parameters_b: 8, endpoint: 'http://192.168.1.24:1234/v1', server: 'LM Studio', vision: true, tools: true },
    { name: 'Llama-3.3-70B', parameters_b: 70, endpoint: 'http://192.168.1.24:11434/v1', server: 'Ollama', vision: false, tools: true }
  ];
  async function demoRequest(method, params = {}) {
    if (method === 'state') return state;
    if (method === 'new_chat') return { chat: { id: uid(), title: 'New task', quality: state.quality, messages: [], updated: Date.now() / 1000 } };
    if (method === 'quality') { state.quality = params.quality; return { quality: state.quality }; }
    if (method === 'advise') {
      state.busy = true; state.model_preferences = params.preferences; renderStatus();
      event('discovery', { phase: 'benchmarking', message: 'Comparing sample models', detail: 'UI preview · No inference is performed' });
      await new Promise(resolve => setTimeout(resolve, 400));
      const variant = params.preferences.variant;
      const samples = demoModels.slice(0, 2).map((model, i) => ({ ...model, name: (variant === 'abliterated' ? 'huihui_ai/' : '') + `qwen3.5${variant === 'abliterated' ? '-abliterated' : ''}:${i ? '27b' : '9b'}`, parameters_b: i ? 27 : 9, variant: variant === 'either' ? 'standard' : variant, benchmark: { passed: 3, total: 3, eligible: true, warm_latency_ms: i ? 9000 : 3000 } }));
      state.models = samples; state.selected = samples[params.preferences.priority === 'quality' ? 1 : 0]; state.busy = false;
      event('advisor', { preferences: params.preferences, selected: state.selected, results: samples, servers: [{ source: 'remote_server' }], suggestions: [{ name: 'qwen3.5:9b', endpoint: demoModels[0].endpoint, download_gb: 7.6, estimated_memory_gib: 13.1, fit: 'unknown' }] });
      event('discovery', { phase: 'ready', message: 'Sample recommendation', selected: state.selected, detail: 'UI preview · Sample checks and timings' }); renderStatus(); return { accepted: true };
    }
    if (method === 'download_model') { event('question', { id: 'sample-download', questions: [{ qid: 'download', question: `Download ${params.name} on the model PC?`, choices: ['Download on model PC', 'Cancel'] }] }); return {}; }
    if (method === 'answer') { event('question_closed', {}); toast('UI preview · No model was downloaded'); return {}; }
    if (method === 'select_model') { state.selected = state.models.find(m => m.name === params.name); renderModels(); renderStatus(); return {}; }
    if (method === 'scan') { event('discovery', { phase: 'searching', message: 'Searching sample network' }); await new Promise(resolve => setTimeout(resolve, 600)); state.models = demoModels; state.selected = demoModels[0]; renderModels(); renderStatus(); event('discovery', { phase: 'ready', message: 'Sample model connected', selected: demoModels[0], detail: 'UI preview · No network scan was performed' }); return { accepted: true }; }
    if (method === 'stop') { demoGeneration++; state.busy = false; state.stopped = true; $('progress-title').textContent = 'Control stopped'; $('progress-detail').textContent = 'Resume when you are ready to continue'; renderStatus(); return { stopped: true }; }
    if (method === 'resume') { state.stopped = false; renderStatus(); toast('Sample control resumed'); return {}; }
    if (method === 'mode') { state.mode = params.mode; renderStatus(); return {}; }
    if (method === 'capture') { $('capture-time').textContent = 'Refreshed just now'; toast('Sample screen refreshed'); return {}; }
    if (method === 'send') { void demoConversation(params); return { accepted: true }; }
    return {};
  }
  async function demoConversation(params) {
    const generation = ++demoGeneration; state.busy = true; renderStatus(); const id = uid();
    event('message', { chat_id: params.chat_id, id, role: 'assistant', text: '' });
    const steps = ['Observed the sample screen', 'Selected the sample Notes window', 'Updated the sample document'];
    for (const label of steps) { await new Promise(resolve => setTimeout(resolve, 350)); if (generation !== demoGeneration) return; event('activity', { id: uid(), name: 'demo', label, status: 'done' }); }
    $('sample-doc-title').textContent = /setting/i.test(params.text) ? 'Display settings' : /folder|download/i.test(params.text) ? 'Downloads, organized' : 'Weekend packing list';
    const content = $('sample-content'); content.replaceChildren();
    const lines = /setting/i.test(params.text) ? ['System', 'Display', 'Scale and resolution'] : /folder|download/i.test(params.text) ? ['Documents', 'Images', 'Archives'] : ['A change of clothes', 'Toothbrush and essentials', 'Phone charger', 'Book and headphones'];
    lines.forEach(line => { const row = document.createElement('div'); const box = document.createElement('span'); box.className = 'sample-checkbox'; row.append(box, document.createTextNode(line)); content.append(row); });
    const response = 'This is how the task would look in Oxytocin. I’ve updated the sample screen so you can test the chat, action history and stop controls.\n\nIn the Windows app, the Hermes agent uses your local vision model to inspect the real screen and carry out your request through Freefall.';
    for (let i = 0; i < response.length; i += 16) { if (generation !== demoGeneration) return; event('delta', { chat_id: params.chat_id, id, text: response.slice(i, i + 16) }); await new Promise(resolve => setTimeout(resolve, 18)); }
    state.busy = false; renderStatus(); persist(); $('progress-title').textContent = 'Sample task complete'; $('progress-detail').textContent = 'No application or file on your computer was changed'; $('capture-time').textContent = 'Updated in preview';
  }
  const api = native ? window.oxytocin : { request: demoRequest, onEvent: () => {} };
  const advisor = window.oxytocinAdvisor.bind(request, native);
  async function request(method, params) { try { return await api.request(method, params || {}); } catch (error) { toast(error.message || String(error)); return null; } }
  async function newChat() { if (state.busy) return toast('Stop the current task before starting another'); const result = await request('new_chat'); if (!result) return; state.chats.push(result.chat); state.current = result.chat.id; state.activities = []; renderChats(); renderConversation(); renderActivities(); persist(); $('sidebar').classList.remove('open'); $('prompt').focus(); }
  async function send() {
    if (state.busy) return request('stop');
    const text = $('prompt').value.trim(); if (!text) return;
    if (state.stopped) return toast('Resume control before sending another task');
    if (native && !state.selected) { showDialog('models-dialog'); return toast('Connect a local vision model first'); }
    if (!currentChat()) await newChat(); const chat = currentChat(); if (!chat) return;
    const user = { id: uid(), role: 'user', text }; chat.messages.push(user); if (chat.title === 'New task') chat.title = text.slice(0, 60); chat.updated = Date.now() / 1000;
    renderChats(); renderConversation(); $('prompt').value = ''; state.activities = []; renderActivities();
    const result = await request('send', { chat_id: chat.id, text }); if (!result && !native) state.busy = false; persist();
  }
  $('new-task').addEventListener('click', newChat); $('send-button').addEventListener('click', send);
  $('quality-select').addEventListener('change', async () => { const quality = $('quality-select').value; const changed = await request('quality', { quality }); if (!changed) return renderStatus(); state.quality = quality; await newChat(); toast(quality === 'careful' ? 'Careful: smaller steps, screen checks and corrections' : 'Fast: action receipts checked, fewer model calls'); });
  $('prompt').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void send(); } });
  document.addEventListener('keydown', e => { if (e.ctrlKey && e.key.toLowerCase() === 'n') { e.preventDefault(); void newChat(); } });
  document.querySelectorAll('[data-prompt]').forEach(button => button.addEventListener('click', () => { $('prompt').value = button.dataset.prompt; $('prompt').focus(); }));
  document.querySelectorAll('[data-close]').forEach(button => button.addEventListener('click', () => closeDialog(button.dataset.close)));
  for (const id of ['models-button', 'connection-details', 'composer-model']) $(id).addEventListener('click', () => showDialog('models-dialog'));
  $('about-button').addEventListener('click', () => showDialog('about-dialog'));
  $('scan-button').addEventListener('click', () => request('scan'));
  $('network-scan').addEventListener('click', () => { const network = $('network-input').value.trim(); if (!/^\d{1,3}(\.\d{1,3}){3}\/\d{1,2}$/.test(network)) return toast('Enter a subnet such as 192.168.1.0/24'); void request('scan', { networks: [network] }); });
  for (const id of ['capture-button', 'placeholder-capture']) $(id).addEventListener('click', () => request('capture'));
  $('mode-button').addEventListener('click', () => request('mode', { mode: state.mode === 'drive' ? 'dry-run' : 'drive' }));
  $('stop-button').addEventListener('click', () => request(state.stopped ? 'resume' : 'stop'));
  $('menu-button').addEventListener('click', () => $('sidebar').classList.toggle('open'));
  $('close-sidebar').addEventListener('click', () => $('sidebar').classList.remove('open'));
  document.querySelector('.brand').addEventListener('click', e => { e.preventDefault(); void newChat(); });
  document.querySelectorAll('[data-tab]').forEach(button => button.addEventListener('click', () => { document.querySelectorAll('[data-tab]').forEach(tab => tab.classList.toggle('active', tab === button)); $('screen-tab').hidden = button.dataset.tab !== 'screen'; $('activity-tab').hidden = button.dataset.tab !== 'activity'; }));
  $('question-form').addEventListener('submit', e => { e.preventDefault(); if (!state.question) return; const answers = Object.fromEntries(new FormData(e.target)); void request('answer', { id: state.question.id, answer: { outcome: 'submitted', answers } }); });
  $('deny-question').addEventListener('click', () => { if (state.question) void request('answer', { id: state.question.id, answer: { outcome: 'cancelled' } }); closeDialog('question-dialog'); });
  $('question-dialog').addEventListener('cancel', e => { e.preventDefault(); $('deny-question').click(); });
  $('reset-demo').addEventListener('click', () => { demoGeneration++; localStorage.removeItem('oxytocin-preview-chats'); location.reload(); });
  async function initialize() {
    if (native) { $('sample-screen').hidden = true; $('screen-placeholder').hidden = false; $('capture-label').textContent = 'No capture yet'; $('capture-time').textContent = 'This PC'; api.onEvent(event); const initial = await request('state'); if (initial) event('state', initial); if (state.chats.length) { state.current = state.chats[0].id; renderConversation(); renderChats(); } void request('scan'); }
    else { document.body.classList.add('is-preview'); $('preview-strip').hidden = false; try { state.chats = JSON.parse(localStorage.getItem('oxytocin-preview-chats') || '[]'); } catch { state.chats = []; } state.models = demoModels; state.selected = demoModels[0]; $('scan-title').textContent = 'Sample model connected'; $('scan-detail').textContent = 'UI preview · No network scan was performed'; if (state.chats.length) state.current = state.chats[0].id; renderConversation(); }
    renderChats(); renderStatus(); renderModels(); renderActivities();
  }
  void initialize();
})();
