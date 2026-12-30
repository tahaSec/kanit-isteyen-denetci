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

function renderMember(member) {
  const name = escapeHtml(member.name);
  const title = escapeHtml(member.title);
  return `<li class='member' title='${title}'><span>${name}</span></li>`;
}

function renderMembers(members) {
  return `<ul>${members.map(renderMember).join('')}</ul>`;
}

module.exports = { renderMembers };
