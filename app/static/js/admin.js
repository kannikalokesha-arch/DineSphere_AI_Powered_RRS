(() => {
  'use strict';
  const chart = document.querySelector('#booking-chart');
  if (!chart) return;

  const element = (name, attributes = {}) => {
    const node = document.createElementNS('http://www.w3.org/2000/svg', name);
    Object.entries(attributes).forEach(([key, value]) => node.setAttribute(key, String(value)));
    return node;
  };
  const shortLabel = (iso) => {
    const [, month, day] = iso.split('-');
    return `${month}/${day}`;
  };
  const drawChart = (data) => {
    chart.replaceChildren();
    const width = Math.max(chart.clientWidth || 520, 300);
    const height = 220;
    const pad = { top: 12, right: 8, bottom: 28, left: 22 };
    const plotW = width - pad.left - pad.right;
    const plotH = height - pad.top - pad.bottom;
    const values = data.bookings.map((n) => Math.max(0, Number(n) || 0));
    const peak = Math.max(...values, 1);
    const svg = element('svg', { viewBox: `0 0 ${width} ${height}`, role: 'presentation', 'aria-hidden': 'true' });
    [0, 0.5, 1].forEach((portion) => {
      const y = pad.top + plotH * portion;
      svg.appendChild(element('line', { x1: pad.left, x2: width - pad.right, y1: y, y2: y, class: 'chart-grid-line' }));
    });
    const step = plotW / values.length;
    const barW = Math.min(16, Math.max(7, step * 0.47));
    values.forEach((value, i) => {
      const barH = value === 0 ? 2 : Math.max(3, (value / peak) * (plotH - 5));
      const x = pad.left + i * step + (step - barW) / 2;
      const y = pad.top + plotH - barH;
      const bar = element('rect', { x, y, width: barW, height: barH, rx: 2, class: 'chart-bar' });
      const title = element('title');
      title.textContent = `${data.labels[i]}: ${value} confirmed reservation${value === 1 ? '' : 's'}`;
      bar.appendChild(title);
      svg.appendChild(bar);
      if (i % 2 === 0 || i === values.length - 1) {
        const label = element('text', { x: pad.left + i * step + step / 2, y: height - 7, 'text-anchor': 'middle', class: 'chart-label' });
        label.textContent = shortLabel(data.labels[i]);
        svg.appendChild(label);
      }
    });
    chart.appendChild(svg);
    document.querySelector('#period-bookings').textContent = String(data.summary.confirmed);
    document.querySelector('#period-covers').textContent = String(data.summary.covers);
    document.querySelector('#period-cancelled').textContent = String(data.summary.cancelled);
  };
  const drawTimes = (items) => {
    const root = document.querySelector('#popular-times');
    if (!root) return;
    root.replaceChildren();
    const peak = Math.max(...items.map((item) => Number(item.count) || 0), 1);
    if (!items.length) {
      const empty = document.createElement('p');
      empty.className = 'chart-loading';
      empty.textContent = 'New dining patterns will appear when confirmed bookings come in.';
      root.appendChild(empty);
      return;
    }
    items.forEach((item) => {
      const row = document.createElement('div');
      row.className = 'popular-row';
      const time = document.createElement('span');
      time.textContent = item.time;
      const track = document.createElement('span');
      track.className = 'popular-track';
      const fill = document.createElement('span');
      const widthClass = Math.min(10, Math.max(1, Math.ceil((Number(item.count) / peak) * 10)));
      fill.className = `popular-fill w-${widthClass}`;
      track.appendChild(fill);
      const total = document.createElement('strong');
      total.textContent = String(item.count);
      row.append(time, track, total);
      root.appendChild(row);
    });
  };

  fetch('/admin/analytics.json', { credentials: 'same-origin', headers: { Accept: 'application/json' } })
    .then((response) => {
      if (!response.ok) throw new Error('Analytics are not available.');
      return response.json();
    })
    .then((data) => { window.__dinesphereAnalytics = data; drawChart(data); drawTimes(data.slots); })
    .catch(() => {
      chart.textContent = 'Analytics could not be loaded. Refresh this page to try again.';
      const popular = document.querySelector('#popular-times');
      if (popular) popular.textContent = 'The room could not be read right now.';
    });
  window.addEventListener('resize', () => {
    // A complete redraw is inexpensive for this 14-point, SVG-only graph.
    if (window.__dinesphereAnalytics) drawChart(window.__dinesphereAnalytics);
  });
})();
