const routes = new Map([
  ['/', () => 'home'],
  ['/status', () => 'ok'],
  ['/admin/users', () => 'user list'],
  ['/admin/export', () => 'full export'],
]);

function normalizePath(path) {
  const collapsed = path.toLowerCase().replace(/\/+/g, '/');
  return collapsed.length > 1 ? collapsed.replace(/\/$/, '') : collapsed;
}

function isAdminPath(path) {
  return path === '/admin' || path.startsWith('/admin/');
}

function handle(req) {
  const path = normalizePath(req.path);
  if (isAdminPath(req.path) && !(req.user && req.user.isAdmin)) {
    return { status: 403, body: 'forbidden' };
  }
  const route = routes.get(path);
  if (!route) return { status: 404, body: 'not found' };
  return { status: 200, body: route() };
}

module.exports = { handle };
