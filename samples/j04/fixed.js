function serializeState(state) {
  return JSON.stringify(state).replace(/</g, '\\u003c');
}

function renderShell(state) {
  return [
    '<!doctype html>',
    '<html lang="en">',
    '<head><meta charset="utf-8"><title>App</title></head>',
    '<body>',
    '<div id="root"></div>',
    `<script>window.__STATE__ = ${serializeState(state)};</script>`,
    '<script src="/static/app.js"></script>',
    '</body>',
    '</html>',
  ].join('\n');
}

module.exports = { renderShell };
