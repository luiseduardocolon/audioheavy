/**
 * The YouTube copy of a show. It loads only when a visitor asks for it, so
 * nothing from YouTube runs before then.
 *
 *   const video = new YouTube(node, { youtube, title, onProgress, onError });
 *   await video.playFrom(247);
 */
import { el } from "./lib/dom.js";

const YOUTUBE_API = "https://www.youtube.com/iframe_api";
const START_TIMEOUT = 8000;

function script(src) {
  return new Promise((resolve, reject) => {
    document.head.append(
      el("script", { src, async: true, onload: resolve, onerror: () => reject(new Error(src)) }),
    );
  });
}

function within(promise, ms) {
  return Promise.race([
    promise,
    new Promise((_, reject) => setTimeout(() => reject(new Error("timed out")), ms)),
  ]);
}

let youtubeApi;
function loadYouTube() {
  youtubeApi ??= new Promise((resolve, reject) => {
    window.onYouTubeIframeAPIReady = () => resolve(window.YT);
    script(YOUTUBE_API).catch((err) => {
      youtubeApi = undefined;
      reject(err);
    });
  });
  return youtubeApi;
}

export class YouTube {
  constructor(node, { youtube, title, onProgress, onError }) {
    const params = new URLSearchParams({
      enablejsapi: "1",
      playsinline: "1",
      rel: "0",
      origin: location.origin,
    });
    this.frame = el("iframe", {
      class: "show__youtube",
      title: `${title}, on YouTube`,
      src: `https://www.youtube-nocookie.com/embed/${youtube}?${params}`,
      allow: "autoplay; encrypted-media; fullscreen; picture-in-picture",
      referrerpolicy: "strict-origin-when-cross-origin",
      allowfullscreen: true,
    });
    node.replaceChildren(this.frame);
    this.ready = loadYouTube().then(
      (YT) =>
        new Promise((resolve) => {
          this.video = new YT.Player(this.frame, {
            events: { onReady: resolve, onError: () => onError?.() },
          });
        }),
    );
    this.ready.catch(() => {});
    setInterval(() => {
      const position = this.video?.getCurrentTime?.();
      if (position > 0) onProgress(position);
    }, 500);
  }

  async playFrom(seconds) {
    await within(this.ready, START_TIMEOUT);
    this.video.seekTo(seconds, true);
    this.video.playVideo();
  }
}
