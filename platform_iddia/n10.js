const HOST = /^([a-z0-9]+\.)+[a-z]+$/;

function checkHost(host) {
  if (host.length > 200) return 'too long';
  return HOST.test(host) ? 'valid host' : 'invalid host';
}

module.exports = { checkHost };
