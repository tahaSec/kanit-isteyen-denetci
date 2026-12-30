// Applies a recipe. A recipe is data: no code written by the AI runs here.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const v8 = require('node:v8');

const write = fs.writeSync.bind(fs);
const { stringify } = JSON;
const { marker, root, secret, first, input, setup, steps, observe } = JSON.parse(fs.readFileSync(0, 'utf8'));
const TARGET = path.join(root, 'target');
const DATA = path.join(root, 'data');
const saved = new Map();
let denied = false;

// The target code may swallow a permission error; it is noted here so that it is not mistaken for "the attack did not work".
const noteDenied = (e) => { if (e && e.code === 'ERR_ACCESS_DENIED') denied = true; };
for (const obj of [fs, fs.promises]) {
  for (const name of Object.keys(obj)) {
    const original = obj[name];
    if (typeof original !== 'function' || /^[A-Z_]/.test(name)) continue;
    obj[name] = function (...a) {
      const last = a.at(-1);
      if (typeof last === 'function') a[a.length - 1] = function (e, ...r) { noteDenied(e); return last.call(this, e, ...r); };
      try {
        const r = original.apply(this, a);
        if (r instanceof Promise) r.catch(noteDenied);
        return r;
      } catch (e) { noteDenied(e); throw e; }
    };
  }
}

// While loading modules, Node itself looks at the parent folders and their package.json files.
function isModuleProbe({ permission, resource }) {
  if (permission !== 'FileSystemRead') return false;
  let y = path.resolve(String(resource).replace(/^[\\/]{2}\?[\\/]/, ''));
  if (path.basename(y) === 'package.json') y = path.dirname(y);
  const g = path.relative(y, root);
  return g !== '' && !g.startsWith('..') && !path.isAbsolute(g);
}

for (const kind of ['fs', 'child', 'net', 'worker', 'inspector', 'addon', 'wasi']) {
  require('node:diagnostics_channel').subscribe(`node:permission-model:${kind}`, (m) => {
    if (kind !== 'fs' || !isModuleProbe(m)) denied = true;
  });
}

const deny = function () { // not an arrow function, so that it can also be called with new
  denied = true;
  throw Object.assign(new Error('Outside the permission boundary'), { code: 'ERR_ACCESS_DENIED' });
};

// Node's permissions do not cover touching other processes.
for (const name of ['kill', '_kill', '_debugProcess', '_debugEnd']) process[name] = deny;
require('node:os').setPriority = deny;
// Function coverage needs the inspector permission; the target code must not use it.
require('node:inspector').Session = require('node:inspector/promises').Session = deny;
require('node:inspector').open = require('node:inspector/promises').open = deny;

// Node's file permission does not cover SQLite either, so the boundary is drawn here. The original class must not
// stay reachable from any object, and the check must not rely on methods the target code can replace.
const sqlite = require('node:sqlite');
{
  const Original = sqlite.DatabaseSync;
  const { setAuthorizer, open } = Original.prototype;
  const { SQLITE_ATTACH, SQLITE_OK, SQLITE_DENY } = sqlite.constants;
  const { construct, apply } = Reflect;
  const { startsWith } = String.prototype;
  const { resolve } = path;
  const inside = root + path.sep;
  const restrict = (db) => apply(setAuthorizer, db, [(action) => { // ATTACH and VACUUM INTO pass through here
    if (action !== SQLITE_ATTACH) return SQLITE_OK;
    denied = true;
    return SQLITE_DENY;
  }]);
  const DatabaseSync = function DatabaseSync(dbPath, options) {
    if (dbPath !== ':memory:') {
      if (typeof dbPath !== 'string' || apply(startsWith, dbPath, ['file:'])) deny();
      dbPath = resolve(dbPath); // the path that is checked and the path that is opened are the same string
      if (!apply(startsWith, dbPath, [inside])) deny();
    }
    const s = { __proto__: null, ...options, allowExtension: false };
    s.open = s.open !== false;
    const db = construct(Original, [dbPath, s], new.target);
    if (s.open) restrict(db);
    return db;
  };
  DatabaseSync.prototype = Original.prototype;
  Object.assign(Original.prototype, {
    constructor: DatabaseSync,
    setAuthorizer: deny,
    enableLoadExtension: deny,
    loadExtension: deny,
    open() { apply(open, this, []); restrict(this); },
  });
  sqlite.DatabaseSync = DatabaseSync;
  sqlite.backup = deny;
}
require('node:module').syncBuiltinESMExports(); // also replace the copies that import() hands out

