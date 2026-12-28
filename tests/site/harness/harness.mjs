import { createRuler, renderResult } from "/site/js/view.mjs";

const load = async (name) => (await fetch(`../fixtures/${name}.json`)).json();
const [view, example] = await Promise.all([load("mock_view"), load("mock_example")]);
const byId = (id) => document.getElementById(id);

const { settings } = view.result;
const names = [settings.target, ...Object.keys(settings.availability)];
const options = new Map(names.map((name) => {
  const { role = "past_only", publication_delay: delay } = settings.availability[name] ?? {};
  return [name, { role, delay: delay || 1 }];
}));
options.set("newsletter_signups", { role: "skip", delay: 1 });
options.set("support_tickets", { role: "delayed", delay: 30 });
const state = { horizon: settings.horizon, maxLag: settings.max_lag, target: settings.target, options };
const ruler = createRuler(byId("ruler"), names, (name, option) => {
  options.set(name, option);
  ruler.update(state);
});
ruler.update(state);

const none = () => {};
const actions = { downloadChecklist: none, downloadResult: none, downloadTable: none, copyCall: async () => false };
renderResult(byId("result"), view, { timing: { total: 48.2, engine: 9.6 }, actions });

const done = 3;
const partial = { ...view, rows: view.rows.slice(0, done), withheld: [] };
renderResult(byId("partial"), partial, {
  example, pending: view.rows.slice(done).map(({ driver }) => driver),
});

renderResult(byId("refused"), {
  ...view, status: "refused", rows: [], withheld: [], python_call: null,
  check_messages: [{
    code: "missing_values", scope: "target", column: settings.target, severity: "blocking",
    text: `"${settings.target}" has 3 empty cells, the first in row 14. Fill them in and paste the table again.`,
  }],
}, { actions });
document.body.dataset.ready = "true";
