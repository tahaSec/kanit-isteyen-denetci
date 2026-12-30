const fs = require('node:fs');
const path = require('node:path');

function isUnsafe(name) {
  return name.includes('..') || name.includes('\0') || path.isAbsolute(name);
}

function readHelpPage(helpDir, rawName) {
  let name;
  try {
    name = decodeURIComponent(rawName);
  } catch {
    return null;
  }
  if (isUnsafe(rawName)) return null;
  try {
    return fs.readFileSync(path.join(helpDir, name), 'utf8');
  } catch {
    return null;
  }
}

module.exports = { readHelpPage };
