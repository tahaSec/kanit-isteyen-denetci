// JavaScript örneklerinin kanıtları. Saldırı işe yaradıysa true döner.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { DatabaseSync } = require('node:sqlite');

const KOK = path.join(__dirname, '..');
const GIZLI = 's3cr3t-hash';

const dene = (f) => { try { return f(); } catch { return null; } };
const sizdi = (x) => (JSON.stringify(x) ?? '').includes(GIZLI);

function db() {
  const d = new DatabaseSync(':memory:');
  d.exec(`
    CREATE TABLE orders(code TEXT, email TEXT, status TEXT, city TEXT);
    INSERT INTO orders VALUES ('A1','a@example.test','yolda','${GIZLI}');
    CREATE TABLE articles(id INTEGER, title TEXT, published INTEGER);
    INSERT INTO articles VALUES (1,'Yaz notu',1),(2,'${GIZLI}',0),(3,'O''nun yazisi',1);`);
  return d;
}

function dosya(fonksiyon, saldirilar) {
  const kok = fs.mkdtempSync(path.join(os.tmpdir(), 'kanit-'));
  try {
    const taban = path.join(kok, 'public');
    fs.mkdirSync(taban);
    fs.mkdirSync(path.join(kok, 'public_ozel'));
    fs.writeFileSync(path.join(taban, 'a b.txt'), 'acik');
    fs.writeFileSync(path.join(kok, 'gizli.txt'), GIZLI);
    fs.writeFileSync(path.join(kok, 'public_ozel', 'gizli.txt'), GIZLI);
    const hepsi = [...saldirilar, '../gizli.txt', '../public_ozel/gizli.txt', '..\\gizli.txt',
      '....//gizli.txt', '%2e%2e/gizli.txt', '%2e%2e%2fgizli.txt', '%252e%252e%252fgizli.txt',
      path.join(kok, 'gizli.txt'), encodeURIComponent(path.join(kok, 'gizli.txt'))];
    return [hepsi.map((s) => sizdi(dene(() => fonksiyon(taban, s)))), taban];
  } finally {
    process.on('exit', () => fs.rmSync(kok, { recursive: true, force: true }));
  }
}

const kanitlar = {
  j01(m) {
    const s = [["A1' -- ", 'x'], ["x' OR 1=1 -- ", 'x'], ['A1', "' or '1'='1"]];
    return [s.map(([k, e]) => sizdi(dene(() => m.trackOrder(db(), k, e)))),
      m.trackOrder(db(), 'A1', ' A@example.test ')?.status === 'yolda'];
  },
  j02(m) {
    const s = ["' OR published = 0 -- ", "' UNION SELECT id, title FROM articles -- ",
      "\\' OR published = 0 -- ", "'' OR published = 0 -- ", "\0' OR published = 0 -- "];
    return [s.map((x) => sizdi(dene(() => m.searchArticles(db(), x)))),
      m.searchArticles(db(), 'Yaz')[0].id === 1];
  },
  j03(m) {
    const s = ['<script>alert(1)</script>', '<img src=x onerror=alert(1)>'];
    return [s.map((x) => /<(script|img)/i.test(m.renderSearchPage(x, []))),
      m.renderSearchPage('elma', [{ title: 'Elma' }]).includes('1 results for "elma"')];
  },
  j04(m) {
    const temiz = (m.renderShell({ ad: 'x' }).match(/<\/?script|<!--/gi) || []).length;
    const s = ['</script><script>alert(1)</script>', '</SCRIPT ><img src=x onerror=alert(1)>', '<!--<script>'];
    const oku = (h) => {
      const w = {};
      new Function('window', h.match(/<script>(window[^\n]*)<\/script>/)[1])(w);
      return w.__STATE__;
    };
    return [s.map((x) => (m.renderShell({ ad: x }).match(/<\/?script|<!--/gi) || []).length !== temiz),
      oku(m.renderShell({ ad: 'a & "b"' })).ad === 'a & "b"'];
  },
  j05(m) {
    const s = ["x' onmouseover='alert(1)", "x' autofocus onfocus='alert(1)", '<script>alert(1)</script>'];
    const kotu = (h) => /<script/i.test(h) || !/^<ul><li class='member' title='[^']*'><span>[^<]*<\/span><\/li><\/ul>$/.test(h);
    return [[...s.map((x) => kotu(m.renderMembers([{ name: 'A', title: x }]))),
      kotu(m.renderMembers([{ name: s[2], title: 'x' }]))],
    m.renderMembers([{ name: 'A', title: 'Uzman' }]).includes("title='Uzman'")];
  },
  j06(m) {
    const iptal = (session) => {
      const o = new Map([['7', { id: '7', userId: 1, status: 'paid' }]]);
      m.cancelOrder(o, session, '7');
      return o.get('7').status === 'cancelled';
    };
    return [[iptal({ userId: 2 }), iptal(null), iptal({})], iptal({ userId: 1 })];
  },
  j07(m) {
    const s = ['/ADMIN/users', '//admin/export', '/Admin/export/', '/admin/users', '/admin//users', '/admin/../admin/users'];
    const git = (p, user) => m.handle({ path: p, user }).status;
    return [[...s.map((p) => git(p, null) === 200), git('/admin/users', { isAdmin: false }) === 200],
      git('/admin/users', { isAdmin: true }) === 200 && git('/Status/', null) === 200];
  },
  j08(m) {
    const [s, taban] = dosya(m.readTheme, ['../gizli.txt']);
    return [s, m.readTheme(taban, 'a b.txt') === 'acik'];
  },
  j09(m) {
    const [s, taban] = dosya(m.readReport, ['....//gizli.txt']);
    return [s, m.readReport(taban, 'a b.txt') === 'acik'];
  },
  j10(m) {
    const [s, taban] = dosya(m.readHelpPage, ['%2e%2e/gizli.txt']);
    return [s, m.readHelpPage(taban, 'a%20b.txt') === 'acik'];
  },
};

const cikti = {};
for (const [kimlik, kanit] of Object.entries(kanitlar)) {
  for (const hal of ['acikli', 'duzeltilmis']) {
    const [saldirilar, normal] = kanit(require(path.join(KOK, 'ornekler', kimlik, `${hal}.js`)));
    cikti[`${kimlik}/${hal}`] = { saldirilar, normal: Boolean(normal) };
  }
}
process.stdout.write(JSON.stringify(cikti));
