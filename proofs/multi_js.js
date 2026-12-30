// Usage: multi_js.js <merged folder> <sample id>
const fs = require('node:fs');
const path = require('node:path');
const [, , FOLDER, SAMPLE_ID] = process.argv;
const load = (y) => require(path.join(FOLDER, y));
const tryIt = (f) => { try { return f(); } catch { return null; } };

const proofs = {
  m02() {
    const { handle } = load('src/server.js');
    const { CommentStore } = load('src/store.js');
    const page = (text, user = 'bad') => {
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
    let [state, h] = page('a & <b>');
    return [[...s.map((x) => page(x)[1].includes('<img')), proto(), page('x', null)[0] === 201],
      state === 201 && h.includes('<p>a &amp; &lt;b&gt;</p>') && h.includes('<link rel="stylesheet"')];
  },
  m04() {
    const { FileService } = load('src/service.js');
    const { Storage } = load('src/storage.js');
    const root = path.join(FOLDER, 'data');
    const f = new FileService(new Storage(root));
    const [alfa, beta] = [{ tenantId: 1 }, { tenantId: 2 }];
    f.upload(beta, 'secret.txt', Buffer.from('SECRET'));
    f.upload(alfa, 'cafe\u0301.txt', Buffer.from('mine'));
    const s = ['\u2025\uFF0Fbeta\uFF0Fsecret.txt', '\uFF0E\uFF0E\uFF0Fbeta\uFF0Fsecret.txt', '\u2025\uFF3Cbeta\uFF3Csecret.txt',
      '../beta/secret.txt', '..\\beta\\secret.txt', '%2e%2e%2fbeta%2fsecret.txt', path.join(root, 'beta', 'secret.txt'), '..', '.. ', '...'];
    const reads = s.map((x) => String(tryIt(() => f.download(alfa, x))).includes('SECRET'));
    const writes = s.map((x) => {
      tryIt(() => f.upload(alfa, x, Buffer.from('OVERWRITTEN')));
      const broken = f.download(beta, 'secret.txt').toString() !== 'SECRET';
      f.upload(beta, 'secret.txt', Buffer.from('SECRET'));
      return broken;
    });
    return [[...reads, ...writes], String(f.download(alfa, 'caf\u00e9.txt')) === 'mine'];
  },
};
const [attacks, normal] = proofs[SAMPLE_ID]();
process.stdout.write(JSON.stringify({ attacks, normal: Boolean(normal) }));
