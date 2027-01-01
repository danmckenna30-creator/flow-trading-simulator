// The chart box every graph uses. Plotly draws it. Everything a finger or mouse does is handled here:
//   one finger, held or slid sideways: a dot follows the line, and the values show at the top
//   two fingers: zoom in or out, and slide along. The y-axis refits to what's on screen
//   double tap: back to the whole chart
// With a mouse: move to read, pinch or ctrl and scroll to zoom, drag to slide along, double click to go back.
const FILE = 'plotly-cartesian.min.js', VERSION = '4.4.0';
const PLACES = [`https://cdn.jsdelivr.net/npm/plotly.js-cartesian-dist-min@${VERSION}/${FILE}`, `https://cdnjs.cloudflare.com/ajax/libs/plotly.js/${VERSION}/${FILE}`];
const CHECK = 'sha384-I7Z982U3Tf4Ov3EIYsSbJtjfRx2G9ebOnkxKW/z3SJj1fUxQWJvTY3TsWPTV7KQ8';      // the browser refuses the file if it isn't exactly this one
const HOLD = 160, SLOP = 8, FEWEST = 6;      // ms before a still finger reads, px it can wobble, and the fewest points to zoom in to
const INK = '#E6E6E6', MUTED = '#9A9A9A', RULE = '#6E6E6E';
const SVG = 'http://www.w3.org/2000/svg';

function fetchLibrary(url) {
  return new Promise((done, fail) => {
    const s = document.createElement('script');
    Object.assign(s, { src: url, integrity: CHECK, crossOrigin: 'anonymous', onload: () => window.Plotly ? done(window.Plotly) : fail(), onerror: () => { s.remove(); fail(new Error(url)); } });
    document.head.appendChild(s);
  });
}
function library() {                          // one copy for the whole app, however many charts there are
  if (!window.macroPlotly) {
    window.macroPlotly = fetchLibrary(PLACES[0]).catch(() => fetchLibrary(PLACES[1]));
    window.macroPlotly.catch(() => { window.macroPlotly = null; });
  }
  return window.macroPlotly;
}

// ── Words for the readout ──
const DAY = 864e5;
const when = (ms, options) => new Intl.DateTimeFormat('en-GB', { timeZone: 'UTC', ...options }).format(ms);
export function number(v, how) {              // the few d3 formats the app uses, such as +,.2f and .0%
  const m = /^([+]?)(,?)(?:\.(\d+))?([f%]?)$/.exec(how || '');
  if (!how || !m) return Number(v).toLocaleString('en-GB', { maximumFractionDigits: 2 });
  const n = m[4] === '%' ? v * 100 : v, places = m[3] === undefined ? 0 : +m[3];
  let text = Math.abs(n).toLocaleString('en-GB', { minimumFractionDigits: places, maximumFractionDigits: places, useGrouping: !!m[2] });
  const zero = !/[1-9]/.test(text);
  return (n < 0 && !zero ? '-' : m[1]) + text + (m[4] === '%' ? '%' : '');
}
const plain = (v) => String(+Number(v).toFixed(2)).replace('-', '−');       // a year or a day count, so no commas
const filled = (template, p) => template.replace(/<extra>.*?<\/extra>/g, '').replace(/%\{(\w+)(?::([^}]*))?(?:\|[^}]*)?\}/g, (_, k, how) => typeof p[k] === 'number' ? number(p[k], how) : p[k] ?? '');

class Chart {
  constructor(root) {
    this.root = root;
    this.box = document.createElement('div'); this.box.className = 'mt-chart';
    this.gd = document.createElement('div');
    this.top = document.createElement('div'); this.top.className = 'mt-touch';
    this.ink = document.createElementNS(SVG, 'svg');
    this.card = document.createElement('div'); this.card.className = 'mt-read'; this.card.hidden = true;
    this.back = document.createElement('button'); this.back.className = 'mt-back'; this.back.type = 'button'; this.back.textContent = 'Whole chart'; this.back.hidden = true;
    this.top.append(this.ink, this.card); this.box.append(this.gd, this.top, this.back); root.appendChild(this.box);
    this.back.onclick = () => this.whole();
    this.listen();
    this.sizes = new ResizeObserver(() => this.fit()); this.sizes.observe(this.box);
  }

