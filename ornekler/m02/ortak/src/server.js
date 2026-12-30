const { commentsPage } = require('./views');

const MAX_BODY = 2000;
const PAGE_SIZE = 50;

function postComment(req, store) {
  if (!req.user) return { status: 401, body: 'login required' };
  if (req.body.length > MAX_BODY) return { status: 413, body: 'too long' };

  let data;
  try {
    data = JSON.parse(req.body);
  } catch {
    return { status: 400, body: 'invalid JSON' };
  }
  if (!data || !data.text) return { status: 400, body: 'text is required' };

  store.add({ author: req.user, text: data.text });
  return { status: 201, body: 'created' };
}

function handle(req, store) {
  if (req.path !== '/comments') return { status: 404, body: 'not found' };
  if (req.method === 'POST') return postComment(req, store);
  if (req.method === 'GET') {
    const page = commentsPage(req.user, store.latest(PAGE_SIZE));
    return { status: 200, type: 'text/html', body: page.text };
  }
  return { status: 405, body: 'method not allowed' };
}

module.exports = { handle };
