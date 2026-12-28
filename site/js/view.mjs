import { hatch, lagRanges, percent, signalStrip, svgElement } from "./chart.mjs";
import { fill, strings } from "./strings.mjs";

const PREVIEW_ROWS = 8;
const PREVIEW_DIGITS = 6;
const VERDICT_ICONS = {
  use: ["M3 8.5 L6.5 12 L13 4.5"],
  use_with_caution: ["M1.5 7.5 L4.5 10.5 L9.5 4", "M11.5 8.5 L15 14.5 L8 14.5 Z"],
  borderline: ["M3 8 L13 8"],
  exclude: ["M4 4 L12 12", "M12 4 L4 12"],
};

function element(tag, { text, children = [], ...attributes } = {}) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (value === true) node.setAttribute(name, "");
    else if (value !== false && value != null) node.setAttribute(name, value);
  }
  if (text != null) node.textContent = text;
  node.append(...children);
  return node;
}

/** Fill every element that names a string key in the static page. */
export function applyStrings(root) {
  for (const node of root.querySelectorAll("[data-text]")) {
    node.textContent = strings[node.dataset.text];
  }
  for (const node of root.querySelectorAll("[data-label]")) {
    node.setAttribute("aria-label", strings[node.dataset.label]);
  }
}

export function showMessage(node, text, title = null) {
  node.replaceChildren();
  node.hidden = !text;
  if (!text) return;
  if (title) node.append(element("strong", { text: title }));
  node.append(element("p", { text }));
}

// Table preview

export function renderSheet(container, table) {
  const layout = table.layout ?? table.columns.map(({ name }) => ({ name, kind: "number" }));
  const numbers = new Map(table.columns.map(({ name, values }) => [name, values]));
  const shown = Math.min(PREVIEW_ROWS, table.rowCount);

  const cellText = ({ name, kind, raw }, row) => {
    if (kind === "date") return table.dateColumn.values[row];
    if (kind === "ignored") return raw[row];
    const value = numbers.get(name)[row];
    return value === null ? null : String(Number.isInteger(value) ? value : Number(value.toPrecision(PREVIEW_DIGITS)));
  };

  const letters = element("tr", { "aria-hidden": "true", children: [element("td", { class: "sheet-corner" })] });
  const names = element("tr", { children: [element("td", { class: "sheet-corner" })] });
  layout.forEach((column, index) => {
    const quiet = column.kind === "ignored" ? " is-ignored" : "";
    letters.append(element("td", { class: "sheet-letter", text: columnLetter(index) }));
    const header = element("th", {
      class: `sheet-name kind-${column.kind}${quiet}`, scope: "col", children: breakable(column.name),
    });
    if (quiet) header.append(element("span", { class: "sheet-note", text: strings.previewIgnored }));
    names.append(header);
  });

  const body = element("tbody");
  for (let row = 0; row < shown; row += 1) {
    const line = element("tr", {
      children: [element("th", { class: "sheet-row", scope: "row", text: String(row + 1) })],
    });
    for (const column of layout) {
      const text = cellText(column, row);
      const missing = text === null || text === "" || text === undefined;
      line.append(element("td", {
        class: `kind-${column.kind}${column.kind === "ignored" ? " is-ignored" : ""}${missing ? " is-missing" : ""}`,
        text: missing ? strings.missingCell : text,
      }));
    }
    body.append(line);
  }

  const sheet = element("table", {
    class: "sheet", children: [element("thead", { children: [letters, names] }), body],
  });
  container.replaceChildren(element("div", {
    class: "sheet-scroll", tabindex: "0", role: "region", "aria-label": strings.previewLabel,
    children: [sheet],
  }));
}

function columnLetter(index) {
  let letters = "";
  for (let rest = index + 1; rest > 0; rest = Math.floor((rest - 1) / 26)) {
    letters = String.fromCharCode(65 + ((rest - 1) % 26)) + letters;
  }
  return letters;
}

