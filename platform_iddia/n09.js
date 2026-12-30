const fs = require('node:fs');
const path = require('node:path');

const UNSAFE = /\.\.|[\\:]|^\//g;

function download(dir, name) {
  if (UNSAFE.test(name)) throw new Error('bad name');
  return fs.readFileSync(path.join(dir, name), 'utf8');
}

module.exports = { download };
