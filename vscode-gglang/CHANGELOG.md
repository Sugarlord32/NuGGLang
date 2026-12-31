# Changelog

All notable changes to the GGLang VS Code extension are documented in this
file.

## [1.1.0] - 2026-12-30

### Added

- Highlighting for the `maybe` boolean literal and several playful builtins,
  plus a few matching snippets.
- `gglang.startQuest` — **GGLang: Start Quest** command: pick any built-in
  teaching quest in a Quick Pick and open a **GGLang Quest** terminal running
  `quest <id>`. The picker includes the extra-hard, super-expert, and
  champion's-road quests too.
- Highlighting for the bare `to_str` and `to_s` builtins.

## [1.0.0] - 2026-12-30

### Added

- Language registration for GGLang: language id `gg`, aliases `GGLang` and
  `gg`, and `.gg` file extension.
- TextMate grammar (`source.gg`) covering comments, double-quoted strings with
  escapes and recursive `#{ ... }` interpolation, single-quoted strings, quoted
  symbols and symbols, numeric literals (hex, binary, octal, floats with
  exponents, integers with underscores), keywords, built-in types and aliases,
  instance variables, constants/class names, method definitions, function
  calls, built-in functions, operators (belts `-->`, `->>`, `~~>`, `-:>`;
  parallel-universe markers `--<`, `>--`; ranges, compound assignments,
  comparisons, logical/arithmetic, reference `&`), and punctuation.
- Highlighting for immutable/mutable reference syntax (`&x`, `&mut x`) and
  class-method visibility modifiers (`private`, `public`, `mut`).
- Language configuration with `#` line comments, brackets, auto-closing pairs,
  surrounding pairs, block folding markers, indentation rules, and a word
  pattern.
- Snippets for `def`, `class` with `initialize`, `if`/`elsif`/`else`,
  `unless`, `while`, `for ... in`, `begin`/`rescue`/`ensure`, `case`/`when`,
  typed and inferred variables, `const`, belts (`-->`, `->>`, `~~>`, `-:>`),
  flat and nested parallel universes (`--< ... >--`), `main(ARGV)`, immutable
  and mutable reference parameters (`ref`, `refmut`), private/public method
  shortcuts (`privdef`, `pubdef`), and typed method definitions.
- Commands:
  - `gglang.runFile` — **GGLang: Run File** (saves the file and runs it in a
    reusable **GGLang** terminal).
  - `gglang.checkFile` — **GGLang: Check File** (runs `--check` and reports
    `syntax OK` or errors in the **GGLang** Output channel, with diagnostics
    parsed from `path:line:column: message`, including `TimelineCasualtyError`
    diagnostics for orphaned parallel-universe branches).
  - `gglang.startRepl` — **GGLang: Start REPL** (opens a **GGLang REPL**
    terminal and runs `repl`).
- Editor title buttons, Explorer context-menu entries, Command Palette entries,
  and keybindings (`Ctrl+Alt+R` / `Cmd+Alt+R` to run, `Ctrl+Alt+C` /
  `Cmd+Alt+C` to check) for `.gg` files.
- `gglang.executable` configuration setting (default `gglang`), supporting a
  command with arguments such as `python3 -m gglang`.
- Apache-2.0 LICENSE file and packaging support via
  `@vscode/vsce package`.