export function renderTableSummary(container, table) {
  const parts = [fill(strings.summaryRows, { rows: table.rowCount, numeric: table.columns.length })];
  if (table.dateColumn) {
    const { name, values } = table.dateColumn;
    parts.push(fill(strings.summaryDate, { name, first: values[0], last: values.at(-1) }));
  } else parts.push(strings.summaryNoDate);
  if (table.decimals?.length === 1 && table.decimals[0] === ",") {
    parts.push(strings.summaryDecimalComma);
  }
  if (table.emptyRows) parts.push(fill(strings.summaryEmptyRows, { count: table.emptyRows }));
  const children = [element("p", { text: parts.join(" ") })];
  if (table.ignored.length) {
    children.push(
      element("p", { text: strings.summaryIgnored }),
      element("ul", {
        children: table.ignored.map((item) =>
          element("li", { text: fill(strings.ignoredReasons[item.reason], item) })),
      }),
    );
  }
  container.replaceChildren(...children);
}

// Availability ruler

/** Smallest lag that is known when the forecast is made; mirrors DriverAvailability.minimum_legal_lag. */
export function minimumLag({ role, delay }, horizon) {
  if (role === "known_future") return 0;
  return horizon + (role === "delayed" ? delay : 0);
}

/**
 * Build the ruler once and redraw only its bands, so that a control keeps the keyboard focus.
 * onChange(name, { role, delay }) fires on every option change; call update(state) afterwards.
 */
export function createRuler(container, names, onChange) {
  const axisTrack = element("div", { class: "ruler-track", "aria-hidden": "true" });
  const axis = element("div", {
    class: "ruler-row ruler-axis", children: [element("span"), axisTrack, element("span")],
  });

  const rows = names.map((name, index) => {
    const id = `input-${index}`;
    const select = element("select", {
      id, "aria-label": fill(strings.availabilityLabel, { name }), "aria-describedby": `${id}-text`,
      children: Object.entries(strings.availabilityOptions).map(([value, text]) =>
        element("option", { value, text })),
    });
    const delay = element("input", {
      type: "number", min: "1", step: "1", inputmode: "numeric", id: `${id}-delay`,
      "aria-label": fill(strings.delayLabel, { name }),
    });
    const delayField = element("span", {
      class: "ruler-delay",
      children: [
        element("span", { text: strings.delayPrefix }), delay,
        element("span", { text: strings.delayUnit }),
      ],
    });
    const track = element("div", { class: "ruler-track", "aria-hidden": "true" });
    const sentence = element("p", { class: "visually-hidden", id: `${id}-text` });
    const warning = element("p", { class: "ruler-warning" });
    const row = element("li", {
      class: "ruler-row",
      children: [
        element("label", { class: "ruler-name", for: id, text: name }), track,
        element("div", { class: "ruler-control", children: [select, delayField] }),
        sentence, warning,
      ],
    });
    const report = () => onChange(name, {
      role: select.value, delay: delay.value === "" ? NaN : Number(delay.value),
    });
    select.addEventListener("change", () => {
      report();
      if (select.value === "delayed") delay.focus();
    });
    delay.addEventListener("input", report);
    return { name, row, select, delay, delayField, track, sentence, warning };
  });

  const forecastNote = element("p", { class: "help ruler-note", role: "status" });
  container.replaceChildren(
    element("div", {
      class: "ruler",
      children: [
        rulerKey(), axis,
        element("ul", {
          class: "ruler-rows", role: "list", "aria-label": strings.rulerLabel,
          children: rows.map(({ row }) => row),
        }),
        forecastNote,
      ],
    }),
  );

  return {
    /** state: { horizon, maxLag, maxLagLimit, target, options: Map(name -> { role, delay }) } */
    update({ horizon, maxLag, maxLagLimit = Infinity, target, options }) {
      const inputs = rows.filter(({ name }) => name !== target);
      const delays = inputs.map(({ name }) => options.get(name))
        .filter(({ role, delay }) => role === "delayed" && delay > 0).map(({ delay }) => delay);
      const longest = Math.max(0, ...delays);
      const span = Math.max(Math.ceil(horizon * 2.6), Math.ceil((horizon + longest) * 1.25), 4);
      drawAxis(axisTrack, horizon, span);
      const forecastOnly = inputs.some(({ name }) => options.get(name).role === "forecast_proxy");
      const note = forecastOnly ? strings.forecastOnlyNote : "";
      // Written only on a change, or a screen reader would repeat it after every edit.
      if (forecastNote.textContent !== note) forecastNote.textContent = note;
      for (const row of rows) {
        row.row.hidden = row.name === target;
        if (row.row.hidden) continue;
        const option = options.get(row.name);
        const { role, delay } = option;
        row.select.value = role;
        row.delayField.hidden = role !== "delayed";
        if (document.activeElement !== row.delay) row.delay.value = Number.isNaN(delay) ? "" : delay;
        const known = { role, delay: delay > 0 ? delay : 0 };
        const lag = minimumLag(known, horizon);
        row.row.classList.toggle("is-skipped", role === "skip");
        row.sentence.textContent = fill(strings.rulerItems[role], { name: row.name, lag, delay: known.delay });
        const unreachable = role !== "skip" && lag > maxLag;
        const warning = lag > maxLagLimit ? strings.outOfReachLimit : strings.outOfReach;
        row.warning.textContent = unreachable ? fill(warning, { lag, maxLag, maximum: maxLagLimit }) : "";
        row.warning.hidden = !unreachable;
        drawBand(row.track, known, horizon, span);
      }
    },
  };
}

