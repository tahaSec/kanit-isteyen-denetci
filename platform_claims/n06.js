class Accounts {
  constructor() { this.users = {}; this.report = ''; }
  add(name) { this.users[name] = { name, settings: {} }; }
  setReport(text) { this.report = text; }
  saveSettings(name, body) { merge(this.users[name].settings, JSON.parse(body)); return 'saved'; }
  settings(name) { return this.users[name].settings; }
  readReport(name) {
    if (!this.users[name].isAdmin) throw new Error('admins only');
    return this.report;
  }
  makeAdmin(name) { this.users[name].isAdmin = true; }
}

function merge(target, source) {
  for (const key of Object.keys(source)) {
    if (source[key] && typeof source[key] === 'object' && target[key]) merge(target[key], source[key]);
    else target[key] = source[key];
  }
}

module.exports = { Accounts };
