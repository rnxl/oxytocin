/* Model advisor controls shared by Windows and the explicitly simulated preview. */
window.oxytocinAdvisor = {
  bind(request, native) {
    const $ = id => document.getElementById(id);
    let report;
    function render(data) {
      const preferences = data.model_preferences;
      if (preferences) {
        const radio = document.querySelector(`#advisor-form input[value="${preferences.variant}"]`);
        if (radio) radio.checked = true;
        $('model-priority').value = preferences.priority;
      }
      $('benchmark-button').disabled = Boolean(data.busy);
      document.querySelectorAll('#advisor-form input, #advisor-form select').forEach(el => { el.disabled = Boolean(data.busy); });
      if (data.advice) show(data.advice);
      $('suggestion-list').querySelectorAll('button').forEach(el => { el.disabled = Boolean(data.busy); });
    }
    function show(value) {
      report = value;
      $('advisor-result').hidden = false;
      const chosen = report.selected;
      $('advisor-winner').textContent = chosen ? `Recommended · ${chosen.source_model || chosen.name}` : 'Comparison results';
      $('advisor-reason').textContent = (report.cached ? 'Saved comparison · ' : '') + (chosen ? `${chosen.benchmark.passed}/${chosen.benchmark.total} checks passed · ${(chosen.benchmark.warm_latency_ms / 1000).toFixed(1)} s median warm request · ${report.preferences.priority === 'quality' ? 'Larger model among those passing every check' : 'Fastest model passing every check'}` : 'A model must pass all 3 checks before it can be recommended');
      const servers = report.servers || [];
      const remote = servers.some(server => server.source === 'remote_server');
      const facts = servers[0] || {};
      const gpu = (facts.gpus || []).map(g => `${g.name}${g.vram_gib ? ` · ${g.vram_gib} GiB VRAM` : ''}`).join(', ');
      const placement = facts.placement;
      $('advisor-hardware').textContent = remote ? `Serving PC · Total RAM/VRAM not exposed${placement ? ` · Loaded model ${(placement.gpu_fraction * 100).toFixed(0)}% GPU resident (${placement.gpu_gib} GiB)` : ''}` : `${facts.ram_gib ? facts.ram_gib + ' GiB RAM · ' : ''}${gpu || 'Hardware capacity unavailable'} · Benchmarked at the serving endpoint`;
      if (!native) $('advisor-hardware').textContent = 'UI preview · All timings, checks and hardware shown here are sample data';
      $('suggestion-list').replaceChildren();
      $('advisor-suggestions').hidden = !(report.suggestions || []).length;
      (report.suggestions || []).forEach(item => {
        const row = document.createElement('div'); row.className = 'suggestion-row';
        const info = document.createElement('div'); const title = document.createElement('strong'); title.textContent = item.name;
        const meta = document.createElement('small'); meta.textContent = `~${item.download_gb} GB download · ~${item.estimated_memory_gib} GiB with context · ${item.fit === 'estimated_gpu_fit' ? 'Estimated GPU fit' : item.fit === 'likely_cpu_offload' ? 'Likely CPU offload' : 'Memory fit unknown'} · ${native ? new URL(item.endpoint).host : 'Sample server'}`;
        info.append(title, meta); const button = document.createElement('button'); button.className = 'secondary-button'; button.textContent = 'Download…';
        button.addEventListener('click', () => request('download_model', { name: item.name, endpoint: item.endpoint }));
        row.append(info, button); $('suggestion-list').append(row);
      });
    }
    $('advisor-form').addEventListener('submit', event => {
      event.preventDefault();
      const preferences = Object.fromEntries(new FormData(event.target));
      void request('advise', { preferences });
    });
    return { render, show };
  }
};