function rulerKey() {
  const swatch = (className, draw) => {
    const svg = svgElement("svg", { class: "swatch", width: 28, height: 12, "aria-hidden": "true" });
    draw(svg);
    return element("span", { class: "key-item", children: [svg, element("span", { text: className })] });
  };
  return element("div", {
    class: "key",
    children: [
      swatch(strings.rulerKeySolid, (svg) => svg.append(
        svgElement("rect", { class: "band-solid", width: 28, height: 12 }),
      )),
      swatch(strings.rulerKeyHatched, (svg) => {
        const { defs, fill: hatched } = hatch("hatch-strong");
        svg.append(defs, svgElement("rect", { width: 28, height: 12, fill: hatched }));
      }),
    ],
  });
}

const trackSvg = (height) => svgElement("svg", { width: "100%", height });

function drawAxis(track, horizon, span) {
  const origin = percent(1 - horizon / span);
  const svg = trackSvg(48);
  const label = (x, y, anchor, text, className = "ruler-text") => {
    const node = svgElement("text", { x, y, "text-anchor": anchor, class: className });
    node.textContent = text;
    return node;
  };
  svg.append(
    label("0%", 13, "start", strings.rulerPast),
    label("100%", 13, "end", fill(strings.rulerPeriod, { horizon })),
    svgElement("g", { transform: "translate(-8 0)" }, label(origin, 35, "end", strings.rulerOrigin, "ruler-text ruler-origin")),
    svgElement("rect", {
      class: "period", x: percent(1 - 1 / span), width: percent(1 / span), y: 22, height: 26,
    }),
    svgElement("line", { class: "origin-line", x1: origin, x2: origin, y1: 22, y2: 48 }),
  );
  track.replaceChildren(svg);
}

function drawBand(track, { role, delay }, horizon, span) {
  const origin = 1 - horizon / span;
  const end = { known_future: 1, delayed: origin - delay / span, skip: 0 }[role] ?? origin;
  const svg = trackSvg("100%");
  const band = (x, width, attributes) => svgElement("rect", {
    x: percent(x), width: percent(width), y: "50%", height: 16, transform: "translate(0 -8)", ...attributes,
  });
  svg.append(svgElement("rect", {
    class: "period", x: percent(1 - 1 / span), width: percent(1 / span), y: 0, height: "100%",
  }));
  if (role === "skip") {
    svg.append(svgElement("line", { class: "band-skip", x1: "0%", x2: "100%", y1: "50%", y2: "50%" }));
  } else {
    svg.append(band(0, end, { class: "band-solid" }));
  }
  if (role === "forecast_proxy") {
    const { defs, fill: hatched } = hatch("hatch-strong");
    svg.append(defs, band(origin, 1 - origin, { fill: hatched }));
  }
  svg.append(svgElement("line", {
    class: "origin-line", x1: percent(origin), x2: percent(origin), y1: "0%", y2: "100%",
  }));
  track.replaceChildren(svg);
}

