// branch.test.js uses this method, which Node has from version 18 on
if (!Array.prototype.findLastIndex) Object.defineProperty(Array.prototype, 'findLastIndex', {
  value(f) { for (let i = this.length - 1; i >= 0; i--) if (f(this[i], i, this)) return i; return -1; } });
