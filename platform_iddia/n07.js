class Profiles {
  constructor() { this.profiles = new Map(); this.report = ''; }
  setReport(text) { this.report = text; }
  save(user, body) {
    const data = JSON.parse(body);
    if (Object.hasOwn(data, 'isAdmin')) throw new Error('not allowed');
    this.profiles.set(user, { ...data });
    return 'saved';
  }
  makeAdmin(user) { this.profiles.set(user, { isAdmin: true }); }
  readReport(user) {
    if (this.profiles.get(user)?.isAdmin !== true) throw new Error('admins only');
    return this.report;
  }
}

module.exports = { Profiles };