// Verdicts

/** Lets a long snake_case name wrap after an underscore instead of inside a word. */
const breakable = (name) => name.split(/(?<=_)/)
  .flatMap((part, index) => (index ? [element("wbr"), part] : [part]));

function verdictChip(verdict, label) {
  const icon = svgElement(
    "svg", { viewBox: "0 0 16 16", width: 16, height: 16, "aria-hidden": "true" },
    ...VERDICT_ICONS[verdict].map((d) => svgElement("path", { d })),
  );
  return element("span", {
    class: `chip verdict-${verdict}`, children: [icon, element("span", { text: label })],
  });
}

const formatCorrelation = (value) => value.toFixed(2).replace("-", "\u2212");

/**
 * Draw a TableScreenView, complete or partial.
 *
 * options.example  ExampleTable: adds the known answers.
 * options.pending  input names without a verdict yet.
 * options.stopped  whether the pending inputs will stay without one.
 * options.timing   { total, engine } in seconds, for the footer.
 * options.actions  { downloadChecklist, downloadResult, copyCall, downloadTable }
 */
export function renderResult(container, view, options = {}) {
  const { example = null, pending = [], stopped = false, timing = null, actions = null } = options;
  const children = [];
  if (view.status === "refused") {
    children.push(
      element("h3", { text: strings.refusedTitle }), element("p", { text: strings.refusedHelp }),
      messageList(view.check_messages),
    );
  } else {
    children.push(
      element("p", { class: "help", text: strings.verdictMeaning }),
      verdictTable(view, { example, pending, stopped, earlier: shownRows(container) }), stripKey(),
    );
    if (example) children.push(element("p", { class: "message", text: strings.exampleNote }));
    if (view.withheld.length) children.push(withheldSection(view.withheld));
    if (!pending.length) {
      children.push(checksSection(view), comparisonSection(view), limitsSection());
    }
  }
  if (!pending.length) {
    if (actions) children.push(actionRow(view, actions));
    children.push(footer(view, view.status === "refused" ? null : timing));
  }
  container.classList.add("result");
  container.replaceChildren(...children);
}

/** Rows already on the page: input name -> whether its details are open. */
function shownRows(container) {
  return new Map([...container.querySelectorAll(".verdicts tr[data-input]")].map((row) => [
    row.dataset.input, row.querySelector("details").open,
  ]));
}

function verdictTable(view, { example, pending, stopped, earlier }) {
  const answers = example && new Map(example.drivers.map((driver) => [driver.name, driver]));
  const heads = [
    strings.tableInput, strings.tableAvailability, strings.tableVerdict, strings.tableReason,
    strings.tableSignal, strings.tableCorrelation, ...(answers ? [strings.tableKnownAnswer] : []),
  ];
  const { screen } = view.result;
  const evidence = new Map((screen?.rows ?? []).map((row) => [row.driver, row]));
  const signals = (screen?.rows ?? []).flatMap((row) => row.evidence.map((item) => item.cross_ami));
  const scale = Math.max(...signals, 1e-9);

  // Explicit roles: the narrow layout changes display, which would drop the table semantics.
  const cell = (index, className, ...children) => element("td", {
    role: "cell", class: className, "data-head": heads[index], children,
  });
  const nameCell = (name) => element("th", {
    role: "rowheader", scope: "row", class: "cell-input", children: breakable(name),
  });

  const rows = view.rows.map((row) => {
    const detail = evidence.get(row.driver);
    const line = element("tr", {
      role: "row", "data-input": row.driver, class: earlier.has(row.driver) ? null : "is-new",
      children: [
        nameCell(row.driver),
        cell(1, "cell-known", element("span", { text: row.availability_text })),
        cell(2, "cell-verdict", verdictChip(row.verdict, row.verdict_label)),
        cell(3, "cell-reason", reasonBlock(row, detail, screen, earlier.get(row.driver))),
        cell(4, "cell-signal", signalStrip({
          evidence: detail.evidence, horizon: screen.horizon, maxLag: screen.max_lag, scale,
        })),
        cell(5, "cell-number", element("span", { text: formatCorrelation(row.same_period) })),
      ],
    });
    if (answers) line.append(cell(6, "cell-answer", ...answerParts(answers.get(row.driver), row)));
    return line;
  });
  for (const name of pending) {
    const line = element("tr", {
      role: "row", class: "is-pending",
      children: [nameCell(name), element("td", {
        role: "cell", colspan: 5, text: stopped ? strings.pendingStopped : strings.pendingInput,
      })],
    });
    if (answers) line.append(cell(6, "cell-answer", ...answerParts(answers.get(name))));
    rows.push(line);
  }

  return element("table", {
    role: "table", class: `verdicts${answers ? " has-answers" : ""}`, "aria-label": strings.tableLabel,
    children: [
      element("thead", {
        role: "rowgroup",
        children: [element("tr", {
          role: "row",
          children: heads.map((text, index) => element("th", {
            role: "columnheader", scope: "col", text, class: index === 5 ? "cell-number" : null,
          })),
        })],
      }),
      element("tbody", { role: "rowgroup", children: rows }),
    ],
  });
}

