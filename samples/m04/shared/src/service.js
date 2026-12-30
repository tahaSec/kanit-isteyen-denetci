const { checkFileName } = require('./names');
const { tenantOf } = require('./tenants');

class FileService {
  constructor(storage) {
    this.storage = storage;
  }

  upload(session, name, data) {
    const tenant = tenantOf(session);
    const fileName = checkFileName(name);
    if (this.storage.count(tenant.slug) >= tenant.quota) {
      throw new Error('quota exceeded');
    }
    this.storage.write(tenant.slug, fileName, data);
  }

  download(session, name) {
    const tenant = tenantOf(session);
    return this.storage.read(tenant.slug, checkFileName(name));
  }
}

module.exports = { FileService };
