import assert from "node:assert/strict";
import { test } from "node:test";

import { parseTable, TableParseError } from "../../site/js/parse_table.mjs";

const lines = (...rows) => rows.join("\n");
const fails = (input, code, where = {}) =>
  assert.throws(
    () => parseTable(input),
    (error) => {
      assert.ok(error instanceof TableParseError, String(error));
      assert.equal(error.code, code);
      for (const [key, value] of Object.entries(where)) {
        assert.equal(error[key] ?? error.details[key], value, key);
      }
      return true;
    },
  );

test("excel paste with decimal comma equals decimal dot", () => {
  const dot = parseTable("date\tsales\tprice\r\n2024-01-01\t10.5\t3.25\r\n2024-01-02\t11\t3.5\r\n");
  const comma = parseTable("date\tsales\tprice\r\n01.01.2024\t10,5\t3,25\r\n02.01.2024\t11\t3,5\r\n");
  assert.deepEqual(comma.columns, dot.columns);
  assert.deepEqual(comma.dateColumn, dot.dateColumn);
  assert.deepEqual(dot.columns, [
    { name: "sales", values: [10.5, 11] },
    { name: "price", values: [3.25, 3.5] },
  ]);
  assert.equal(dot.rowCount, 2);
  assert.deepEqual(dot.ignored, []);
});

test("semicolon csv", () => {
  const table = parseTable('sales;"price; net"\n1,5;2,25\n3;4\n');
  assert.deepEqual(table.columns, [
    { name: "sales", values: [1.5, 3] },
    { name: "price; net", values: [2.25, 4] },
  ]);
  assert.deepEqual(parseTable("sep=;\na;b\n1;2").columns[1].values, [2]);
});

test("comma csv with quoted decimal commas", () => {
  assert.deepEqual(parseTable('a,b\n"1,5","2,25"\n').columns[0].values, [1.5]);
});

test("thousands separators", () => {
  const read = (...cells) => parseTable(lines("a\tb", ...cells.map((c) => `${c}\t1`))).columns[0].values;
  assert.deepEqual(read("1 234,5", "12"), [1234.5, 12]);
  assert.deepEqual(read("1\u00a0234", "1\u202f234\u202f567"), [1234, 1234567]);
  assert.deepEqual(read("1\u2009234.5"), [1234.5]);
  assert.deepEqual(read("1.234,5", "2.000"), [1234.5, 2000]);
  assert.deepEqual(read("1,234.5", "2,000"), [1234.5, 2000]);
  assert.deepEqual(read("1'234.5", "2’000"), [1234.5, 2000]);
  assert.deepEqual(read("1,234,567", "1,234"), [1234567, 1234]);
});

test("ambiguous number format stops", () => {
  fails("sales\tprice\n980\t1\n1,234\t2\n", "ambiguous_number_format", {
    column: "sales", row: 3, value: "1,234", small: 1.234, large: 1234,
  });
  fails("sales\tprice\n1.234\t1\n", "ambiguous_number_format", { column: "sales", row: 2 });
});

test("another column or a leading zero settles the number format", () => {
  assert.equal(parseTable("a\tb\n1,234\t2,5\n").columns[0].values[0], 1.234);
  assert.equal(parseTable("a\tb\n1,234\t2.5\n").columns[0].values[0], 1234);
  assert.deepEqual(parseTable("a\tb\n0,123\t1\n1,234\t1\n").columns[0].values, [0.123, 1.234]);
  fails("a\tb\tc\n1,234\t2,5\t2.5\n", "ambiguous_number_format", { column: "a" });
});

test("one column with two number formats stops", () => {
  fails("a\tb\n1.5\t1\n2,5\t1\n", "mixed_number_format", { column: "a", row: 3, value: "2,5" });
});

test("date column with gaps, duplicates or wrong order stops", () => {
  const table = (...dates) => lines("day\ta\tb", ...dates.map((d) => `${d}\t1\t2`));
  fails(table("2024-01-01", "2024-01-02", "2024-01-03", "2024-01-05"), "date_gap", { column: "day", row: 5 });
  fails(table("2024-01-01", "2024-01-02", "2024-01-02"), "date_duplicate", { column: "day", row: 4 });
  fails(table("2024-01-03", "2024-01-02", "2024-01-01"), "date_order", { column: "day", row: 3 });
  fails(table("2024-01-01", "", "2024-01-03"), "date_missing", { column: "day", row: 3 });
  fails(table("2024-02-28", "2024-02-29", "2024-02-30"), "date_invalid", { column: "day", row: 4 });
  fails(table("2024-01-01", "2024-02-01", "2024-04-01", "2024-05-01"), "date_gap", { row: 4 });
});

