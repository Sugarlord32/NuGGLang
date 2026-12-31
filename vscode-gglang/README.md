# GGLang for Visual Studio Code

Official VS Code support for **GGLang** (`.gg`), a small, dependency-free,
Ruby-inspired programming language.

## Features

- **Syntax highlighting** for `.gg` files via a TextMate grammar (`source.gg`):
  - Line comments (`# ...`) that do not swallow `#` inside strings.
  - Double-quoted strings with escapes and `#{ ... }` interpolation (nested
    expressions are highlighted recursively), single-quoted strings with `\\`
    and `\'` escapes, quoted symbol strings (`:"..."`), and symbols (`:name`).
  - Numeric literals: hexadecimal (`0xFF`), binary (`0b1010`), octal (`0o755`),
    floats with exponents (`1.5e-3`), and integers with underscores (`1_000`).
  - Keywords, built-in type names and aliases, constants, instance variables,
    method definitions, function calls, built-in functions, and all operators
    including belts (`-->`, `->>`, `~~>`, `-:>`), parallel-universe markers
    (`--<`, `>--`), ranges, compound assignments,
    comparisons, and logical/arithmetic operators.
- **Language configuration**:
  - `#` line comments.
  - Bracket matching and auto-closing for `()`, `[]`, `{}`, `"`, and `'`.
  - Indentation and folding for `def`/`class`/`if`/`unless`/`while`/`until`/
    `for`/`begin`/`case`/`loop` blocks with `end`, plus `else`, `elsif`, `when`,
    `rescue`, and `ensure`.
- **GGLang belt and parallel-universe syntax**: highlights `->>` (tap belt), `--<` and
  `>--` (parallel-universe split and merge), plus snippets for both flat and
  nested universes.
- **References and method visibility**: highlights immutable `&x` references,
  mutable `&mut x` references, and `private` / `public` method modifiers.
  Snippets cover immutable and mutable reference parameters plus private and
  public one-line method definitions.
- **Fun builtins**: highlights `maybe` as a boolean literal and the playful
  builtins `dice`, `coinflip`, `pick`, `shuffle`, `fortune`, and `pray`.
  Snippets cover `maybe`, `pray()`, and `dice(...)`.
- **Snippets** for common GGLang constructs (see the table below).
- **Run File** command: saves the current `.gg` file and runs it in an
  integrated terminal named **GGLang**.
- **Check File** command: runs `<gglang.executable> --check <file>` in the
  background, reports the result in the **GGLang** Output channel, and turns
  `path:line:column: message` errors into Problems-panel diagnostics.
- **Start REPL** command: opens a **GGLang REPL** terminal running
  `<gglang.executable> repl`.
- **Start Quest** command: shows the built-in teaching quests in a Quick Pick
  and opens a **GGLang Quest** terminal running `<gglang.executable> quest <id>`.
- Configurable interpreter command via the `gglang.executable` setting.

## Requirements

- VS Code 1.75.0 or newer.
- The `gglang` interpreter must be installed and available on your `PATH`, or
  configured through `gglang.executable`.

From a checkout of the GGLang repository, install the interpreter in editable
mode:

```sh
pip install -e .
```

This provides the `gglang` command used by default.

## Installation

This extension is distributed as a VSIX package. Install `gglang-1.1.0.vsix`
either from the command line:

```sh
code --install-extension gglang-1.1.0.vsix
```

or from VS Code via **Extensions: Install from VSIX...** in the Command Palette.

## Usage

Open any `.gg` file. The status bar language mode should read **GGLang** (or
`gg`).

- Click the **Run File** (play) or **Check File** (check) buttons in the editor
  title bar.
- Right-click a `.gg` file in the Explorer and choose **GGLang: Run File** or
  **GGLang: Check File**.
- Use the Command Palette (`Ctrl+Shift+P` / `Cmd+Shift+P`) and run one of the
  **GGLang:** commands.
- Use the keybindings in a GGLang editor:

| Command | Windows / Linux | macOS |
| --- | --- | --- |
| Run File | `Ctrl+Alt+R` | `Cmd+Alt+R` |
| Check File | `Ctrl+Alt+C` | `Cmd+Alt+C` |

### Commands

| Command | ID | Behavior |
| --- | --- | --- |
| **GGLang: Run File** | `gglang.runFile` | Saves the active `.gg` editor (if it is not a `.gg` file, prompts you to choose one) and runs `<gglang.executable> <file>` in a terminal named **GGLang**. An existing **GGLang** terminal is reused. |
| **GGLang: Check File** | `gglang.checkFile` | Saves the file and runs `<gglang.executable> --check <file>` via `child_process.execFile`. Output appears in the **GGLang** Output channel: successful checks print `syntax OK`, failures print stderr and publish diagnostics parsed from `path:line:column: message` lines. |
| **GGLang: Start REPL** | `gglang.startRepl` | Opens a terminal named **GGLang REPL** and runs `<gglang.executable> repl`. |
| **GGLang: Start Quest** | `gglang.startQuest` | Lets you pick one of the built-in teaching quests, then opens a terminal named **GGLang Quest** running `<gglang.executable> quest <id>`. |

When Run File or Check File is invoked from the Command Palette with no active
`.gg` editor, a file picker is shown. Unsaved `.gg` documents are saved first;
if you cancel the save dialog, the command is cancelled.

### Configuration

