/** The columns of a TableScreenRequest as CSV text; every number reads back to the same value. */
export function tableCsv({ columns }) {
  const field = (name) => (/[",\r\n]/.test(name) ? `"${name.replaceAll('"', '""')}"` : name);
  const rows = columns[0].values.map((_, row) =>
    columns.map(({ values }) => (values[row] === null ? "" : String(values[row]))).join(","));
  return [columns.map(({ name }) => field(name)).join(","), ...rows, ""].join("\n");
}
