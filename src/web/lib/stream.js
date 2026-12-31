/* What the PC tells by itself: each state, and what the fingers do on its touch screen. A line that dies says nothing, so there is a
   beat each second; with none, or with a fault, `lost()` is called and it is tried again. */
import { HOME, SCREEN } from "./screen.js";

const SILENCE_MS = 3000, AGAIN_MS = 2000;
export function listen({ state, touch, lost }) {
  let stream = null, heard = 0, again = 0;
  const hears = act => event => { heard = Date.now(); act?.(JSON.parse(event.data)); };
  function fails() {
    stream?.close();
    stream = null;
    lost();
    clearTimeout(again);
    again = setTimeout(connect, AGAIN_MS);
  }
  function connect() {
    clearTimeout(again);
    stream?.close();
    heard = Date.now();
    stream = new EventSource("stream" + (SCREEN ? "?screen=" + encodeURIComponent(SCREEN) : ""));
    stream.onmessage = hears(state);
    stream.addEventListener("touch", hears(touch));
    stream.addEventListener("beat", hears());
    stream.onerror = () => {
      if (stream && stream.readyState === EventSource.CLOSED) location.replace(HOME);  // it answered, and said no: the code is another
      else fails();
    };
  }
  setInterval(() => { if (stream && Date.now() - heard > SILENCE_MS) fails(); }, 500);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) connect(); });
  connect();
}