| Setting | Default | Description |
| --- | --- | --- |
| `gglang.executable` | `gglang` | Command or path used to invoke the GGLang interpreter. May include arguments, for example `python3 -m gglang`. Quote paths that contain spaces, for example `"/opt/My Tools/gglang"` or `"/opt/My Tools/python3" -m gglang`. |

The setting is read each time a command runs, so changes take effect without
reloading VS Code. For a project-local virtual environment you can set it in
workspace settings:

```json
{
  "gglang.executable": "${workspaceFolder}/.venv/bin/gglang"
}
```

Example using the module entry point without installing the console script:

```json
{
  "gglang.executable": "python3 -m gglang"
}
```

### Snippets

Type the prefix in a `.gg` file and press `Tab` (or accept the suggestion).

| Prefix | Description |
| --- | --- |
| `def` | Function definition |
| `class` | Class definition with an `initialize` method |
| `if` | `if` / `elsif` / `else` block |
| `unless` | `unless` block |
| `while` | `while` loop |
| `for` | `for ... in ... end` loop |
| `begin` | `begin` / `rescue` / `ensure` block |
| `case` | `case` / `when` / `else` block |
| `var` | Typed variable declaration (`name: Type = value`) |
| `infer` | Inferred-type declaration (`name := value`) |
| `const` | Constant declaration |
| `pipe` | Pipe step (`-->`) |
| `coerce` | Coercion pipe (`~~>`) with `_` placeholder |
| `assignpipe` | Assignment pipe (`-:>`) |
| `tap` | Tap pipe: run a step for side effects but keep the value (`->>`) |
| `universe` | Parallel universe with two branches and a `>--` merge step |
| `nesteduniverse` | Parallel universe whose branches contain their own sub-universes |
| `main` | `main(ARGV)` entry point |
| `ref` | Immutable reference parameter (`&name: Type`) |
| `refmut` | Mutable reference parameter (`&mut name: Type`) |
| `privdef` | Private method (`private def ...`) |
| `pubdef` | Explicitly public method (`public def ...`) |
| `maybe` | Random boolean literal (`maybe`, 50/50 true or false) |
| `pray` | Built-in no-op `pray()` call |
| `dice` | Dice roll (`dice(20)`) |
| `method` | Method definition with typed parameter and return type |

## How Check File output becomes diagnostics

`gglang --check <file>` reports syntax errors in this shape:

```text
syntax error at /path/to/main.gg:3:7: unexpected token 'end'
```

The extension strips the optional `syntax error at ` prefix, parses
`path:line:column: message`, and adds an error diagnostic at that position in
the Problems panel with source `gglang`. A successful check clears previous
diagnostics for the file and logs `syntax OK`.

## Troubleshooting

- **"GGLang executable 'gglang' was not found"** — the interpreter is not on
  `PATH`. Run `pip install -e .` from the GGLang repository root, or set
  `gglang.executable` to the full path of the interpreter (or to
  `python3 -m gglang`).
- **Run File opens a terminal but the command fails** — check the **GGLang**
  terminal for the shell error. The Run, REPL, and Quest commands send a quoted
  command line to your default integrated terminal.
- **Paths containing spaces or quotes** — file paths passed to the terminal are
  quoted in POSIX single-quoted form (`'...'`, with embedded quotes escaped as
  `'\''`). Check File uses `child_process.execFile` and passes arguments
  without shell quoting, so any path works. On Windows, the Run, REPL, and
  Quest commands assume a shell that understands POSIX single quoting (for example
  Git Bash, WSL, or PowerShell for simple paths); if your default terminal is
  `cmd.exe`, configure a POSIX-style default profile or invoke the interpreter
  directly with Check File.
- **Output window is hidden** — run **View: Output** and choose **GGLang** from
  the channel dropdown.

## Development

The extension has no build step and no npm dependencies. `extension.js` is
plain CommonJS and loads only Node's built-in `child_process` and `path`
modules plus `vscode`.

Files:

- `package.json` — manifest, contributions, commands, menus, keybindings, and
  configuration.
- `syntaxes/gg.tmLanguage.json` — TextMate grammar for `source.gg`.
- `language-configuration.json` — comments, brackets, folding, indentation, and
  word pattern.
- `snippets/gg.json` — snippets.
- `extension.js` — command implementations.
- `README.md`, `CHANGELOG.md`, `LICENSE`, `.vscodeignore`.

Validate changes:

```sh
python3 -m json.tool package.json > /dev/null
python3 -m json.tool language-configuration.json > /dev/null
python3 -m json.tool syntaxes/gg.tmLanguage.json > /dev/null
python3 -m json.tool snippets/gg.json > /dev/null
node --check extension.js
```

To try the extension without packaging, open this `vscode-gglang` folder in VS
Code and press `F5` to launch an Extension Development Host. You can also copy
or symlink the folder into `~/.vscode/extensions/gglang.gglang-1.1.0`.

## Packaging

From this directory:

```sh
npx --yes @vscode/vsce package --allow-missing-repository \
  --baseContentUrl https://github.com/Sugarlord32/GGLang/blob/main/vscode-gglang/ \
  --baseImagesUrl https://github.com/Sugarlord32/GGLang/raw/main/vscode-gglang/
```

The base URL flags let `vsce` validate relative links (such as `LICENSE`) when
the manifest has no repository field. This produces `gglang-1.1.0.vsix` in the
extension directory. The package includes `package.json`, `extension.js`, the
grammar, language configuration, snippets, README, CHANGELOG, and LICENSE.

To verify the archive contents:

```sh
unzip -l gglang-1.1.0.vsix
```

## License

Apache-2.0. See [LICENSE](LICENSE).
