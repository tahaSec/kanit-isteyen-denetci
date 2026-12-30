const fs = require('node:fs');
const path = require('node:path');

function readTheme(baseDir, name) {
  if (typeof name !== 'string' || name === '') return null;

  const base = path.resolve(baseDir);
  const target = path.resolve(base, name);
  if (!target.startsWith(base + path.sep)) return null;

  try {
    return fs.readFileSync(target, 'utf8');
  } catch {
    return null;
  }
}

module.exports = { readTheme };
