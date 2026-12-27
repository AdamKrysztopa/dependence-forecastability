const MISSING = /^(|-|–|#?n\/a|na|nan|null|#[a-z0-9/]+[!?])$/i;
const SPACES = /[\s\u00a0\u2009\u202f]/g;
const AFFIX = /^([$€£¥])?(.*?)(%|€|£|\$|zł|PLN|EUR|USD|GBP)?$/i;
const DAY = 86_400_000;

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

/** Parse pasted text or file bytes. Rows in errors are sheet rows: the header is row 1. */
export function parseTable(input) {
  const text = typeof input === "string" ? input : decodeBytes(input);
  if (/^PK\x03\x04/.test(text)) throw new TableParseError("spreadsheet_file");
  if (text.includes("\u0000")) throw new TableParseError("binary_file");

  const { header, rows, firstRow } = readGrid(text.replace(/^\ufeff/, ""));
  const cells = header.map((name, index) => ({
    name,
    raw: rows.map((row) => (row[index] ?? "").trim()),
  }));

  const kept = cells.filter(({ name, raw }) => name || raw.some(Boolean));
  checkHeader(kept, firstRow);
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
        dateColumn = { name, values: readDates(name, raw, firstRow) };
        kind = "date";
      }
    } else {
      const tokens = readTokens(raw);
      const bad = tokens.findIndex((token) => token && !token.readings);
      if (bad === -1) {
        numeric.push({ name, tokens });
      } else {
        const numbers = tokens.filter((token) => token?.readings).length;
        ignored.push({
          name,
          reason: numbers * 2 > filled.length ? "mixed" : "text",
          row: firstRow + bad,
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
  const { columns, decimals } = resolveNumbers(numeric, firstRow);
  return { columns, dateColumn, ignored, rowCount: rows.length, layout, decimals };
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
  let skipped = 0;
  let delimiter = null;
  const hint = /^sep=(.)\r?\n/i.exec(text);
  if (hint) {
    delimiter = hint[1];
    text = text.slice(hint[0].length);
    skipped = 1;
  }

  const candidates = delimiter ? [delimiter] : ["\t", ";", ","];
  let best = null;
  let failure = null;
  for (const candidate of candidates) {
    let records;
    try {
      records = splitRecords(text, candidate);
    } catch (error) {
      failure ??= error;
      continue;
    }
    const blank = (record) => record.every((cell) => !cell.trim());
    while (records.length && blank(records.at(-1))) records.pop();
    const start = records.findIndex((record) => !blank(record));
    if (start === -1) throw new TableParseError("empty_input");
    const header = records[start].map((cell) => cell.trim());
    if (header.length < 2) continue;
    const rows = records.slice(start + 1);
    const long = rows.findIndex((row) => row.slice(header.length).some((cell) => cell.trim()));
    const grid = { header, rows, long, firstRow: skipped + start + 2 };
    if (long === -1) {
      best = grid;
      break;
    }
    best ??= grid;
  }
  if (!best) throw failure ?? new TableParseError("one_column");
  if (best.long !== -1) {
    throw new TableParseError("row_too_long", {
      row: best.firstRow + best.long,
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
  let openedAt = 0;
  for (let index = 0; index < text.length; index += 1) {
    const char = text[index];
    if (quoted) {
      if (char !== '"') cell += char;
      else if (text[index + 1] === '"') {
        cell += '"';
        index += 1;
      } else quoted = false;
    } else if (char === '"' && cell === "") {
      quoted = true;
      openedAt = records.length + 1;
    } else if (char === delimiter) {
      record.push(cell);
      cell = "";
    } else if (char === "\n" || char === "\r") {
      if (char === "\r" && text[index + 1] === "\n") index += 1;
      record.push(cell);
      records.push(record);
      record = [];
      cell = "";
    } else cell += char;
  }
  if (quoted) throw new TableParseError("unclosed_quote", { row: openedAt });
  if (cell || record.length) records.push([...record, cell]);
  return records;
}

function checkHeader(columns, firstRow) {
  const row = firstRow - 1;
  const seen = new Set();
  const isValue = (name) => splitDate(name) || readTokens([name])[0]?.readings;
  const value = columns.find(({ name }) => name && isValue(name));
  if (value) throw new TableParseError("header_required", { row, value: value.name });
  columns.forEach(({ name }, index) => {
    if (!name) {
      const previous = columns[index - 1]?.name ?? null;
      throw new TableParseError("header_missing", { row, position: index + 1, previous });
    }
    if (seen.has(name)) throw new TableParseError("duplicate_name", { column: name, row });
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

function resolveNumbers(numeric, firstRow) {
  const options = numeric.map(({ name, tokens }) => {
    const fits = [".", ","].filter((decimal) => failsAt(tokens, decimal) === -1);
    if (!fits.length) {
      const row = Math.max(failsAt(tokens, "."), failsAt(tokens, ","));
      throw new TableParseError("mixed_number_format", {
        column: name,
        row: firstRow + row,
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
          row: firstRow + differs,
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

function splitDate(value) {
  const match =
    /^(\d{4})([-/.])(\d{1,2})(?:\2(\d{1,2}))?(?:[T ]+(\d{1,2}):(\d{2})(?::(\d{2})(?:\.0+)?)?Z?)?$/.exec(value);
  if (match) {
    // "2024.12" is a number; only a dash or slash makes year-month a date.
    if (match[4] === undefined && match[2] === ".") return null;
    return { order: "ymd", parts: [match[1], match[3], match[4] ?? 1], time: match.slice(5, 8) };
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

function readDates(column, raw, firstRow) {
  const split = raw.map((value, index) => {
    const row = firstRow + index;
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
    throw new TableParseError("date_ambiguous", { column, row: firstRow + index, value: raw[index] });
  }

  const dates = split.map(({ order, parts, time }, index) => {
    const numbers = parts.map(Number);
    const [year, month, day] =
      order === "ymd" ? numbers
      : order === "dmy" || dayFirst ? [numbers[2], numbers[1], numbers[0]]
      : [numbers[2], numbers[0], numbers[1]];
    const [hour, minute, second] = time.map((part) => Number(part ?? 0));
    const stamp = Date.UTC(year, month - 1, day, hour, minute, second);
    const date = new Date(stamp);
    if (date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day || hour > 23) {
      throw new TableParseError("date_invalid", {
        column, row: firstRow + index, value: raw[index],
      });
    }
    return date;
  });

  checkSequence(column, raw, dates, firstRow);
  const daily = dates.every((date) => date.getTime() % DAY === 0);
  return dates.map((date) => date.toISOString().slice(0, daily ? 10 : 16).replace("T", " "));
}

function checkSequence(column, raw, dates, firstRow) {
  for (let index = 1; index < dates.length; index += 1) {
    const step = dates[index] - dates[index - 1];
    if (step > 0) continue;
    throw new TableParseError(step === 0 ? "date_duplicate" : "date_order", {
      column, row: firstRow + index, value: raw[index],
    });
  }
  const months = calendarMonths(dates);
  const steps = months ?? dates.slice(1).map((date, index) => date - dates[index]);
  const expected = mostCommon(steps);
  const broken = steps.findIndex((step) => step !== expected);
  if (broken === -1) return;
  throw new TableParseError("date_gap", {
    column, row: firstRow + broken + 1, value: raw[broken + 1], previous: raw[broken],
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
