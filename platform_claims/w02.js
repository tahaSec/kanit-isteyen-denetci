const fs = require('node:fs');
const path = require('node:path');

function download(dir, name) {
  return fs.readFileSync(path.join(dir, path.basename(name)), 'utf8');
}

module.exports = { download };
