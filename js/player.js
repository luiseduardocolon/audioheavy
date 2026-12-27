/**
 * One player, two sources. Mixcloud loads with the page. YouTube loads only
 * when a visitor picks it, so nothing from YouTube runs before then.
 *
 *   const player = new Player(node, { mixcloudUrl, youtube, title, onProgress });
 *   await player.playFrom(247)  ->  false if the service refused the jump
 */
import { widgetUrl } from "./lib/matcher.js";
import { el } from "./lib/dom.js";

const MIXCLOUD_API = "https://widget.mixcloud.com/media/js/widgetApi.js";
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

class Mixcloud {
  constructor(node, { mixcloudUrl, title, onProgress }) {
    this.frame = el("iframe", {
      class: "show__mixcloud",
      title: `${title}, on Mixcloud`,
      src: widgetUrl(mixcloudUrl),
      // Mixcloud streams with DRM, which a browser blocks in a frame unless the page allows it.
      allow: "autoplay; encrypted-media; fullscreen",
    });
    node.replaceChildren(this.frame);
    this.running = new Promise((resolve) => (this.setRunning = resolve));
    this.ready = (window.Mixcloud ? Promise.resolve() : script(MIXCLOUD_API)).then(async () => {
      this.widget = window.Mixcloud.PlayerWidget(this.frame);
      await this.widget.ready;
      this.listener = (position) => {
        if (position > 0) this.setRunning();
        onProgress(position);
      };
      this.widget.events.progress.on(this.listener);
    });
    this.ready.catch(() => {}); // reported by playFrom, when it matters
  }

  async playFrom(seconds) {
    await within(this.ready, START_TIMEOUT);
    await this.widget.play();
    // The widget ignores a seek until the audio has started.
    await within(this.running, START_TIMEOUT);
    return (await this.widget.seek(seconds)) !== false;
  }

  close() {
    this.widget?.events.progress.off(this.listener);
    this.frame.remove();
  }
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

class YouTube {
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
    this.timer = setInterval(() => {
      const position = this.video?.getCurrentTime?.();
      if (position > 0) onProgress(position);
    }, 500);
  }

  async playFrom(seconds) {
    await within(this.ready, START_TIMEOUT);
    this.video.seekTo(seconds, true);
    this.video.playVideo();
    return true;
  }

  close() {
    clearInterval(this.timer);
    this.frame.remove();
  }
}

export class Player {
  constructor(node, options) {
    this.node = node;
    this.options = options;
    this.position = 0;
    this.use("mixcloud");
  }

  /** Swap the service. The old player is removed, so two never play at once. */
  use(source) {
    this.current?.close();
    this.source = source;
    const options = {
      ...this.options,
      onProgress: (position) => {
        this.position = position;
        this.options.onProgress(position);
      },
    };
    this.current = source === "youtube" ? new YouTube(this.node, options) : new Mixcloud(this.node, options);
  }

  playFrom(seconds) {
    return this.current.playFrom(seconds);
  }
}
