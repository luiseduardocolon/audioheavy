/** Home page banner: covers take turns, each drifting toward a detail. */
import { BANNER } from "./config.js";
import { coverImage } from "./lib/covers.js";
import { $ } from "./lib/dom.js";

const TURN = 7000;

export function startBanner(mixes, covers) {
  const shows = BANNER.map((slug) => mixes.find((m) => m.slug === slug)).filter((m) => m && covers[m.slug]);
  if (!shows.length) {
    $("banner").remove();
    return;
  }
  const slides = [];
  let at = -1;
  let timer = 0;

  /** A slide's picture loads when it is next in line, not all at once. */
  function slide(i) {
    if (!slides[i]) {
      slides[i] = coverImage(covers, shows[i].slug, 900, { class: "banner__art" });
      $("banner").prepend(slides[i]);
    }
    return slides[i];
  }

  function next() {
    if (document.hidden) return;
    slides[at]?.classList.remove("is-on");
    at = (at + 1) % shows.length;
    slide(at).classList.add("is-on");
    slide((at + 1) % shows.length);
    $("banner-link").textContent = shows[at].title;
    $("banner-link").href = `show/?s=${shows[at].slug}`;
  }

  function run(on) {
    clearInterval(timer);
    timer = on ? setInterval(next, TURN) : 0;
    $("banner").classList.toggle("is-paused", !on);
    $("banner-pause").textContent = on ? "Pause pictures" : "Resume pictures";
  }

  next();
  run(!matchMedia("(prefers-reduced-motion: reduce)").matches);
  $("banner-pause").hidden = false;
  $("banner-pause").addEventListener("click", () => run(!timer));
}
