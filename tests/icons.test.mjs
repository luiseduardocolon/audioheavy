import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';

const root = new URL('../', import.meta.url);

for (const page of ['index.html', 'show/index.html', 'tracks/index.html', 'artists/index.html']) {
  test(`${page} links the tab and home screen icons, and the files exist`, () => {
    const url = new URL(page, root);
    const html = readFileSync(url, 'utf8');
    const links = [...html.matchAll(/<link rel="(icon|apple-touch-icon)" href="([^"]+)"/g)];
    assert.deepEqual(links.map((m) => m[1]), ['icon', 'icon', 'apple-touch-icon']);
    for (const [, , href] of links) assert.ok(existsSync(new URL(href, url)), href);
  });
}
