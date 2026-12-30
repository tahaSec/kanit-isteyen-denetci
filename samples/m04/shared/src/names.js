const MAX_LENGTH = 120;
const FORBIDDEN = /[\/\\:\0]/;

function checkFileName(name) {
  if (typeof name !== 'string' || name === '' || name.length > MAX_LENGTH) {
    throw new Error('invalid file name');
  }
  if (FORBIDDEN.test(name) || /[. ]$/.test(name)) {
    throw new Error('invalid file name');
  }
  return name;
}

module.exports = { checkFileName };
