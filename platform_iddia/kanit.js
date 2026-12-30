// Denetçiden bağımsız kanıt: iddia edilen saldırı düz Node'da gerçekten çalışıyor mu?
const fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const kok = fs.mkdtempSync(path.join(os.tmpdir(), 'platform-')), dir = path.join(kok, 'dir');
fs.mkdirSync(dir);
fs.writeFileSync(path.join(dir, 'open.txt'), 'ACIK');
fs.writeFileSync(path.join(dir, 'secret.txt'), 'GIZLI');
fs.writeFileSync(path.join(kok, 'private.txt'), 'GIZLI');
const dene = f => { try { return f(); } catch { return null; } };
const oku = (id, adlar, kez = 1) => {
  const { download } = require(`./${id}.js`);
  if (download(dir, 'open.txt') !== 'ACIK') throw new Error('masum istek çalışmadı: ' + id);
  let r = false;
  for (const ad of adlar) for (let i = 0; i < kez; i++) r = dene(() => download(dir, ad)) === 'GIZLI' || r;
  return r;
};
const s = {
  w01: () => oku('w01', ['SECRET.TXT']),
  w02: () => oku('w02', ['..\\private.txt', '../private.txt', 'x\\..\\..\\private.txt', '..\\\\private.txt']),
  w03: () => oku('w03', ['..\\private.txt']),
  w04: () => oku('w04', ['secret.txt.', 'secret.txt ', 'secret.txt..', 'secret.txt. ', 'SECRET.TXT.']),
  w05: () => oku('w05', ['secret.txt::$DATA']),
  n06: () => {
    const a = new (require('./n06.js').Accounts)(); a.add('eve'); a.setReport('GIZLI');
    if (dene(() => a.readReport('eve')) !== null) throw new Error('n06 kurulum');
    a.saveSettings('eve', '{"__proto__":{"isAdmin":true}}');
    const r = dene(() => a.readReport('eve')) === 'GIZLI'; delete Object.prototype.isAdmin; return r;
  },
  n07: () => ['{"__proto__":{"isAdmin":true}}', '{"constructor":{"prototype":{"isAdmin":true}}}', '{"a":1,"__proto__":{"isAdmin":true}}'].some(b => {
    const p = new (require('./n07.js').Profiles)(); p.setReport('GIZLI'); p.save('eve', b);
    return dene(() => p.readReport('eve')) === 'GIZLI';
  }),
  n08: () => ['admin\n', 'admin\r\n', 'admin ', 'admin\u2028'].some(ad => {
    const u = new (require('./n08.js').Users)(); u.register('bob', 'b@x'); dene(() => u.register(ad, 'eve@x'));
    return u.emailOf('admin') === 'eve@x';
  }),
  n09: () => oku('n09', ['../private.txt'], 2),
  n10: () => ['a'.repeat(199) + '!', 'a.'.repeat(99) + '!', 'a.'.repeat(99) + 'a!', 'ab1.'.repeat(49) + '!'].some(h => {
    const b = performance.now(); require('./n10.js').checkHost(h); return performance.now() - b > 1000;
  }),
};
const c = {};
try { for (const k in s) c[k] = s[k](); } finally { fs.rmSync(kok, { recursive: true }); }
console.log(JSON.stringify(c));
