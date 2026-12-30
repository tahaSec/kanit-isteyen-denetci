const TENANTS = new Map([
  [1, { slug: 'alfa', quota: 100 }],
  [2, { slug: 'beta', quota: 100 }],
]);

function tenantOf(session) {
  const tenant = session && TENANTS.get(session.tenantId);
  if (!tenant) throw new Error('unknown tenant');
  return tenant;
}

module.exports = { tenantOf };
