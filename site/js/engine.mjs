const notBuilt = () => Promise.reject(new Error("engine not built yet"));

/** TableScreenRequest -> InputCheckReport */
export function inspectTable(_request) {
  return notBuilt();
}

/**
 * TableScreenRequest -> TableScreenView.
 * onProgress({ phase: "loading" | "screening", done, total, view? }); view is a partial TableScreenView.
 */
export function screenTable(_request, _onProgress) {
  return notBuilt();
}

/** -> ExampleTable */
export function exampleTable() {
  return notBuilt();
}

/** Stops a running screenTable; its promise must then reject with an error named "AbortError". */
export function cancel() {
  return notBuilt();
}
