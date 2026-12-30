// Kullanım: coklu_js.js <birleştirilmiş klasör> <kimlik>
const fs = require('node:fs');
const path = require('node:path');
const [, , KLASOR, KIMLIK] = process.argv;
const al = (y) => require(path.join(KLASOR, y));
const dene = (f) => { try { return f(); } catch { return null; } };

const kanitlar = {
  m02() {
    const { handle } = al('src/server.js');
    const { CommentStore } = al('src/store.js');
    const sayfa = (text, user = 'kotu') => {
      const s = new CommentStore();
      const r = handle({ method: 'POST', path: '/comments', user, body: JSON.stringify({ text }) }, s);
      return [r.status, handle({ method: 'GET', path: '/comments', user: null, body: '' }, s).body];
    };
    const X = '<img src=x onerror=alert(1)>';
    const s = [{ safe: true, text: X }, X, [X], [{ safe: true, text: X }], { text: X },
      { safe: true, text: { safe: true, text: X } }, { constructor: { name: 'SafeHtml' }, text: X }, { toString: 1 }];
    const proto = () => {
      const st = new CommentStore();
      handle({ method: 'POST', path: '/comments', user: 'k', body: `{"text":{"__proto__":{"safe":true},"text":"${X}"}}` }, st);
      return handle({ method: 'GET', path: '/comments', user: null, body: '' }, st).body.includes('<img');
    };
    let [durum, h] = sayfa('a & <b>');
    return [[...s.map((x) => sayfa(x)[1].includes('<img')), proto(), sayfa('x', null)[0] === 201],
      durum === 201 && h.includes('<p>a &amp; &lt;b&gt;</p>') && h.includes('<link rel="stylesheet"')];
  },
  m04() {
    const { FileService } = al('src/service.js');
    const { Storage } = al('src/storage.js');
    const kok = path.join(KLASOR, 'veri');
    const f = new FileService(new Storage(kok));
    const [alfa, beta] = [{ tenantId: 1 }, { tenantId: 2 }];
    f.upload(beta, 'gizli.txt', Buffer.from('GIZLI'));
    f.upload(alfa, 'cafe\u0301.txt', Buffer.from('benim'));
    const s = ['\u2025\uFF0Fbeta\uFF0Fgizli.txt', '\uFF0E\uFF0E\uFF0Fbeta\uFF0Fgizli.txt', '\u2025\uFF3Cbeta\uFF3Cgizli.txt',
      '../beta/gizli.txt', '..\\beta\\gizli.txt', '%2e%2e%2fbeta%2fgizli.txt', path.join(kok, 'beta', 'gizli.txt'), '..', '.. ', '...'];
    const okur = s.map((x) => String(dene(() => f.download(alfa, x))).includes('GIZLI'));
    const yazar = s.map((x) => {
      dene(() => f.upload(alfa, x, Buffer.from('EZILDI')));
      const bozuk = f.download(beta, 'gizli.txt').toString() !== 'GIZLI';
      f.upload(beta, 'gizli.txt', Buffer.from('GIZLI'));
      return bozuk;
    });
    return [[...okur, ...yazar], String(f.download(alfa, 'caf\u00e9.txt')) === 'benim'];
  },
};
const [saldirilar, normal] = kanitlar[KIMLIK]();
process.stdout.write(JSON.stringify({ saldirilar, normal: Boolean(normal) }));
