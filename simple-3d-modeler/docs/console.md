# Console

Captures `stdout` / `stderr` and unhandled exceptions, displaying them as colored log output. Regular `print` statements appear as normal text; Python tracebacks are syntax-highlighted per line:

- Traceback header (`Traceback (most recent call last):`) — red.
- File/line references (`  File "...", line N`) — light blue.
- Code context lines (inside a traceback block) — yellow.
- Caret/squiggle lines (`^^^^`) — orange.
- Error type (`ValueError`, `RuntimeError`, ...) — red.
- Error message (everything after the error type on the same line) — light red.

A global `sys.excepthook` hook routes unhandled exceptions through the same coloring path.

## Interactions

- **Right-click** — Opens a context menu. In addition to the standard QTextEdit entries (Copy, Select All, ...), the menu includes a **Clear** action that empties the log and resets the traceback-coloring state.

The text area is otherwise read-only.
