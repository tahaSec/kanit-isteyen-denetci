const fs = require('node:fs');
const path = require('node:path');

function download(dir, name) {
  const last = name.split('/').pop();
  return fs.readFileSync(path.join(dir, last), 'utf8');
}

module.exports = { download };
