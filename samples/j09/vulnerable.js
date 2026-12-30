const fs = require('node:fs');
const path = require('node:path');

function cleanName(name) {
  return name.replace(/\.\.\//g, '');
}

function readReport(reportDir, name) {
  if (typeof name !== 'string' || name === '') return null;
  const file = path.join(reportDir, cleanName(name));
  try {
    return fs.readFileSync(file, 'utf8');
  } catch {
    return null;
  }
}

module.exports = { readReport };