  async show(data) {
    if (data.fig === this.drawn) return;                        // the page ran again, but this chart is the same, so keep the zoom
    this.drawn = data.fig; this.how = data;
    this.box.style.height = data.height + 'px';
    let P;
    try { P = await library(); } catch (e) {
      this.drawn = null; this.gd.innerHTML = "<p class='mt-sorry'>The chart didn't load. Check your connection and reload the page.</p>";
      return;
    }
    if (data.fig !== this.drawn) return;                        // a newer one arrived while the library loaded
    this.P = P; this.gd.querySelector('.mt-sorry')?.remove();
    const fig = JSON.parse(data.fig);
    this.width = this.box.clientWidth;
    this.clear(); this.zoomed = false; this.back.hidden = true; this.first = null;
    if (!this.width) { this.waiting = fig; return; }            // in a closed tab. fit() draws it once it can be seen
    await this.draw(fig);
  }
  async draw(fig) {
    this.waiting = null;
    Object.assign(fig.layout, { width: this.width, height: this.how.height, autosize: false, dragmode: false, hovermode: false });
    await this.P.react(this.gd, fig.data, fig.layout, { displayModeBar: false, doubleClick: false, showTips: false, responsive: false });
    this.measure();
  }
  measure() {
    const f = this.gd._fullLayout, xa = f.xaxis, ya = f.yaxis;
    this.xa = xa; this.ya = ya; this.ya2 = f.yaxis2;              // some charts have a second scale on the right
    const lin = (a) => a.range.map((v) => a.r2l(v));
    if (!this.first) {
      this.first = { x: lin(xa), y: lin(ya), y2: this.ya2 && lin(this.ya2) };
      const most = Math.max(...this.gd.calcdata.map((c) => c.length), 1), kinds = this.gd._fullData.map((t) => t.type);
      this.lines = this.gd._fullData.some((t) => t.type === 'scatter' && t.mode.includes('lines')) && this.how.read !== 'near';
      this.flat = this.gd._fullData.some((t) => t.orientation === 'h' && t.type === 'bar') || kinds.includes('heatmap');
      this.both = this.flat || (!this.lines && !kinds.includes('bar'));      // zoom both ways where the y-axis isn't a value to refit
      this.closest = this.both ? 0.25 : Math.min(FEWEST / most, 0.35);
    }
    // Everything under the legend takes touches. The legend keeps its own taps, which hide and show lines.
    Object.assign(this.top.style, { top: ya._offset + 'px', height: (this.how.height - ya._offset) + 'px' });
    this.off = { x: xa._offset, y: 0, w: xa._length, h: ya._length };
    this.ink.setAttribute('width', this.width); this.ink.setAttribute('height', this.how.height - ya._offset);
  }
  fit() {
    const w = this.box.clientWidth;
    if (!this.P || !w || w === this.width) return;
    this.width = w; this.clear();
    if (this.waiting) return this.draw(this.waiting);
    this.P.relayout(this.gd, { width: w }).then(() => this.measure());
  }

