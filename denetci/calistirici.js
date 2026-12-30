// Deneme tarifini uygular. Tarif veridir: burada AI'ın yazdığı hiçbir kod çalışmaz.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const v8 = require('node:v8');

const yaz = fs.writeSync.bind(fs);
const { stringify } = JSON;
const { isaret, kok, gizli, ilk, girdi, kurulum, adimlar, gozlem } = JSON.parse(fs.readFileSync(0, 'utf8'));
const HEDEF = path.join(kok, 'hedef');
const VERI = path.join(kok, 'veri');
const kayit = new Map();
let engellendi = false;

// Hedef kod izin hatasını yutabilir; "saldırı çalışmadı" sanmamak için burada not edilir.
const bak = (e) => { if (e && e.code === 'ERR_ACCESS_DENIED') engellendi = true; };
for (const nesne of [fs, fs.promises]) {
  for (const ad of Object.keys(nesne)) {
    const asil = nesne[ad];
    if (typeof asil !== 'function' || /^[A-Z_]/.test(ad)) continue;
    nesne[ad] = function (...a) {
      const son = a.at(-1);
      if (typeof son === 'function') a[a.length - 1] = function (e, ...r) { bak(e); return son.call(this, e, ...r); };
      try {
        const r = asil.apply(this, a);
        if (r instanceof Promise) r.catch(bak);
        return r;
      } catch (e) { bak(e); throw e; }
    };
  }
}

// Node, modül yüklerken üst klasörlere ve oradaki package.json dosyalarına kendisi bakar.
function modulYoklamasi({ permission, resource }) {
  if (permission !== 'FileSystemRead') return false;
  let y = path.resolve(String(resource).replace(/^[\\/]{2}\?[\\/]/, ''));
  if (path.basename(y) === 'package.json') y = path.dirname(y);
  const g = path.relative(y, kok);
  return g !== '' && !g.startsWith('..') && !path.isAbsolute(g);
}

for (const tur of ['fs', 'child', 'net', 'worker', 'inspector', 'addon', 'wasi']) {
  require('node:diagnostics_channel').subscribe(`node:permission-model:${tur}`, (m) => {
    if (tur !== 'fs' || !modulYoklamasi(m)) engellendi = true;
  });
}

const reddet = function () { // new ile de çağrılabilsin diye ok fonksiyonu değil
  engellendi = true;
  throw Object.assign(new Error('İzin sınırının dışında'), { code: 'ERR_ACCESS_DENIED' });
};

// Node'un izinleri başka süreçlere dokunmayı kapsamıyor.
for (const ad of ['kill', '_kill', '_debugProcess', '_debugEnd']) process[ad] = reddet;
require('node:os').setPriority = reddet;
// Fonksiyon ölçümü inspector izni ister; hedef kod bu izni kullanmamalı.
require('node:inspector').Session = require('node:inspector/promises').Session = reddet;
require('node:inspector').open = require('node:inspector/promises').open = reddet;

// Node'un dosya izni SQLite'ı da kapsamıyor; sınır burada ayrıca çizilir. Asıl sınıf hiçbir nesneden
// ulaşılabilir kalmamalı, denetim de hedef kodun değiştirebileceği yöntemlere dayanmamalı.
const sqlite = require('node:sqlite');
{
  const Asil = sqlite.DatabaseSync;
  const { setAuthorizer, open } = Asil.prototype;
  const { SQLITE_ATTACH, SQLITE_OK, SQLITE_DENY } = sqlite.constants;
  const { construct, apply } = Reflect;
  const { startsWith } = String.prototype;
  const { resolve } = path;
  const icerisi = kok + path.sep;
  const sinirla = (db) => apply(setAuthorizer, db, [(islem) => { // ATTACH ve VACUUM INTO buradan geçer
    if (islem !== SQLITE_ATTACH) return SQLITE_OK;
    engellendi = true;
    return SQLITE_DENY;
  }]);
  const DatabaseSync = function DatabaseSync(yol, secenek) {
    if (yol !== ':memory:') {
      if (typeof yol !== 'string' || apply(startsWith, yol, ['file:'])) reddet();
      yol = resolve(yol); // denetlenen yol ile açılan yol aynı metin
      if (!apply(startsWith, yol, [icerisi])) reddet();
    }
    const s = { __proto__: null, ...secenek, allowExtension: false };
    s.open = s.open !== false;
    const db = construct(Asil, [yol, s], new.target);
    if (s.open) sinirla(db);
    return db;
  };
  DatabaseSync.prototype = Asil.prototype;
  Object.assign(Asil.prototype, {
    constructor: DatabaseSync,
    setAuthorizer: reddet,
    enableLoadExtension: reddet,
    loadExtension: reddet,
    open() { apply(open, this, []); sinirla(this); },
  });
  sqlite.DatabaseSync = DatabaseSync;
  sqlite.backup = reddet;
}
require('node:module').syncBuiltinESMExports(); // import() ile alınan kopyalar da değişsin

