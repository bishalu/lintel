# no-timer-ordering (React)

**Why:** `setTimeout(fn, 0)` (or no delay) used to "let React finish rendering first" hides an ordering bug. It breaks
again under concurrent rendering, slower devices, or test fake timers.

**Flags:** `setTimeout(fn)` and `setTimeout(fn, 0)`, also as `window.setTimeout`,
`globalThis.setTimeout`, `self.setTimeout` and `global.setTimeout`. Another object's method, such as
`server.setTimeout(120000)`, and a `setTimeout` the file imports or declares itself are not flagged.

**Instead:** derive the value during render; or put the dependent work in an effect that depends on the state it
needs; or use a ref callback for DOM measurements. Real timers with a real delay (debounce, polling) are not flagged.

It is a lintel rule rather than a `no-restricted-syntax` entry, so a repo's own `no-restricted-syntax` list cannot
replace it.

**Known limits:** a delay held in a constant (`const NOW = 0`), and `setImmediate` or `queueMicrotask`, are not checked.
