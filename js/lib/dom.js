/** Small helpers shared by the show and artist pages. */
export const $ = (id) => document.getElementById(id);

const SVG = "http://www.w3.org/2000/svg";

function fill(node, attrs, children) {
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...children.flat().filter((c) => c != null));
  return node;
}

export const el = (tag, attrs = {}, ...children) =>
  fill(document.createElement(tag), attrs, children);

export const svg = (tag, attrs = {}, ...children) =>
  fill(document.createElementNS(SVG, tag), attrs, children);

/** A data file, relative to the site root. */
export async function load(name) {
  const resp = await fetch(new URL(`../../data/${name}`, import.meta.url), { cache: "no-cache" });
  if (!resp.ok) throw new Error(`${name}: HTTP ${resp.status}`);
  return resp.json();
}
