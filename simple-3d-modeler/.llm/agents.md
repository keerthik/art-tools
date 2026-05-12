# Config-based modifications
For any functionality described with input combinations (key bindings, hotkeys, key combinations, or descriptions of keyboard actions), always implement via `input_manager` by adding items to `assets/config/keybindings.json`.
When instructed to "turn X into a preference", encode the state of X as currently hardcoded into `preferences.py` and `assets/config/preferences.json` as needed.
Whenever new items are added to `assets/config/*`, it should also be added to `assets/default/*`.

# Operations catalog
`assets/defaults/operations.json` is the canonical catalog of operations the tool supports, grouped by category. Whenever support for a new operation is added, or an existing operation's id, description, recordable status, or params change, update `operations.json` to keep it in sync.

# Executing python
For executing any python code in this project (eg: tests), always favor `uv run *`.