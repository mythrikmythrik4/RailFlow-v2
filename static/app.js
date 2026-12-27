// Stop double clicks: disable buttons after the first submit
document.querySelectorAll('form[data-once]').forEach(f => f.addEventListener('submit', () =>
  setTimeout(() => f.querySelectorAll('button').forEach(b => b.disabled = true), 0)));
document.querySelectorAll('form[data-confirm]').forEach(f => f.addEventListener('submit', e => {
  if (!confirm(f.dataset.confirm)) e.preventDefault();
}));
window.addEventListener('pageshow', () => document.querySelectorAll('button:disabled').forEach(b => b.disabled = false));

// Countdown timers
document.querySelectorAll('[data-countdown]').forEach(el => {
  const end = Date.now() + el.dataset.countdown * 1000;
  const show = () => {
    const s = Math.max(0, Math.round((end - Date.now()) / 1000));
    el.textContent = Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
    if (s === 0) { clearInterval(timer); setTimeout(() => location.href = el.dataset.url, 1200); }
  };
  const timer = setInterval(show, 1000);
  show();
});

// Live queue
function watchQueue(url) {
  const $ = id => document.getElementById(id);
  async function poll() {
    try {
      const d = await (await fetch(url)).json();
      const q = d.me;
      $('go').hidden = !(q && q.status === 'ADMITTED');
      if (q && q.status === 'WAITING') {
        $('big').textContent = '#' + q.position;
        $('msg').textContent = `Token ${q.id}. About ${q.wait_seconds} seconds to wait. Keep this page open.`;
      } else if (q && q.status === 'ADMITTED') {
        $('big').textContent = '✓';
        $('msg').textContent = `It is your turn! ${q.seconds_left} seconds left to book.`;
      } else {
        $('big').textContent = '–';
        $('msg').textContent = 'You are not in the queue. Choose a train to join.';
      }
      $('line').replaceChildren(...d.line.map(p => {
        const s = document.createElement('span');
        s.className = p.status + (p.you ? ' you' : '');
        s.textContent = p.id;
        return s;
      }));
    } catch (e) {
      $('msg').textContent = 'Lost connection to the server. Is app.py still running?';
    }
    setTimeout(poll, 1500);
  }
  poll();
}