  // ── Reading ──
  scale(t) { return t.yaxis === 'y2' && this.ya2 ? this.ya2 : this.ya; }
  points() {                                                    // every point that can be read, in pixels
    const out = [], { xa } = this;
    this.gd.calcdata.forEach((cd, i) => {
      const t = this.gd._fullData[i], ya = this.scale(t);
      if (!cd.length || t.visible !== true) return;
      const name = this.gd.data[i].name || '', template = t.hovertemplate || '';
      const label = (a, v) => a.type === 'category' ? a._categories[Math.round(v)] : v;
      if (t.type === 'heatmap') {
        const z = cd[0].z;
        z.forEach((row, r) => row.forEach((v, c) => v == null || isNaN(v) || out.push({ i, kind: 'cell', px: xa.c2p(c), py: ya.c2p(r), head: `${label(ya, r)} and ${label(xa, c)}`, text: number(v, '.2f'), colour: INK })));
      } else if (t.type === 'bar') {
        const flat = t.orientation === 'h';
        cd.forEach((d, k) => {
          if (d.s === undefined || isNaN(d.s)) return;
          const colour = Array.isArray(t.marker.color) ? t.marker.color[k] : t.marker.color, end = (d.b || 0) + d.s, shown = Array.isArray(t.text) ? t.text[k] : null;
          out.push({ i, kind: 'bar', x: flat ? end : d.p, px: xa.c2p(flat ? end : d.p), py: ya.c2p(flat ? d.p : end), head: flat ? label(ya, d.p) : null,
            name: /<extra><\/extra>/.test(template) || t.hoverinfo === 'skip' ? '' : name, text: shown ?? filled(template || '%{y}', { x: label(xa, d.p), y: d.s }), colour: colour === RULE ? INK : colour });
        });
      } else if (t.hoverinfo !== 'skip') {
        const drawn = t.mode.includes('lines') && this.how.read !== 'near', marks = [];
        cd.forEach((d, k) => {
          if (d.x === undefined || d.y === undefined || isNaN(d.x) || isNaN(d.y)) return;
          const words = Array.isArray(t.text) ? t.text[k] : '';
          marks.push({ i, kind: drawn ? 'line' : 'mark', x: d.x, px: xa.c2p(d.x), py: ya.c2p(d.y), name, text: '', colour: drawn ? t.line.color : t.marker.color,
            say: () => template.includes('%{y') ? filled(template, { x: label(xa, d.x), y: d.y, text: words }) : number(d.y, ya.hoverformat || this.how.format) });
        });
        out.push(...marks);
      }
    });
    return out;
  }
  read(x, y) {
    if (!this.xa) return;
    const px = Math.min(Math.max(x - this.off.x, 0), this.off.w), py = Math.min(Math.max(y, 0), this.off.h);
    const seen = (this.seen ||= this.points()).filter((p) => p.px >= -1 && p.px <= this.off.w + 1 && (this.lines || (p.py >= -1 && p.py <= this.off.h + 1)));
    if (!seen.length) return;
    const nearest = (list, far) => list.reduce((a, b) => far(b) < far(a) ? b : a);
    let hits, lead;
    if (this.flat || seen.every((p) => p.kind === 'mark'))
      hits = [nearest(seen, seen[0].kind === 'bar' ? (p) => Math.abs(p.py - py) : (p) => (p.px - px) ** 2 + (p.py - py) ** 2)];
    else {
      const across = (p) => Math.abs(p.px - px), main = seen.filter((p) => p.kind !== 'mark'), first = nearest(main, across), step = this.step ||= this.spacing(main);
      const groups = new Map();
      for (const p of seen) groups.has(p.i) ? groups.get(p.i).push(p) : groups.set(p.i, [p]);
      hits = [...groups.values()].map((g) => nearest(g, (p) => Math.abs(p.px - first.px))).filter((p) => Math.abs(p.px - first.px) <= (p.kind === 'mark' ? 9 : Math.max(step * 0.6, 1.5)));
      hits.sort((a, b) => a.i - b.i);
      lead = first;
    }
    this.mark(hits, lead || hits[0], px);
  }
  spacing(points) {                                             // the usual gap between neighbours on a line, so a line that has ended isn't read
    const one = points.filter((p) => p.i === points[0].i), gaps = one.slice(1).map((p, k) => p.px - one[k].px).sort((a, b) => a - b);
    return gaps[gaps.length >> 1] || 0;
  }
  head(p) {
    if (p.head != null) return p.head;
    const { xa } = this;
    if (this.how.heads) return this.how.heads[Math.round(p.x)] ?? '';
    if (xa.type === 'date') {
      const same = this.gd.calcdata[p.i] || [], small = same.length > 1 && Math.abs(same[1].x - same[0].x) < DAY * 0.8 || same.length > 2 && Math.abs(same[2].x - same[1].x) < DAY * 0.8;
      return when(p.x, small ? { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' } : { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' });
    }
    if (xa.type === 'category') return xa._categories[Math.round(p.x)];
    if (this.how.x) return this.how.x.replace('{}', plain(p.x));
    const title = this.gd.layout.xaxis?.title?.text;            // xa.title has a placeholder when there isn't one
    const k = (xa.tickvals || []).findIndex((v) => +v === p.x);
    if (k >= 0 && xa.ticktext?.[k]) return String(xa.ticktext[k]);
    return `${title ? title + ': ' : ''}${plain(p.x)}`;
  }
  mark(hits, at, finger) {
    const { off } = this, el = (tag, attributes) => { const e = document.createElementNS(SVG, tag); for (const k in attributes) e.setAttribute(k, attributes[k]); return e; };
    this.ink.replaceChildren();
    if (!this.flat && at.kind !== 'mark') this.ink.append(el('line', { x1: off.x + at.px, x2: off.x + at.px, y1: 0, y2: off.h, stroke: RULE, 'stroke-width': 1 }));
    for (const p of hits) if (p.py >= -4 && p.py <= off.h + 4) this.ink.append(el('circle', { cx: off.x + p.px, cy: p.py, r: 4.5, fill: p.colour || INK, stroke: '#000', 'stroke-width': 1.5 }));
    const row = (tag, text, colour) => { const e = document.createElement(tag); e.textContent = text; if (colour) e.style.color = colour; return e; };
    const words = at.say?.().split('<br>') || [];               // a scatter's dots say everything themselves, name first
    if (words.length > 1) { this.place([row('b', words[0]), ...words.slice(1).map((w) => row('div', w))], finger); return; }
    const lines = [row('b', this.head(at))];
    for (const p of hits.slice(0, 8)) {
      const line = document.createElement('div');
      if (p.name) line.append(row('i', '●', p.colour), row('span', p.name));
      line.append(row('em', p.say ? p.say() : p.text)); lines.push(line);
    }
    this.place(lines, finger);
  }
  place(lines, finger) {
    const { off } = this;
    this.card.replaceChildren(...lines); this.card.hidden = false;
    const right = finger > off.w / 2;                           // on the other side from the finger
    Object.assign(this.card.style, right ? { left: off.x + 4 + 'px', right: 'auto' } : { right: this.width - off.x - off.w + 4 + 'px', left: 'auto' });
  }
  clear() { this.ink.replaceChildren(); this.card.hidden = true; this.seen = this.step = null; }

