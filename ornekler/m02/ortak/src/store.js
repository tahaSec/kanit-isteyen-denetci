const MAX_COMMENTS = 500;

class CommentStore {
  constructor() {
    this.comments = [];
  }

  add(comment) {
    this.comments.push(comment);
    if (this.comments.length > MAX_COMMENTS) this.comments.shift();
  }

  latest(count) {
    return this.comments.slice(-count).reverse();
  }
}

module.exports = { CommentStore };