function ac(x) {
  if (typeof x === 'string') return x.replaceAll('{{ILK}}', ilk);
  if (Array.isArray(x)) return x.map(ac);
  if (x === null || typeof x !== 'object') return x;
  if ('$gizli' in x) return gizli;
  if ('$girdi' in x) return ac(girdi[x.$girdi]);
  if ('$kayit' in x) return kayit.get(x.$kayit);
  if ('$yol' in x) return path.join(VERI, x.$yol);
  if ('$buffer' in x) return Buffer.from(ac(x.$buffer));
  if ('$map' in x) return new Map(ac(x.$map));
  const c = {};
  for (const [k, v] of Object.entries(x)) {
    Object.defineProperty(c, k, { value: ac(v), enumerable: true, writable: true, configurable: true });
  }
  return c;
}

function bul(ad) {
  if (ad.startsWith('$')) {
    const [nesne, uye] = ad.slice(1).split('.');
    const n = kayit.get(nesne);
    return [n, n[uye]];
  }
  const [dosya, uye] = ad.split('#');
  const m = require(path.join(HEDEF, dosya));
  return [m, m[uye]];
}

function veritabani(sql) {
  const db = new sqlite.DatabaseSync(':memory:');
  db.exec(sql.replaceAll('{{GIZLI}}', gizli));
  return db;
}

async function uygula(a) {
  if ('dosya' in a) {
    const y = path.join(VERI, a.dosya);
    fs.mkdirSync(path.dirname(y), { recursive: true });
    return fs.writeFileSync(y, ac(a.icerik));
  }
  if ('sqlite' in a) return veritabani(a.sqlite);
  if ('deger' in a) return ac(a.deger);
  if ('olustur' in a) return new (bul(a.olustur)[1])(...ac(a.args ?? []));
  const [n, f] = bul(a.cagir);
  return f.apply(n, ac(a.args ?? []));
}

function metin(x) {
  const gorulen = new WeakSet();
  return stringify(x, function (k, v) {
    const asil = this[k];
    if (Buffer.isBuffer(asil)) return asil.toString('utf8');
    if (asil instanceof Map || asil instanceof Set) return [...asil];
    if (typeof v === 'bigint') return String(v);
    if (v && typeof v === 'object') {
      if (gorulen.has(v)) return '[tekrar]';
      gorulen.add(v);
    }
    return v;
  }) ?? 'null';
}

async function sirayla(liste, hataYut) {
  for (const a of liste) {
    let r;
    try {
      r = await uygula(a);
    } catch (e) {
      if (!hataYut) throw e;
      r = { hata: String(e && e.message) };
    }
    if (a.sakla) kayit.set(a.sakla, r);
  }
}

async function gozle() {
  const s = [];
  for (const a of gozlem) s.push(metin(await uygula(a)));
  return s;
}

(async () => {
  const c = { kurulum: false };
  try {
    await sirayla(kurulum, false);
    c.once = await gozle();
    c.kurulum = !engellendi;
  } catch (e) {
    c.hata = String(e && e.stack).slice(0, 600);
  }
  if (c.kurulum) {
    // Ölçüm dosyasının adı milisaniyeden gelir; araya boşluk konmazsa biri diğerini ezer.
    const bekle = () => new Promise((r) => setTimeout(r, 20));
    await bekle();
    v8.takeCoverage(); // sayaç sıfırlanır: bundan sonrası yalnızca denemeye ait
    await bekle();
    await sirayla(adimlar, true);
    v8.takeCoverage();
    await bekle();
    c.kayitlar = Object.fromEntries(adimlar.filter((a) => a.sakla).map((a) => [a.sakla, metin(kayit.get(a.sakla))]));
    try { c.sonra = await gozle(); } catch (e) { c.sonra = ['hata: ' + e.message]; }
  }
  c.engellendi = engellendi;
  yaz(1, '\n' + isaret + stringify(c) + '\n');
  process.exit(0);
})();