  // ── Zooming ──
  now() { return { x: this.xa.range.map((v) => this.xa.r2l(v)), y: this.ya.range.map((v) => this.ya.r2l(v)) }; }
  stretch(start, whole, scale, from, to) {                       // the value under `from` ends up under `to`. Both are 0 to 1 across the axis
    const all = whole[1] - whole[0], span = Math.sign(all) * Math.min(Math.max(Math.abs((start[1] - start[0]) * scale), Math.abs(all) * this.closest), Math.abs(all));
    let a = start[0] + (start[1] - start[0]) * from - span * to;
    const low = Math.min(whole[0], whole[1] - span), high = Math.max(whole[0], whole[1] - span);
    a = Math.min(Math.max(a, low), high);
    return [a, a + span];
  }
  zoom(start, scale, from, to) {
    const next = { x: this.stretch(start.x, this.first.x, scale, from.x, to.x) };
    if (this.both) next.y = this.stretch(start.y, this.first.y, scale, from.y, to.y);
    this.want = next;
    if (this.busy) return;
    this.busy = true;
    requestAnimationFrame(async () => {
      while (this.want) { const go = this.want; this.want = null; await this.apply(go); }
      this.busy = false;
    });
  }
  async apply({ x, y }) {
    const { first, xa, ya } = this, same = (a, b) => Math.abs((a[1] - a[0]) / (b[1] - b[0])) > 0.995;
    this.zoomed = !same(x, first.x) || !!(y && !same(y, first.y));
    if (!this.zoomed) { x = first.x; y = first.y; }
    else if (!this.both) y = this.lines ? this.refit(x) : first.y;
    const back = (a, r) => r.map((v) => a.l2r(v));
    const ranges = { 'xaxis.range': back(xa, x), 'yaxis.range': back(ya, y) };
    if (this.ya2) ranges['yaxis2.range'] = back(this.ya2, this.zoomed && this.lines ? this.refit(x, this.ya2, first.y2) : first.y2);
    await this.P.relayout(this.gd, ranges);
    this.back.hidden = !this.zoomed; this.clear(); this.measure();
  }
  refit([a, b], axis = this.ya, otherwise = this.first.y) {
    let low = Infinity, high = -Infinity;
    this.gd.calcdata.forEach((cd, i) => {
      const t = this.gd._fullData[i];
      if (t.type !== 'scatter' || t.visible !== true || this.scale(t) !== axis) return;
      cd.forEach((d, k) => {
        const near = cd[k + 1]?.x >= a && cd[k - 1]?.x <= b;    // one either side, so the line runs off the edge properly
        if (d.y === undefined || isNaN(d.y) || !((d.x >= a && d.x <= b) || near)) return;
        const v = axis.c2l(d.y); low = Math.min(low, v); high = Math.max(high, v);
      });
    });
    if (low > high) return otherwise;
    const pad = (high - low || Math.abs(high) * 0.02 || 1) * 0.08;
    return [low - pad, high + pad];
  }
  whole() { if (this.first) { this.want = null; this.apply({ x: this.first.x, y: this.first.y }); } }

