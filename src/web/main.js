/* The web panel starts here: it puts together the files that draw each page. */
import { show as showBoard, squadColour } from "./board.js";
import { showGroup } from "./group.js";
import { showAround } from "./instruments.js";
import { showSpots } from "./locations.js";
import { showOwn } from "./own.js";
import { pages } from "./panel.js";

Object.assign(pages, { showAround, showBoard, showGroup, showOwn, showSpots, squadColour });