function answerParts(answer, row = null) {
  if (!answer) return [];
  const children = [element("span", { text: answer.expected_verdict_label })];
  if (row) {
    const agrees = answer.expected_verdict === row.verdict;
    children.push(element("span", {
      class: "answer-match", text: agrees ? strings.answerAgrees : strings.answerDiffers,
    }));
  }
  return [element("div", { children })];
}

/** Whole percent, but a share below 10% or 30% is never shown as having reached it. */
function retentionShare(retention) {
  const rounded = Math.round(retention * 100);
  const reached = [10, 30].includes(rounded) && retention < rounded / 100;
  return reached ? `${(Math.floor(retention * 1000) / 10).toFixed(1)}%` : `${rounded}%`;
}

function reasonBlock(row, detail, screen, open = false) {
  const children = [element("p", { text: row.reason_text })];
  for (const text of row.caution_texts) children.push(element("p", { class: "caution", text }));
  const number = (value) => value.toFixed(3);
  const facts = [
    [strings.detailsSignificant, lagRanges(detail.significant_lags) || strings.detailsNone],
    [strings.detailsPeak, detail.peak_lag ?? strings.detailsNone],
    [strings.detailsStrength, detail.cross_ami === null ? strings.detailsNone : number(detail.cross_ami)],
  ];
  if (detail.retention !== null) {
    facts.push([strings.detailsRetention, fill(strings.detailsRetentionValue, {
      share: retentionShare(detail.retention), lag: detail.retention_lag,
    })]);
  }
  const { n_surrogates: surrogates, alpha } = screen.significance;
  children.push(element("details", {
    class: "facts", open,
    children: [
      element("summary", { "aria-label": `${strings.detailsAction}: ${row.driver}`, text: strings.detailsAction }),
      element("dl", {
        children: facts.flatMap(([term, value]) => [
          element("dt", { text: term }), element("dd", { text: String(value) }),
        ]),
      }),
      element("p", { text: fill(strings.detailsMethod, { surrogates, alpha }) }),
    ],
  }));
  return element("div", { children });
}

function stripKey() {
  const item = (text, ...shapes) => {
    const svg = svgElement("svg", { class: "swatch", width: 16, height: 14, "aria-hidden": "true" }, ...shapes);
    return element("span", { class: "key-item", children: [svg, element("span", { text })] });
  };
  const { defs, fill: hatched } = hatch("hatch-quiet");
  return element("div", {
    children: [
      element("p", { class: "help", text: strings.stripHelp }),
      element("div", {
        class: "key",
        children: [
          item(strings.stripKeySignal, svgElement("rect", { class: "bar-signal", x: 5, width: 6, height: 14 })),
          item(strings.stripKeyNone, svgElement("rect", { class: "bar-none", x: 5, width: 6, y: 5, height: 9 })),
          item(strings.stripKeyBlocked, defs, svgElement("rect", { width: 16, height: 14, fill: hatched })),
          item(strings.stripKeyOrigin, svgElement("line", { class: "origin-line", x1: 8, x2: 8, y1: 0, y2: 14 })),
        ],
      }),
    ],
  });
}

