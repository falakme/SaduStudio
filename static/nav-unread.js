(() => {
  const link = document.querySelector('.nav-messages');
  if (!link) return;
  const dot = link.querySelector('.nav-unread-dot');
  const label = link.querySelector('.nav-unread-label');
  let stream, fallback, closed = false;
  function render(unread) { dot.hidden = !unread; label.hidden = !unread; }
  async function refresh() {
    if (document.hidden || closed) return;
    try {
      const response = await fetch(link.dataset.unreadUrl, {headers: {'Accept': 'application/json'}});
      if (response.ok && !response.redirected) render((await response.json()).unread);
    } catch { /* Retry on the next update. */ }
  }
  function stop() { if (stream) stream.close(); stream = null; clearInterval(fallback); fallback = null; }
  function start() {
    if (document.hidden || closed || stream || fallback) return;
    if (!window.EventSource) { refresh(); fallback = setInterval(refresh, 2000); return; }
    stream = new EventSource(link.dataset.unreadEvents);
    stream.addEventListener('unread', event => render(event.data === '1'));
    stream.addEventListener('closed', () => { closed = true; render(false); stop(); });
    stream.onopen = () => { clearInterval(fallback); fallback = null; };
    stream.onerror = () => { if (!fallback && !closed) fallback = setInterval(refresh, 2000); };
  }
  document.addEventListener('visibilitychange', () => { if (document.hidden) stop(); else start(); });
  window.addEventListener('pagehide', stop);
  start();
})();
