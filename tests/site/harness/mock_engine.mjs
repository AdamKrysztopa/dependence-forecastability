// Served in place of site/js/engine.mjs by screenshots.mjs.
const load = async (name) => (await fetch(`/tests/site/fixtures/${name}.json`)).json();

export const requests = (globalThis.mockRequests = []);
export const inspectTable = async () => (await load("mock_view")).result.checks;
export const exampleTable = () => load("mock_example");
export const cancel = async () => {};
export const prepare = () => {};
export const downloadSize = async () => 42_000_000;

export async function screenTable(request, onProgress) {
  requests.push(request);
  const view = await load("mock_view");
  const names = Object.keys(request.availability);
  const rows = view.rows.filter(({ driver }) => names.includes(driver));
  onProgress({ phase: "loading" });
  onProgress({ phase: "screening", done: 3, total: names.length, view: { ...view, rows: rows.slice(0, 3), withheld: [] } });
  await new Promise((resolve) => setTimeout(resolve, 300));
  return { ...view, rows, withheld: [], check_messages: [] };
}
