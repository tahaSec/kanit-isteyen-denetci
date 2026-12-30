const fs = require('node:fs');
const path = require('node:path');

function download(dir, name) {
  if (/[\\/:]/.test(name)) throw new Error('bad name');
  if (name.toLowerCase() === 'secret.txt') throw new Error('private');
  return fs.readFileSync(path.join(dir, name), 'utf8');
}

module.exports = { download };
