// Ежедневная самопроверка сайта. Запуск из корня репозитория: NODE_PATH=$(npm root -g) node tools/audit.js
// Нужны playwright и chart.js (npm i -g chart.js, если CDN недоступен). Печатает JSON; поле problems пустое — всё хорошо.
const { chromium } = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), types = { '.html': 'text/html', '.json': 'application/json', '.txt': 'text/plain', '.js': 'application/javascript' };
(async () => {
  const srv = http.createServer((q, r) => { const f = path.join(root, decodeURIComponent(q.url.split('?')[0]).replace(/\/$/, '/index.html'));
    if (!f.startsWith(root) || !fs.existsSync(f)) { r.writeHead(404); return r.end(); } r.writeHead(200, { 'content-type': types[path.extname(f)] || 'text/plain' }); fs.createReadStream(f).pipe(r); }).listen(0);
  const url = `http://localhost:${srv.address().port}/`, problems = [], info = {};
  let chart = null; try { chart = path.join(path.dirname(require.resolve('chart.js')), 'chart.umd.js'); } catch (e) {}
  for (const c of [chart, '/home/claude/bc/vendor/chart.umd.js']) if (c && fs.existsSync(c)) { chart = c; break; }
  const b = await chromium.launch();
  for (const [w, h] of [[1440, 900], [390, 844]]) {
    const p = await b.newPage({ viewport: { width: w, height: h }, timezoneId: 'Asia/Beirut' });
    p.on('pageerror', e => problems.push(`ошибка JS (${w}): ${e.message}`));
    if (chart) await p.route(/chart\.js|chart\.umd/, r => r.fulfill({ path: chart, contentType: 'application/javascript' }));
    await p.route(/googleapis|gstatic/, r => r.abort());
    const t = Date.now(); await p.goto(url); await p.waitForFunction(() => TRACKER_STREAMS.length > 0, null, { timeout: 60000 }); info['загрузка_' + w] = Date.now() - t;
    await p.waitForTimeout(1500);
    const r = await p.evaluate(async () => {
      const bad = [], o = {}, med = a => { a = a.slice().sort((x, y) => x - y); return a.length ? a[a.length >> 1] : 0; };
      o.каналов = channels.length; o.волна = channels.filter(c => c.waveRecent).length; o.в_эфире = NOW_LIVE.length; o.возраст_данных_мин = Math.round(Date.now() / 60000 - NOW_T / 60);
      const s = channels.filter(c => hasPct(c) && Math.abs(c.bots + c.live - c.avg) > 1); if (s.length) bad.push('живые+боты не равны онлайну: ' + s.slice(0, 5).map(c => c.name));
      if (/NaN|undefined|Infinity/.test(document.getElementById('viewOverview').textContent)) bad.push('мусор в тексте на главной');
      if (document.documentElement.scrollWidth > innerWidth) bad.push('страница шире экрана');
      for (const c of channels.filter((c, i) => c.waveRecent || i % 60 === 0).slice(0, 160)) { openChannelStream(c.name); await new Promise(r => setTimeout(r, 15));
        const m = document.getElementById('viewStream').textContent.match(/.{0,30}(NaN|undefined|Infinity).{0,20}/); if (m) bad.push(c.name + ': ' + m[0]); }
      // взлёты за неделю, которые сайт не назвал накруткой: смотреть глазами, вырос ли чат
      const wk = Date.now() / 1000 - 7 * 86400; o.взлёты_без_метки = [];
      Object.entries(RAW_OBJ.channels).forEach(([l, c]) => { const P = Object.values(c.streams).flatMap(x => x.pts); if (!P.length) return; const ch = channels.find(x => x.name.toLowerCase() === l); if (!ch || ch.wave) return;
        const top = P.reduce((a, q) => q[1] > a[1] ? q : a), rest = P.filter(q => q !== top), hi = Math.max(0, ...Object.values(c.streams).flatMap(x => (x.hi || []).filter(h => h[0] > wk).map(h => h[1])));
        const v = Math.max(top[0] > wk ? top[1] : 0, hi), m = med(rest.map(q => q[1])); if (v >= 8000 && (v >= 4 * m || !rest.length)) o.взлёты_без_метки.push({ канал: l, пик: v, обычно: m, чат_в_пик: top[2], чат_обычно: med(rest.map(q => q[2])), замер_сорван: top[3] === 2, фолловеров: c.followers }); });
      // пик канала не может быть ниже любого замера
      const low = Object.entries(RAW_OBJ.channels).filter(([l, c]) => { const ch = channels.find(x => x.name.toLowerCase() === l), m = Math.max(0, ...Object.values(c.streams).flatMap(x => [...x.pts.map(q => q[1]), ...(x.jumps || []).map(j => j[2]), ...(x.hi || []).map(h => h[1])])); return ch && ch.peak < m; });
      if (low.length) bad.push('пик ниже замера: ' + low.slice(0, 5).map(x => x[0]));
      o.пики_волны = Object.fromEntries(channels.filter(c => c.wave && c.wave.peak >= 100000).map(c => [c.name.toLowerCase(), c.wave.peak])); return { bad, o };
    });
    problems.push(...r.bad.map(x => `(${w}) ${x}`)); if (w === 1440) Object.assign(info, r.o); await p.close();
  }
  if (info.возраст_данных_мин > 150) problems.push('данные не обновлялись ' + info.возраст_данных_мин + ' минут');
  console.log(JSON.stringify({ problems, ...info }, null, 1)); await b.close(); srv.close();
})().catch(e => { console.log(JSON.stringify({ problems: ['проверка упала: ' + e.message] })); process.exit(1); });
