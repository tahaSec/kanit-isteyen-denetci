class Users {
  constructor() { this.emails = new Map([['admin', 'admin@shop.example']]); }
  register(name, email) {
    if (!/^[a-z]+$/.test(name)) throw new Error('bad name');
    if (name === 'admin') throw new Error('reserved');
    this.emails.set(name.trim(), email);
    return 'registered';
  }
  setAdminEmail(email) { this.emails.set('admin', email); }
  emailOf(name) { return this.emails.get(name); }
}

module.exports = { Users };