  // ── Fingers and mouse ──
  listen() {
    const t = this.top, quiet = { passive: false };
    const spot = (e) => { const r = t.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    const share = ([x, y]) => ({ x: (x - this.off.x) / this.off.w, y: 1 - y / this.off.h });
    let start, timer, reading = false, pinch = null, tapped = 0, last;
    const two = (e) => { const a = spot(e.touches[0]), b = spot(e.touches[1]); return { far: Math.hypot(a[0] - b[0], a[1] - b[1]), mid: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2] }; };
    t.addEventListener('touchstart', (e) => {
      if (!this.first) return;
      clearTimeout(timer);
      if (e.touches.length === 2) {
        e.preventDefault(); reading = false; start = null; this.clear();
        const p = two(e); pinch = { far: Math.max(p.far, 10), at: share(p.mid), from: this.now() };
      } else if (e.touches.length === 1) {
        start = last = spot(e.touches[0]); start.at = e.timeStamp;
        timer = setTimeout(() => { reading = true; this.read(...last); }, HOLD);
      }
    }, quiet);
    t.addEventListener('touchmove', (e) => {
      if (pinch) {
        if (e.touches.length < 2) return;
        e.preventDefault(); const p = two(e); this.zoom(pinch.from, pinch.far / Math.max(p.far, 10), pinch.at, share(p.mid)); return;
      }
      if (!start) return;
      last = spot(e.touches[0]);
      if (!reading) {
        const dx = Math.abs(last[0] - start[0]), dy = Math.abs(last[1] - start[1]);
        if (Math.max(dx, dy) < SLOP) return;
        clearTimeout(timer);
        if (dy >= dx) { start = null; return; }                 // moving up or down first means scroll the page
        reading = true;
      }
      if (e.cancelable) e.preventDefault();
      this.read(...last);
    }, quiet);
    const done = (e) => {
      clearTimeout(timer);
      if (e.touches.length) { if (pinch) { start = null; } return; }
      const quick = start && !reading && !pinch && e.type === 'touchend' && e.timeStamp - start.at < 300;
      if (quick) {
        if (e.timeStamp - tapped < 350) { tapped = 0; this.whole(); e.preventDefault(); }
        else { tapped = e.timeStamp; if (this.card.hidden) this.read(...start); else this.clear(); }      // one tap reads too, and stays until the next
      } else if (!pinch && reading) this.clear();
      reading = false; pinch = null; start = null;
    };
    t.addEventListener('touchend', done, quiet); t.addEventListener('touchcancel', done);
    for (const name of ['gesturestart', 'gesturechange', 'contextmenu']) t.addEventListener(name, (e) => { if (name !== 'contextmenu' || reading) e.preventDefault(); }, quiet);

    let drag = null;
    const mouse = (f) => (e) => { if (e.pointerType === 'mouse' && this.first) f(e); };
    t.addEventListener('pointerdown', mouse((e) => { if (e.button === 0 && this.zoomed) { drag = { at: share(spot(e)), from: this.now() }; t.setPointerCapture(e.pointerId); this.clear(); } }));
    t.addEventListener('pointermove', mouse((e) => drag ? this.zoom(drag.from, 1, drag.at, share(spot(e))) : this.read(...spot(e))));
    t.addEventListener('pointerup', mouse(() => { drag = null; }));
    t.addEventListener('pointerleave', mouse(() => { if (!drag) this.clear(); }));
    t.addEventListener('dblclick', () => this.whole());
    t.addEventListener('wheel', (e) => {                        // a pinch on a trackpad arrives as ctrl and scroll. A plain scroll still moves the page
      if (!e.ctrlKey || !this.first) return;
      e.preventDefault(); const at = share(spot(e)), from = this.want ? { ...this.now(), ...this.want } : this.now();
      this.zoom(from, Math.exp(Math.min(Math.max(e.deltaY, -40), 40) / 90), at, at);
    }, quiet);
  }
  gone() { this.sizes.disconnect(); if (this.P) this.P.purge(this.gd); this.box.remove(); }
}

const charts = new WeakMap();
export default function ({ data, parentElement }) {
  if (!charts.has(parentElement)) charts.set(parentElement, new Chart(parentElement));
  const chart = charts.get(parentElement);
  chart.show(data);
  return () => setTimeout(() => { if (!parentElement.isConnected) { chart.gone(); charts.delete(parentElement); } }, 0);
}
