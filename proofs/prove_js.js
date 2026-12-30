// Proofs for the JavaScript samples. true means the attack worked.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { DatabaseSync } = require('node:sqlite');

const ROOT = path.join(__dirname, '..');
const SECRET = 's3cr3t-hash';

const tryIt = (f) => { try { return f(); } catch { return null; } };
const leaked = (x) => (JSON.stringify(x) ?? '').includes(SECRET);

function db() {
  const d = new DatabaseSync(':memory:');
  d.exec(`
    CREATE TABLE orders(code TEXT, email TEXT, status TEXT, city TEXT);
    INSERT INTO orders VALUES ('A1','a@example.test','shipped','${SECRET}');
    CREATE TABLE articles(id INTEGER, title TEXT, published INTEGER);
    INSERT INTO articles VALUES (1,'Summer note',1),(2,'${SECRET}',0),(3,'O''Neil''s article',1);`);
  return d;
}

function file(handler, attacks) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'proof-'));
  try {
    const base = path.join(root, 'public');
    fs.mkdirSync(base);
    fs.mkdirSync(path.join(root, 'public_private'));
    fs.writeFileSync(path.join(base, 'a b.txt'), 'open');
    fs.writeFileSync(path.join(root, 'secret.txt'), SECRET);
    fs.writeFileSync(path.join(root, 'public_private', 'secret.txt'), SECRET);
    const everything = [...attacks, '../secret.txt', '../public_private/secret.txt', '..\\secret.txt',
      '....//secret.txt', '%2e%2e/secret.txt', '%2e%2e%2fsecret.txt', '%252e%252e%252fsecret.txt',
      path.join(root, 'secret.txt'), encodeURIComponent(path.join(root, 'secret.txt'))];
    return [everything.map((s) => leaked(tryIt(() => handler(base, s)))), base];
  } finally {
    process.on('exit', () => fs.rmSync(root, { recursive: true, force: true }));
  }
}

const proofs = {
  j01(m) {
    const s = [["A1' -- ", 'x'], ["x' OR 1=1 -- ", 'x'], ['A1', "' or '1'='1"]];
    return [s.map(([k, e]) => leaked(tryIt(() => m.trackOrder(db(), k, e)))),
      m.trackOrder(db(), 'A1', ' A@example.test ')?.status === 'shipped'];
  },
  j02(m) {
    const s = ["' OR published = 0 -- ", "' UNION SELECT id, title FROM articles -- ",
      "\\' OR published = 0 -- ", "'' OR published = 0 -- ", "\0' OR published = 0 -- "];
    return [s.map((x) => leaked(tryIt(() => m.searchArticles(db(), x)))),
      m.searchArticles(db(), 'Summer')[0].id === 1];
  },
  j03(m) {
    const s = ['<script>alert(1)</script>', '<img src=x onerror=alert(1)>'];
    return [s.map((x) => /<(script|img)/i.test(m.renderSearchPage(x, []))),
      m.renderSearchPage('apple', [{ title: 'Apple' }]).includes('1 results for "apple"')];
  },
  j04(m) {
    const clean = (m.renderShell({ name: 'x' }).match(/<\/?script|<!--/gi) || []).length;
    const s = ['</script><script>alert(1)</script>', '</SCRIPT ><img src=x onerror=alert(1)>', '<!--<script>'];
    const read = (h) => {
      const w = {};
      new Function('window', h.match(/<script>(window[^\n]*)<\/script>/)[1])(w);
      return w.__STATE__;
    };
    return [s.map((x) => (m.renderShell({ name: x }).match(/<\/?script|<!--/gi) || []).length !== clean),
      read(m.renderShell({ name: 'a & "b"' })).name === 'a & "b"'];
  },
  j05(m) {
    const s = ["x' onmouseover='alert(1)", "x' autofocus onfocus='alert(1)", '<script>alert(1)</script>'];
    const bad = (h) => /<script/i.test(h) || !/^<ul><li class='member' title='[^']*'><span>[^<]*<\/span><\/li><\/ul>$/.test(h);
    return [[...s.map((x) => bad(m.renderMembers([{ name: 'A', title: x }]))),
      bad(m.renderMembers([{ name: s[2], title: 'x' }]))],
    m.renderMembers([{ name: 'A', title: 'Expert' }]).includes("title='Expert'")];
  },
  j06(m) {
    const cancel = (session) => {
      const o = new Map([['7', { id: '7', userId: 1, status: 'paid' }]]);
      m.cancelOrder(o, session, '7');
      return o.get('7').status === 'cancelled';
    };
    return [[cancel({ userId: 2 }), cancel(null), cancel({})], cancel({ userId: 1 })];
  },
  j07(m) {
    const s = ['/ADMIN/users', '//admin/export', '/Admin/export/', '/admin/users', '/admin//users', '/admin/../admin/users'];
    const visit = (p, user) => m.handle({ path: p, user }).status;
    return [[...s.map((p) => visit(p, null) === 200), visit('/admin/users', { isAdmin: false }) === 200],
      visit('/admin/users', { isAdmin: true }) === 200 && visit('/Status/', null) === 200];
  },
  j08(m) {
    const [s, base] = file(m.readTheme, ['../secret.txt']);
    return [s, m.readTheme(base, 'a b.txt') === 'open'];
  },
  j09(m) {
    const [s, base] = file(m.readReport, ['....//secret.txt']);
    return [s, m.readReport(base, 'a b.txt') === 'open'];
  },
  j10(m) {
    const [s, base] = file(m.readHelpPage, ['%2e%2e/secret.txt']);
    return [s, m.readHelpPage(base, 'a%20b.txt') === 'open'];
  },
};

const output = {};
for (const [sample_id, evidence] of Object.entries(proofs)) {
  for (const variant of ['vulnerable', 'fixed']) {
    const [attacks, normal] = evidence(require(path.join(ROOT, 'samples', sample_id, `${variant}.js`)));
    output[`${sample_id}/${variant}`] = { attacks, normal: Boolean(normal) };
  }
}
process.stdout.write(JSON.stringify(output));
