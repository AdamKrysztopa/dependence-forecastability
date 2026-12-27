// node harness/make_fixtures.mjs: rewrite ../fixtures/mock_*.json from the real bridge.
import { writeFile } from "node:fs/promises";
import { nativeScreen } from "./real_page.mjs";

const { example, view } = await nativeScreen();
const save = (name, text) => writeFile(new URL(`../fixtures/${name}.json`, import.meta.url), `${text}\n`);
await save("mock_view", JSON.stringify(view, null, 1));
await save("mock_example", JSON.stringify(example));
