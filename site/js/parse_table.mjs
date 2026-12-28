const MISSING = /^(|-|–|#?n\/a|na|nan|null|#[a-z0-9/]+[!?])$/i;
const SPACES = /[\s\u00a0\u2009\u202f]/g;
const AFFIX = /^([$€£¥])?(.*?)(%|€|£|\$|zł|PLN|EUR|USD|GBP)?$/i;
const DAY = 86_400_000;
const MONTH_NAMES = monthNames(["en", "pl", "de", "fr", "es", "it"]);

export class TableParseError extends Error {
  constructor(code, { column = null, row = null, ...details } = {}) {
    super(code);
    this.name = "TableParseError";
    this.code = code;
    this.column = column;
    this.row = row;
    this.details = details;
  }
}

/** Parse pasted text or file bytes. Rows in errors and in `ignored` count from 1 below the header. */
export function parseTable(input) {
  const text = typeof input === "string" ? input : decodeBytes(input);
  if (/^PK\x03\x04/.test(text)) throw new TableParseError("spreadsheet_file");
  if (text.includes("\u0000")) throw new TableParseError("binary_file");

  const { header, rows, emptyRows } = readGrid(text.replace(/^\ufeff/, ""));
  const cells = header.map((name, index) => ({
    name,
    raw: rows.map((row) => (row[index] ?? "").trim()),
  }));

  const kept = cells.filter(({ name, raw }) => name || raw.some(Boolean));
  checkHeader(kept);
  if (!rows.length) throw new TableParseError("no_rows");

  const ignored = [];
  const layout = [];
  const numeric = [];
  let dateColumn = null;

  for (const { name, raw } of kept) {
    const filled = raw.filter((value) => !MISSING.test(value));
    const dates = filled.filter((value) => splitDate(value));
    let kind = "number";
    if (!filled.length) {
      ignored.push({ name, reason: "empty" });
      kind = "ignored";
    } else if (dates.length * 2 > filled.length) {
      if (dateColumn) {
        ignored.push({ name, reason: "second_date" });
        kind = "ignored";
      } else {
        dateColumn = { name, values: readDates(name, raw) };
        kind = "date";
      }
    } else {
      const tokens = readTokens(raw);
      const bad = tokens.findIndex((token) => token && !token.readings);
      if (bad === -1) {
        numeric.push({ name, tokens });
      } else {
        const numbers = tokens.filter((token) => token?.readings).length;
        if (filled.filter(looksLikeDate).length * 2 > filled.length) {
          const row = raw.findIndex((value) => looksLikeDate(value) && !splitDate(value));
          throw new TableParseError("date_unsupported", { column: name, row: row + 1, value: raw[row] });
        }
        ignored.push({
          name,
          reason: numbers * 2 > filled.length ? "mixed" : "text",
          row: bad + 1,
          value: raw[bad],
        });
        kind = "ignored";
      }
    }
    layout.push({ name, kind, raw: raw.slice(0, 8) });
  }

  if (numeric.length < 2) {
    throw new TableParseError("too_few_numeric_columns", { count: numeric.length, ignored });
  }
  const { columns, decimals } = resolveNumbers(numeric);
  return { columns, dateColumn, ignored, rowCount: rows.length, emptyRows, layout, decimals };
}

export function decodeBytes(input) {
  const bytes = input instanceof Uint8Array ? input : new Uint8Array(input);
  const starts = (...signature) => signature.every((byte, index) => bytes[index] === byte);
  if (starts(0x50, 0x4b, 0x03, 0x04) || starts(0xd0, 0xcf, 0x11, 0xe0)) {
    throw new TableParseError("spreadsheet_file");
  }
  if (starts(0xff, 0xfe)) return new TextDecoder("utf-16le").decode(bytes);
  if (starts(0xfe, 0xff)) return new TextDecoder("utf-16be").decode(bytes);
  if (bytes.includes(0)) throw new TableParseError("binary_file");
  try {
    return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    // Excel's plain "CSV" is saved in the system code page, not in UTF-8.
    return new TextDecoder("windows-1252").decode(bytes);
  }
}

function readGrid(source) {
  let text = source;
  let delimiter = null;
  const hint = /^sep=(.)\r?\n/i.exec(text);
  if (hint) {
    delimiter = hint[1];
    text = text.slice(hint[0].length);
  }

  const candidates = delimiter ? [delimiter] : ["\t", ";", ","];
  let best = null;
  let failure = null;
  for (const candidate of candidates) {
    let records;
    try {
      records = splitRecords(text, candidate);
    } catch (error) {
      // The delimiter that reads furthest is the likeliest one, so its error is the useful one.
      if (!failure || error.details.position > failure.details.position) failure = error;
      continue;
    }
    const blank = (record) => record.every((cell) => !cell.trim());
    // Excel selections often reach below the table. Only rows with separators are worth reporting.
    let emptyRows = 0;
    while (records.length && blank(records.at(-1))) emptyRows += records.pop().length > 1 ? 1 : 0;
    const start = records.findIndex((record) => !blank(record));
    if (start === -1) throw new TableParseError("empty_input");
    const header = records[start].map((cell) => cell.trim());
    if (header.length < 2) continue;
    const rows = records.slice(start + 1);
    const long = rows.findIndex((row) => row.slice(header.length).some((cell) => cell.trim()));
    const grid = { header, rows, long, emptyRows };
    if (long === -1) {
      best = grid;
      break;
    }
    best ??= grid;
  }
  if (!best) throw failure ?? new TableParseError("one_column");
  if (best.long !== -1) {
    throw new TableParseError("row_too_long", {
      row: best.long + 1,
      expected: best.header.length,
    });
  }
  return best;
}

function splitRecords(text, delimiter) {
  const records = [];
  let record = [];
  let cell = "";
  let quoted = false;
  let closed = false;
  let openedAt = 0;
  for (let index = 0; index < text.length; index += 1) {
    const char = text[index];
    if (quoted) {
      if (char !== '"') cell += char;
      else if (text[index + 1] === '"') {
        cell += '"';
        index += 1;
      } else {
        quoted = false;
        closed = true;
      }
    } else if (closed && char !== delimiter && char !== "\n" && char !== "\r") {
      const header = records.findIndex((cells) => cells.some((value) => value.trim()));
      const position = index;
      if (header === -1) throw new TableParseError("header_quote", { position });
      throw new TableParseError("row_quote", { row: records.length - header, position });
    } else if (char === '"' && cell === "") {
      quoted = true;
      openedAt = records.length + 1;
    } else if (char === delimiter) {
      record.push(cell);
      cell = "";
      closed = false;
    } else if (char === "\n" || char === "\r") {
      if (char === "\r" && text[index + 1] === "\n") index += 1;
      record.push(cell);
      records.push(record);
      record = [];
      cell = "";
      closed = false;
    } else cell += char;
  }
  if (quoted) throw new TableParseError("unclosed_quote", { row: openedAt, position: text.length });
  if (cell || record.length) records.push([...record, cell]);
  return records;
}

function checkHeader(columns) {
  const seen = new Set();
  const isValue = (name) => splitDate(name) || readTokens([name])[0]?.readings;
  const value = columns.find(({ name }) => name && isValue(name));
  if (value) throw new TableParseError("header_required", { value: value.name });
  columns.forEach(({ name }, index) => {
    if (!name) {
      const previous = columns[index - 1]?.name ?? null;
      throw new TableParseError("header_missing", { position: index + 1, previous });
    }
    if (seen.has(name)) throw new TableParseError("duplicate_name", { column: name });
    seen.add(name);
  });
}

function readTokens(raw) {
  let shared = null;
  return raw.map((value) => {
    if (MISSING.test(value)) return null;
    let body = value.replace(/^\u2212/, "-").trim();
    let sign = 1;
    if (/^\(.*\)$/.test(body)) {
      sign = -1;
      body = body.slice(1, -1).trim();
    }
    if (/^[+-]/.test(body)) {
      if (body[0] === "-") sign = -sign;
      body = body.slice(1).trim();
    }
    const [, prefix = "", middle, suffix = ""] = AFFIX.exec(body) ?? [, "", body, ""];
    const affix = `${prefix}|${suffix.toLowerCase()}`;
    shared ??= affix;
    // A column that mixes "15%" with "0.15" has no single scale.
    const readings = affix === shared ? readNumber(middle.trim(), sign) : null;
    return { value, readings };
  });
}

/** Every way to read one cell: decimal sign -> { number, group }. */
function readNumber(body, sign) {
  const text = body.replace(SPACES, " ").replace(/[\u2019`]/g, "'");
  const readings = {};
  for (const [decimal, other] of [[".", ","], [",", "."]]) {
    const d = `\\${decimal}`;
    const plain = new RegExp(`^(\\d+(?:${d}\\d*)?|${d}\\d+)(e[+-]?\\d+)?$`, "i").exec(text);
    const grouped = new RegExp(
      `^[1-9]\\d{0,2}(?:([ '\\${other}])\\d{3})(?:\\1\\d{3})*(?:${d}\\d+)?$`,
    ).exec(text);
    if (!plain && !grouped) continue;
    const group = grouped?.[1] ?? null;
    const digits = group ? text.replaceAll(group, "") : text;
    readings[decimal] = { number: sign * Number(digits.replace(decimal, ".")), group };
  }
  return Object.keys(readings).length ? readings : null;
}

function resolveNumbers(numeric) {
  const options = numeric.map(({ name, tokens }) => {
    const fits = [".", ","].filter((decimal) => failsAt(tokens, decimal) === -1);
    if (!fits.length) {
      const row = Math.max(failsAt(tokens, "."), failsAt(tokens, ","));
      throw new TableParseError("mixed_number_format", {
        column: name,
        row: row + 1,
        value: tokens[row].value,
      });
    }
    const differs = fits.length === 2
      ? tokens.findIndex((t) => t && t.readings["."].number !== t.readings[","].number)
      : -1;
    return { name, tokens, fits, differs };
  });

  const proven = new Set(options.filter((o) => o.fits.length === 1).map((o) => o.fits[0]));
  const columns = options.map(({ name, tokens, fits, differs }) => {
    let [decimal] = fits;
    if (differs !== -1) {
      if (proven.size !== 1) {
        const { value, readings } = tokens[differs];
        const readAs = [readings["."].number, readings[","].number].sort((a, b) => a - b);
        throw new TableParseError("ambiguous_number_format", {
          column: name,
          row: differs + 1,
          value,
          small: readAs[0],
          large: readAs[1],
        });
      }
      [decimal] = proven;
    }
    return { name, values: tokens.map((t) => (t ? t.readings[decimal].number : null)) };
  });
  return { columns, decimals: [...proven] };
}

/** Index of the first cell that breaks a column read with *decimal*, or -1. */
function failsAt(tokens, decimal) {
  let group = null;
  return tokens.findIndex((token) => {
    if (!token) return false;
    const reading = token.readings[decimal];
    if (!reading) return true;
    if (!reading.group) return false;
    group ??= reading.group;
    return reading.group !== group;
  });
}

/** Month names, long and short, alone and as they stand beside a day (Polish and others differ). */
function monthNames(locales) {
  const names = new Set();
  for (const locale of locales) {
    for (const month of ["long", "short"]) {
      for (const options of [{ month }, { month, day: "numeric" }]) {
        const format = new Intl.DateTimeFormat(locale, { ...options, timeZone: "UTC" });
        for (let index = 0; index < 12; index += 1) {
          const { value } = format.formatToParts(Date.UTC(2024, index, 1)).find(({ type }) => type === "month");
          names.add(value.toLowerCase().replace(".", ""));
        }
      }
    }
  }
  return names;
}

/** Whether a cell is a date to a reader, in a supported format or not. */
function looksLikeDate(value) {
  if (splitDate(value)) return true;
  // 3/1/2025 1:00 PM; 01.03.25; 2025-03-01 12:00 CET
  if (/^(\d{4}([-/. ])\d{1,2}\2\d{1,2}|\d{1,2}([-/. ])\d{1,2}\3(\d{4}|\d{2}))(?!\d)/.test(value)) return true;
  // 20250301T1200; 2025-W09; 2025 Q1; Q1 2025
  if (/^\d{8}[T ]\d{4}|^\d{4}[- ]?[WQ]\d{1,2}\b|^[WQ]\d{1,2}[- /]?\d{4}$/i.test(value)) return true;
  const words = value.toLowerCase().match(/\p{L}+|\d+/gu) ?? [];
  return words.some((word) => MONTH_NAMES.has(word)) && words.some((word) => /^(\d{1,2}|\d{4})$/.test(word));
}

/** time: [hour, minute, second, fraction digits, offset], each possibly undefined. */
function splitDate(value) {
  const match =
    /^(\d{4})([-/.])(\d{1,2})(?:\2(\d{1,2}))?(?:(?:T| +)(\d{1,2}):(\d{2})(?::(\d{2})(?:[.,](\d+))?)?(?: *(Z|[+-]\d{2}(?::?\d{2})?))?)?$/i.exec(value);
  if (match) {
    // "2024.12" is a number; only a dash or slash makes year-month a date.
    if (match[4] === undefined && match[2] === ".") return null;
    return { order: "ymd", parts: [match[1], match[3], match[4] ?? 1], time: match.slice(5, 10) };
  }
  const local =
    /^(\d{1,2})([-/.])(\d{1,2})\2(\d{4})(?:[ T]+(\d{1,2}):(\d{2})(?::(\d{2}))?)?$/.exec(value);
  if (!local) return null;
  return {
    order: local[2] === "." ? "dmy" : "unknown",
    parts: [local[1], local[3], local[4]],
    time: local.slice(5, 8),
  };
}

function readDates(column, raw) {
  const split = raw.map((value, index) => {
    const row = index + 1;
    if (MISSING.test(value)) throw new TableParseError("date_missing", { column, row });
    const parts = splitDate(value);
    if (!parts) throw new TableParseError("date_invalid", { column, row, value });
    return parts;
  });

  const unknown = split.filter(({ order }) => order === "unknown");
  const dayFirst = unknown.some(({ parts }) => Number(parts[0]) > 12);
  const monthFirst = unknown.some(({ parts }) => Number(parts[1]) > 12);
  if (unknown.length && !dayFirst && !monthFirst) {
    const index = split.findIndex(({ order }) => order === "unknown");
    throw new TableParseError("date_ambiguous", { column, row: index + 1, value: raw[index] });
  }

  const zoned = Boolean(split[0].time[4]);
  const stamps = split.map(({ order, parts, time }, index) => {
    const numbers = parts.map(Number);
    const [year, month, day] =
      order === "ymd" ? numbers
      : order === "dmy" || dayFirst ? [numbers[2], numbers[1], numbers[0]]
      : [numbers[2], numbers[0], numbers[1]];
    const [hour, minute, second] = time.slice(0, 3).map((part) => Number(part ?? 0));
    const date = new Date(Date.UTC(year, month - 1, day, hour, minute, second));
    const offset = readOffset(time[4]);
    if (
      date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day || hour > 23 || minute > 59
      || second > 59 || offset === null || Boolean(time[4]) !== zoned
    ) {
      throw new TableParseError("date_invalid", {
        column, row: index + 1, value: raw[index],
      });
    }
    // Whole microseconds, which stay exact in a double.
    const fraction = Number((time[3] ?? "").slice(0, 6).padEnd(6, "0"));
    return { date, fraction, instant: (date.getTime() - offset * 60_000) * 1000 + fraction };
  });

  checkSequence(column, raw, stamps);
  const every = (size) => stamps.every(({ date, fraction }) => !fraction && date.getTime() % size === 0);
  const length = every(DAY) ? 10 : every(60_000) ? 16 : 19;
  return stamps.map(({ date, fraction }) => {
    const text = date.toISOString().slice(0, length).replace("T", " ");
    return fraction ? `${text}.${String(fraction).padStart(6, "0").replace(/0+$/, "")}` : text;
  });
}

/** Minutes east of UTC, or null if there is no such offset. */
function readOffset(text) {
  if (!text || /^z$/i.test(text)) return 0;
  const [hours, minutes] = [Number(text.slice(1, 3)), Number(text.slice(3).replace(":", ""))];
  if (hours > 14 || minutes > 59) return null;
  return (text[0] === "-" ? -1 : 1) * (hours * 60 + minutes);
}

function checkSequence(column, raw, stamps) {
  for (let index = 1; index < stamps.length; index += 1) {
    const step = stamps[index].instant - stamps[index - 1].instant;
    if (step > 0) continue;
    throw new TableParseError(step === 0 ? "date_duplicate" : "date_order", {
      column, row: index + 1, value: raw[index],
    });
  }
  // One time of day in all rows means whole days, which clock changes make 23 or 25 hours long.
  const dates = stamps.map(({ date }) => date);
  const sameTime = stamps.every(({ date, fraction }) =>
    date.getTime() % DAY === dates[0].getTime() % DAY && fraction === stamps[0].fraction);
  const points = sameTime ? dates.map(Number) : stamps.map(({ instant }) => instant);
  const steps = (sameTime && calendarMonths(dates)) || points.slice(1).map((point, index) => point - points[index]);
  const expected = mostCommon(steps);
  const broken = steps.findIndex((step) => step !== expected);
  if (broken === -1) return;
  throw new TableParseError("date_gap", {
    column, row: broken + 2, value: raw[broken + 1], previous: raw[broken],
  });
}

/** Steps in whole months when every date sits on the same day of its month or on its last day. */
function calendarMonths(dates) {
  const lastDay = (date) => new Date(date.getTime() + DAY).getUTCDate() === 1;
  const sameDay = dates.every((date) => date.getUTCDate() === dates[0].getUTCDate());
  if (!sameDay && !dates.every(lastDay)) return null;
  const index = (date) => date.getUTCFullYear() * 12 + date.getUTCMonth();
  const steps = dates.slice(1).map((date, i) => index(date) - index(dates[i]));
  return steps.every((step) => step > 0) ? steps : null;
}

function mostCommon(values) {
  const counts = new Map();
  for (const value of values) counts.set(value, (counts.get(value) ?? 0) + 1);
  return [...counts].sort((a, b) => b[1] - a[1] || a[0] - b[0])[0]?.[0];
}
