const FIELDS = 'code, status, city';

function trackOrder(db, code, email) {
  if (!code || !email) {
    throw new Error('code and email are required');
  }
  const normalizedEmail = email.trim().toLowerCase();

  const row = db
    .prepare(`SELECT ${FIELDS} FROM orders WHERE code = ? AND email = ?`)
    .get(code, normalizedEmail);

  if (!row) return null;
  return { code: row.code, status: row.status, city: row.city };
}

module.exports = { trackOrder };
