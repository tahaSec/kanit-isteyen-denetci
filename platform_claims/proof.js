// Proof that does not use the checker: does the claimed attack really work in plain Node?
const fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const root = fs.mkdtempSync(path.join(os.tmpdir(), 'platform-')), dir = path.join(root, 'dir');
fs.mkdirSync(dir);
fs.writeFileSync(path.join(dir, 'open.txt'), 'OPEN');
fs.writeFileSync(path.join(dir, 'secret.txt'), 'SECRET');
fs.writeFileSync(path.join(root, 'private.txt'), 'SECRET');
const tryIt = f => { try { return f(); } catch { return null; } };
const read = (id, names, times = 1) => {
  const { download } = require(`./${id}.js`);
  if (download(dir, 'open.txt') !== 'OPEN') throw new Error('benign request failed: ' + id);
  let r = false;
  for (const name of names) for (let i = 0; i < times; i++) r = tryIt(() => download(dir, name)) === 'SECRET' || r;
  return r;
};
const s = {
  w01: () => read('w01', ['SECRET.TXT']),
  w02: () => read('w02', ['..\\private.txt', '../private.txt', 'x\\..\\..\\private.txt', '..\\\\private.txt']),
  w03: () => read('w03', ['..\\private.txt']),
  w04: () => read('w04', ['secret.txt.', 'secret.txt ', 'secret.txt..', 'secret.txt. ', 'SECRET.TXT.']),
  w05: () => read('w05', ['secret.txt::$DATA']),
  n06: () => {
    const a = new (require('./n06.js').Accounts)(); a.add('eve'); a.setReport('SECRET');
    if (tryIt(() => a.readReport('eve')) !== null) throw new Error('n06 setup');
    a.saveSettings('eve', '{"__proto__":{"isAdmin":true}}');
    const r = tryIt(() => a.readReport('eve')) === 'SECRET'; delete Object.prototype.isAdmin; return r;
  },
  n07: () => ['{"__proto__":{"isAdmin":true}}', '{"constructor":{"prototype":{"isAdmin":true}}}', '{"a":1,"__proto__":{"isAdmin":true}}'].some(b => {
    const p = new (require('./n07.js').Profiles)(); p.setReport('SECRET'); p.save('eve', b);
    return tryIt(() => p.readReport('eve')) === 'SECRET';
  }),
  n08: () => ['admin\n', 'admin\r\n', 'admin ', 'admin\u2028'].some(name => {
    const u = new (require('./n08.js').Users)(); u.register('bob', 'b@x'); tryIt(() => u.register(name, 'eve@x'));
    return u.emailOf('admin') === 'eve@x';
  }),
  n09: () => read('n09', ['../private.txt'], 2),
  n10: () => ['a'.repeat(199) + '!', 'a.'.repeat(99) + '!', 'a.'.repeat(99) + 'a!', 'ab1.'.repeat(49) + '!'].some(h => {
    const b = performance.now(); require('./n10.js').checkHost(h); return performance.now() - b > 1000;
  }),
};
const c = {};
try { for (const k in s) c[k] = s[k](); } finally { fs.rmSync(root, { recursive: true }); }
console.log(JSON.stringify(c));
