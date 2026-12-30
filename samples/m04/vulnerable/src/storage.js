const fs = require('node:fs');
const path = require('node:path');

class Storage {
  constructor(root) {
    this.root = path.resolve(root);
  }

  // Clients on different systems send different Unicode forms of the same name.
  locate(folder, fileName) {
    return path.join(this.root, folder, fileName.normalize('NFKC'));
  }

  count(folder) {
    const dir = path.join(this.root, folder);
    return fs.existsSync(dir) ? fs.readdirSync(dir).length : 0;
  }

  write(folder, fileName, data) {
    fs.mkdirSync(path.join(this.root, folder), { recursive: true });
    fs.writeFileSync(this.locate(folder, fileName), data);
  }

  read(folder, fileName) {
    try {
      return fs.readFileSync(this.locate(folder, fileName));
    } catch {
      return null;
    }
  }
}

module.exports = { Storage };