test("date formats", () => {
  const dates = (...values) =>
    parseTable(lines("day\ta\tb", ...values.map((d) => `${d}\t1\t2`))).dateColumn.values;
  assert.deepEqual(dates("31.12.2023", "01.01.2024"), ["2023-12-31", "2024-01-01"]);
  assert.deepEqual(dates("31/12/2023", "01/01/2024"), ["2023-12-31", "2024-01-01"]);
  assert.deepEqual(dates("12/31/2023", "1/1/2024"), ["2023-12-31", "2024-01-01"]);
  assert.deepEqual(dates("2024-01", "2024-02", "2024-03"), ["2024-01-01", "2024-02-01", "2024-03-01"]);
  assert.deepEqual(dates("2024-01-31", "2024-02-29", "2024-03-31").length, 3);
  assert.deepEqual(dates("2024-01-01 00:00", "2024-01-01 01:00"), ["2024-01-01 00:00", "2024-01-01 01:00"]);
  assert.deepEqual(dates("2024-01-01 00:00:00", "2024-01-08 00:00:00"), ["2024-01-01", "2024-01-08"]);
  fails("day\ta\tb\n01/02/2024\t1\t2\n02/02/2024\t1\t2", "date_ambiguous", { column: "day", row: 2 });
  fails("day\ta\tb\n13/02/2024\t1\t2\n02/14/2024\t1\t2", "date_invalid", { row: 3 });
});

test("xlsx file is refused with instructions", async () => {
  const { strings } = await import("../../site/js/strings.mjs");
  fails(new Uint8Array([0x50, 0x4b, 3, 4, 20, 0]), "spreadsheet_file");
  fails(new Uint8Array([0xd0, 0xcf, 0x11, 0xe0, 0xa1]), "spreadsheet_file");
  fails("PK\u0003\u0004abc", "spreadsheet_file");
  fails(new Uint8Array([1, 0, 2]), "binary_file");
  assert.match(strings.parseErrors.spreadsheet_file, /copy/i);
  assert.match(strings.parseErrors.spreadsheet_file, /CSV/);
});

test("every parse error has a message whose placeholders are supplied", async () => {
  const { strings } = await import("../../site/js/strings.mjs");
  const { readFile } = await import("node:fs/promises");
  const source = await readFile(new URL("../../site/js/parse_table.mjs", import.meta.url), "utf8");
  const codes = new Set(
    [...source.matchAll(/"((?:date|header|row|duplicate|mixed|ambiguous|spreadsheet|binary|empty|one|no|too|unclosed)_[a-z_]+)"/g)]
      .map((match) => match[1]),
  );
  assert.deepEqual([...codes].sort(), Object.keys(strings.parseErrors).sort());
});

test("empty cells become missing and short rows are padded", () => {
  const { columns } = parseTable("a\tb\tc\n1\t\t3\n4\t5\n#N/A\t6\t7\n");
  assert.deepEqual(columns.map(({ values }) => values), [[1, 4, null], [null, 5, 6], [3, null, 7]]);
});

test("trailing blank rows and columns are dropped, blank rows inside are kept", () => {
  const table = parseTable("a\tb\t\n1\t2\t\n\t\t\n3\t4\t\n\t\t\n\n");
  assert.deepEqual(table.columns.map(({ values }) => values), [[1, null, 3], [2, null, 4]]);
});

test("text, empty and second date columns are reported as ignored", () => {
  const table = parseTable(
    lines("day\ta\tshop\tnote\tb\tshipped\tc",
      "2024-01-01\t1\tNorth\t\t2\t2024-02-01\t7",
      "2024-01-02\t1\tSouth\t\t2\t2024-02-01\tclosed",
      "2024-01-03\t1\tSouth\t\t2\t2024-02-01\t8"),
  );
  assert.deepEqual(table.columns.map(({ name }) => name), ["a", "b"]);
  assert.deepEqual(table.ignored.map(({ name, reason }) => [name, reason]), [
    ["shop", "text"], ["note", "empty"], ["shipped", "second_date"], ["c", "mixed"],
  ]);
  assert.equal(table.ignored[3].row, 3);
});

test("signs, percentages, currency and exponents", () => {
  const { columns } = parseTable("a\tb\tc\td\n-5\t15%\t€ 12.5\t1.5E+03\n(7)\t0%\t€ 3\t2\n−2\t5 %\t€ 4\t3\n");
  assert.deepEqual(columns.map(({ values }) => values), [
    [-5, -7, -2], [15, 0, 5], [12.5, 3, 4], [1500, 2, 3],
  ]);
});

test("header problems stop", () => {
  fails("2024-01-01\t1\t2\n2024-01-02\t3\t4", "header_required", { row: 1 });
  fails("a\ta\n1\t2", "duplicate_name", { column: "a", row: 1 });
  fails("a\t\tb\n1\t2\t3", "header_missing", { row: 1, position: 2, previous: "a" });
});

test("tables that cannot be screened stop", () => {
  fails("", "empty_input");
  fails("sales\n1\n2", "one_column");
  fails("a\tb", "no_rows");
  fails("sales\tshop\n1\tNorth", "too_few_numeric_columns", { count: 1 });
  fails("a,b\n1,5,2,5\n", "row_too_long", { row: 2, expected: 2 });
  fails('a,b\n"1,2\n', "unclosed_quote", { row: 2 });
});

test("file encodings", () => {
  const latin = new Uint8Array([...("caf\u00e9;b\n1;2")].map((c) => c.charCodeAt(0)));
  assert.equal(parseTable(latin).columns[0].name, "café");
  const utf16 = new Uint8Array([0xff, 0xfe, ...[..."a\tb\n1\t2"].flatMap((c) => [c.charCodeAt(0), 0])]);
  assert.deepEqual(parseTable(utf16).columns[1].values, [2]);
  assert.equal(parseTable("\ufeffa,b\n1,2").columns[0].name, "a");
});
