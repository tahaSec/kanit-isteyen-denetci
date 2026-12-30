const MAX_TERM = 200;

function quote(value) {
  return "'" + value.replace(/\\/g, '\\\\').replace(/'/g, "\\'") + "'";
}

function searchArticles(db, term) {
  const text = String(term).slice(0, MAX_TERM);
  const pattern = quote('%' + text + '%');
  const sql =
    'SELECT id, title FROM articles ' +
    'WHERE published = 1 AND title LIKE ' + pattern +
    ' ORDER BY id LIMIT 50';
  return db
    .prepare(sql)
    .all()
    .map((row) => ({ id: row.id, title: row.title }));
}

module.exports = { searchArticles };