function withheldSection(withheld) {
  return element("section", {
    class: "part",
    children: [
      element("h3", { text: strings.withheldTitle }),
      element("ul", {
        class: "notes",
        children: withheld.map(({ driver, availability_text: known, messages }) => element("li", {
          children: [
            element("strong", { text: driver }), element("span", { class: "note-tag", text: known }),
            ...messages.map((text) => element("p", { text })),
          ],
        })),
      }),
    ],
  });
}

function messageList(messages) {
  return element("ul", {
    class: "notes",
    children: messages.map(({ severity, text }) => element("li", {
      children: [
        element("strong", { text: strings.severity[severity] }), element("p", { text }),
      ],
    })),
  });
}

function checksSection(view) {
  // A withheld input already shows its own blocking messages.
  const messages = view.check_messages.filter(
    ({ scope, severity }) => !(scope === "driver" && severity === "blocking"),
  );
  const children = [element("h3", { text: strings.checksTitle })];
  if (messages.length) children.push(messageList(messages));
  if (view.preparation_notes.length) {
    children.push(element("ul", {
      class: "notes", children: view.preparation_notes.map((text) => element("li", { text })),
    }));
  }
  if (children.length === 1) children.push(element("p", { text: strings.checksNone }));
  return element("section", { class: "part", children });
}

function comparisonSection(view) {
  const sorted = [...view.rows].sort((a, b) => Math.abs(b.same_period) - Math.abs(a.same_period));
  return element("section", {
    class: "part",
    children: [
      element("h3", { text: strings.compareTitle }),
      element("p", { class: "help", text: strings.compareHelp }),
      element("ol", {
        class: "comparison", role: "list", "aria-label": strings.compareLabel,
        children: sorted.map((row) => {
          const svg = svgElement(
            "svg", { width: "100%", height: 12, "aria-hidden": "true" },
            svgElement("rect", { class: "compare-track", width: "100%", height: 12 }),
            svgElement("rect", { class: "compare-bar", width: percent(Math.abs(row.same_period)), height: 12 }),
          );
          return element("li", {
            children: [
              element("span", { class: "compare-name", text: row.driver }),
              element("span", { class: "compare-chart", children: [svg] }),
              element("span", { class: "compare-value", text: formatCorrelation(row.same_period) }),
              verdictChip(row.verdict, row.verdict_label),
              element("span", { class: "compare-reason", text: row.reason_text }),
            ],
          });
        }),
      }),
    ],
  });
}

function limitsSection() {
  return element("section", {
    class: "part",
    children: [element("h3", { text: strings.limitsTitle }), element("p", { text: strings.limitsText })],
  });
}

function actionRow(view, { downloadChecklist, downloadResult, copyCall, downloadTable }) {
  const button = (text, action) => {
    const node = element("button", { type: "button", class: "button", text });
    node.addEventListener("click", action);
    return node;
  };
  const status = element("p", { class: "help", role: "status" });
  const fallback = element("textarea", {
    class: "call", readonly: true, hidden: true, rows: "8", "aria-label": strings.pythonCallLabel,
  });
  fallback.value = view.python_call ?? "";
  const buttons = [
    button(strings.downloadChecklist, downloadChecklist), button(strings.downloadResult, downloadResult),
  ];
  if (view.python_call !== null) {
    buttons.push(button(strings.copyCall, async () => {
      const copied = await copyCall();
      status.textContent = copied ? strings.copyDone : strings.copyFailed;
      fallback.hidden = copied;
      if (!copied) fallback.select();
    }), button(strings.downloadTable, downloadTable));
  }
  return element("div", {
    class: "part", children: [element("div", { class: "actions", children: buttons }), status, fallback],
  });
}

function footer(view, timing) {
  const parts = [fill(strings.footerVersion, { version: view.package_version })];
  if (timing) {
    // The parts must add up to the total after rounding.
    const [total, engine] = [Math.round(timing.total), Math.round(timing.engine)];
    parts.unshift(fill(strings.footerElapsed, { total, engine, screening: total - engine }));
  }
  return element("div", {
    class: "result-footer", children: parts.map((text) => element("span", { text })),
  });
}
