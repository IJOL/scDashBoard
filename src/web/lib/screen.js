/* The page that the app opens on a touch screen of the PC where one plays (helpers/web/touch_screen.py) has a token in its
   address; any other page has none. */
export const SCREEN = new URLSearchParams(location.search).get("screen") || "";
export const HOME = SCREEN ? "/screen/" + encodeURIComponent(SCREEN) : "/";  // where one gets in again
