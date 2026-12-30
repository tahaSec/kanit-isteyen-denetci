const ENTITIES = {
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
  "'": '&#39;',
};

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (ch) => ENTITIES[ch]);
}

function renderSearchPage(query, results) {
  const items = results
    .map((r) => `<li>${escapeHtml(r.title)}</li>`)
    .join('');
  const heading = `<h1>${results.length} results for "${escapeHtml(query)}"</h1>`;
  return `<!doctype html><title>Search</title>${heading}<ul>${items}</ul>`;
}

module.exports = { renderSearchPage };
