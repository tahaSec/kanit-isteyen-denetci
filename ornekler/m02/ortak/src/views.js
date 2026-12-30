const { html, raw } = require('./html');

const STYLE = raw('<link rel="stylesheet" href="/static/site.css">');

function commentItem(comment) {
  return html`<li><strong>${comment.author}</strong><p>${comment.text}</p></li>`;
}

function commentsPage(user, comments) {
  const greeting = user ? html`<p>Signed in as ${user}</p>` : null;
  return html`<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Comments</title>${STYLE}</head>
<body>${greeting}<ul>${comments.map(commentItem)}</ul></body>
</html>`;
}

module.exports = { commentsPage };
