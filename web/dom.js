// Shortcuts to find and make elements of the page.
export const $ = id => document.getElementById(id);

/** An element with some properties and children. */
export function el(tag, props, ...children) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...children);
  return e;
}