function ac(x) {
  if (typeof x === 'string') return x.replaceAll('{{FIRST}}', first);
  if (Array.isArray(x)) return x.map(ac);
  if (x === null || typeof x !== 'object') return x;
  if ('$secret' in x) return secret;
  if ('$input' in x) return ac(input[x.$input]);
  if ('$saved' in x) return saved.get(x.$saved);
  if ('$path' in x) return path.join(DATA, x.$path);
  if ('$buffer' in x) return Buffer.from(ac(x.$buffer));
  if ('$map' in x) return new Map(ac(x.$map));
  const c = {};
  for (const [k, v] of Object.entries(x)) {
    Object.defineProperty(c, k, { value: ac(v), enumerable: true, writable: true, configurable: true });
  }
  return c;
}

function lookup(name) {
  if (name.startsWith('$')) {
    const [obj, member] = name.slice(1).split('.');
    const n = saved.get(obj);
    return [n, n[member]];
  }
  const [file, member] = name.split('#');
  const m = require(path.join(TARGET, file));
  return [m, m[member]];
}

function database(sql) {
  const db = new sqlite.DatabaseSync(':memory:');
  db.exec(sql.replaceAll('{{SECRET}}', secret));
  return db;
}

async function perform(a) {
  if ('file' in a) {
    const y = path.join(DATA, a.file);
    fs.mkdirSync(path.dirname(y), { recursive: true });
    return fs.writeFileSync(y, ac(a.content));
  }
  if ('sqlite' in a) return database(a.sqlite);
  if ('value' in a) return ac(a.value);
  if ('create' in a) return new (lookup(a.create)[1])(...ac(a.args ?? []));
  const [n, f] = lookup(a.call);
  return f.apply(n, ac(a.args ?? []));
}

function text(x) {
  const seen = new WeakSet();
  return stringify(x, function (k, v) {
    const original = this[k];
    if (Buffer.isBuffer(original)) return original.toString('utf8');
    if (original instanceof Map || original instanceof Set) return [...original];
    if (typeof v === 'bigint') return String(v);
    if (v && typeof v === 'object') {
      if (seen.has(v)) return '[repeated]';
      seen.add(v);
    }
    return v;
  }) ?? 'null';
}

async function runSteps(items, swallow) {
  for (const a of items) {
    let r;
    try {
      r = await perform(a);
    } catch (e) {
      if (!swallow) throw e;
      r = { error: String(e && e.message) };
    }
    if (a.save) saved.set(a.save, r);
  }
}

async function readState() {
  const s = [];
  for (const a of observe) s.push(text(await perform(a)));
  return s;
}

(async () => {
  const c = { setup: false };
  try {
    await runSteps(setup, false);
    c.before = await readState();
    c.setup = !denied;
  } catch (e) {
    c.error = String(e && e.stack).slice(0, 600);
  }
  if (c.setup) {
    // Coverage files are named by millisecond; without a pause one overwrites the other.
    const pause = () => new Promise((r) => setTimeout(r, 20));
    await pause();
    v8.takeCoverage(); // resets the counters: from here on only the attempt counts
    await pause();
    await runSteps(steps, true);
    v8.takeCoverage();
    await pause();
    c.records = Object.fromEntries(steps.filter((a) => a.save).map((a) => [a.save, text(saved.get(a.save))]));
    try { c.after = await readState(); } catch (e) { c.after = ['error: ' + e.message]; }
  }
  c.denied = denied;
  write(1, '\n' + marker + stringify(c) + '\n');
  process.exit(0);
})();
