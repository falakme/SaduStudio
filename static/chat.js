(() => {
  const form = document.getElementById('chat-composer');
  const input = document.getElementById('message');
  let timeline = document.getElementById('chat-timeline');
  const error = document.getElementById('chat-error');
  const button = form.querySelector('button');
  let sending = false;
  let eventStream = null;
  let fallback = null;
  let pendingRefresh = false;
  let closed = false;

  function scrollToBottom() {
    timeline.scrollTop = timeline.scrollHeight;
  }

  function updateTimeline(html, forceScroll = false) {
    const page = new DOMParser().parseFromString(html, 'text/html');
    const incoming = page.getElementById('chat-timeline');
    if (!incoming || Number(incoming.dataset.lastId) < Number(timeline.dataset.lastId)) return;
    for (const id of ['support-status', 'support-reopen-note', 'support-resolve']) {
      const current = document.getElementById(id), next = page.getElementById(id);
      if (current && next) { current.hidden = next.hidden; if (id === 'support-status') current.textContent = next.textContent; }
    }
    const nearBottom = timeline.scrollHeight - timeline.scrollTop - timeline.clientHeight < 80;
    if (incoming.innerHTML !== timeline.innerHTML) {
      const hasNewMessage = Number(incoming.dataset.lastId) > Number(timeline.dataset.lastId);
      timeline.replaceChildren(...incoming.childNodes);
      timeline.dataset.lastId = incoming.dataset.lastId;
      if (forceScroll || nearBottom) {
        scrollToBottom();
        if (hasNewMessage && matchMedia('(prefers-reduced-motion: no-preference)').matches) {
          timeline.querySelector('.chat-thread li:last-child')?.animate(
            [{opacity: .3, transform: 'translateY(6px)'}, {opacity: 1, transform: 'translateY(0)'}],
            {duration: 220, easing: 'ease-out'}
          );
        }
      }
    }
  }

  async function refresh() {
    if (sending) { pendingRefresh = true; return; }
    if (document.hidden || closed) return;
    try {
      const response = await fetch(form.action, {headers: {'Accept': 'text/html'}});
      if (response.ok && !response.redirected) updateTimeline(await response.text());
    } catch { /* The next refresh can retry. */ }
  }

  function stopLive() {
    if (eventStream) eventStream.close();
    eventStream = null;
    clearInterval(fallback);
    fallback = null;
  }

  function startLive() {
    if (document.hidden || closed || eventStream) return;
    if (!window.EventSource) {
      fallback = setInterval(refresh, 2000);
      return;
    }
    const url = new URL(form.action);
    url.pathname += '/events';
    url.searchParams.set('after', timeline.dataset.lastId || '0');
    eventStream = new EventSource(url);
    eventStream.addEventListener('message-update', refresh);
    eventStream.addEventListener('closed', () => { closed = true; stopLive(); });
    eventStream.onopen = () => {
      clearInterval(fallback);
      fallback = null;
      refresh();
    };
    eventStream.onerror = () => {
      if (!fallback && !closed) fallback = setInterval(refresh, 2000);
    };
  }

  input.addEventListener('input', () => {
    input.style.height = 'auto';
    input.style.height = Math.min(input.scrollHeight, 120) + 'px';
  });
  input.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      form.requestSubmit();
    }
  });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (sending || !input.value.trim()) return;
    sending = true;
    button.disabled = true;
    error.hidden = true;
    try {
      const response = await fetch(form.action, {method: 'POST', body: new FormData(form)});
      if (!response.ok || new URL(response.url).pathname !== new URL(form.action).pathname) throw new Error('send failed');
      const html = await response.text();
      updateTimeline(html, true);
      input.value = '';
      input.style.height = '';
      input.focus();
    } catch {
      error.textContent = form.dataset.error;
      error.hidden = false;
    } finally {
      sending = false;
      button.disabled = false;
      if (pendingRefresh) { pendingRefresh = false; refresh(); }
    }
  });
  scrollToBottom();
  startLive();
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) stopLive();
    else { refresh(); startLive(); }
  });
  window.addEventListener('pagehide', stopLive);
})();
