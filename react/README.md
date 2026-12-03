# lintel/react

`base` plus `eslint-plugin-react-hooks` (recommended, including the React Compiler rules) and banned syntax.

## no-timer-ordering

**Why:** `setTimeout(fn, 0)` (or no delay) used to "let React finish rendering first" hides an ordering bug. It breaks
again under concurrent rendering, slower devices, or test fake timers.

**Instead:** derive the value during render; or put the dependent work in an effect that depends on the state it
needs; or use a ref callback for DOM measurements. Real timers with a real delay (debounce, polling) are not flagged.
