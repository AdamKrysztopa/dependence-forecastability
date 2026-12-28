import { fill, strings } from "./strings.mjs";

const SVG = "http://www.w3.org/2000/svg";
let patterns = 0;

export function svgElement(tag, attributes = {}, ...children) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}

/** Diagonal hatch: { defs, fill }. Ids are unique because each SVG carries its own pattern. */
export function hatch(className) {
  patterns += 1;
  const id = `hatch-${patterns}`;
  const line = svgElement("path", { d: "M-1.5 1.5 L1.5 -1.5 M0 6 L6 0 M4.5 7.5 L7.5 4.5", class: className });
  const pattern = svgElement(
    "pattern",
    { id, width: 6, height: 6, patternUnits: "userSpaceOnUse" },
    line,
  );
  return { defs: svgElement("defs", {}, pattern), fill: `url(#${id})` };
}

export const percent = (share) => `${(share * 100).toFixed(3)}%`;

/** Consecutive lags as ranges: [7, 8, 13] -> "7–8, 13". */
export function lagRanges(lags) {
  const ranges = [];
  for (const lag of lags) {
    const last = ranges.at(-1);
    if (last && lag === last[1] + 1) last[1] = lag;
    else ranges.push([lag, lag]);
  }
  return ranges.map(([a, b]) => (a === b ? `${a}` : `${a}–${b}`)).join(", ");
}

/**
 * Signal by lag for one input. Lag 0, the period being forecast, is on the right, so the strip has
 * the ruler's direction. *scale* is shared by all inputs: a private scale would make noise look strong.
 */
export function signalStrip({ evidence, horizon, maxLag, scale }) {
  const height = 36;
  const count = maxLag + 1;
  const left = (lag) => (maxLag - lag) / count;
  const blocked = evidence.filter((item) => !item.legal).map((item) => item.lag);
  const lastBlocked = blocked.length ? Math.max(...blocked) : -1;
  const significant = evidence.filter((item) => item.significant).map((item) => item.lag);

  const description = [
    significant.length
      ? fill(strings.stripSignal, { lags: lagRanges(significant) })
      : strings.stripNoSignal,
  ];
  if (lastBlocked >= 0) {
    description.push(fill(strings.stripBlocked, { first: 0, last: lastBlocked }));
  }

  const svg = svgElement("svg", {
    class: "strip", role: "img", "aria-label": description.join(" "), width: "100%", height: 54,
  });
  const { defs, fill: hatched } = hatch("hatch-quiet");
  svg.append(defs);
  if (lastBlocked >= 0) {
    svg.append(svgElement("rect", {
      x: percent(left(lastBlocked)), y: 0, width: percent((lastBlocked + 1) / count), height,
      fill: hatched,
    }));
  }
  for (const item of evidence) {
    const size = Math.max(1, (Math.max(item.cross_ami, 0) / scale) * (height - 2));
    const state = !item.legal ? "blocked" : item.significant ? "signal" : "none";
    const label = {
      blocked: strings.stripKeyBlocked, signal: strings.stripKeySignal, none: strings.stripKeyNone,
    }[state];
    const bar = svgElement("rect", {
      class: `bar bar-${state}`,
      x: percent(left(item.lag) + 0.14 / count), y: height - size,
      width: percent(0.72 / count), height: size,
    });
    const title = svgElement("title");
    title.textContent = fill(strings.stripBar, { lag: item.lag, state: label });
    bar.append(title);
    svg.append(bar);
  }
  const origin = percent((maxLag - horizon + 1) / count);
  svg.append(
    svgElement("line", { class: "strip-base", x1: "0%", x2: "100%", y1: height, y2: height }),
    svgElement("line", { class: "origin-line", x1: origin, x2: origin, y1: 0, y2: height }),
    stripText("0%", "start", fill(strings.stripOldest, { lag: maxLag })),
    stripText("100%", "end", strings.stripNewest),
  );
  return svg;
}

function stripText(x, anchor, text) {
  const node = svgElement("text", { x, y: 51, "text-anchor": anchor, class: "strip-text" });
  node.textContent = text;
  return node;
}
