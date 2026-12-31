'use strict';

const cp = require('child_process');
const path = require('path');
const vscode = require('vscode');

const DEFAULT_EXECUTABLE = 'gglang';
const OUTPUT_CHANNEL_NAME = 'GGLang';
const RUN_TERMINAL_NAME = 'GGLang';
const REPL_TERMINAL_NAME = 'GGLang REPL';
const QUEST_TERMINAL_NAME = 'GGLang Quest';
const DIAGNOSTIC_SOURCE = 'gglang';

const QUEST_CHOICES = [
  { id: 'belt-basics', label: '1. Belt Basics', detail: 'def and -->' },
  { id: 'tap-and-assign', label: '2. Tap & Assign', detail: '->> and -:>' },
  { id: 'coercion-belt', label: '3. Coercion Belt', detail: 'typed params, ~~>, and _' },
  { id: 'references', label: '4. Reference Rules', detail: '&, &mut, and reference parameters' },
  { id: 'exceptions', label: '5. Safe Landing', detail: 'begin, rescue, and raise' },
  { id: 'classes', label: '6. Class Act', detail: 'classes, @ivars, and private methods' },
  { id: 'universes', label: '7. Split the Timeline', detail: '--< ... >--, _, and >-- sum' },
  { id: 'fun-and-maybe', label: '8. Chaos Carnival', detail: 'maybe and random builtins' },
  { id: 'closure-counter', label: '9. Closure Counter', detail: 'closures and returned functions' },
  { id: 'flatten-thyself', label: '10. Flatten Thyself', detail: 'recursion and nested lists' },
  { id: 'stack-machine', label: '11. Stack Attack', detail: 'classes, private helpers, and errors' },
  { id: 'champions-road', label: '12. Champion\'s Road', detail: 'belts, refs, universes, and classes together' },
];

let outputChannel;
let diagnosticCollection;
let replTerminal;
let questTerminal;

function activate(context) {
  outputChannel = vscode.window.createOutputChannel(OUTPUT_CHANNEL_NAME);
  diagnosticCollection = vscode.languages.createDiagnosticCollection('gglang');

  context.subscriptions.push(
    outputChannel,
    diagnosticCollection,
    vscode.commands.registerCommand('gglang.runFile', (uri) => runFile(uri)),
    vscode.commands.registerCommand('gglang.checkFile', (uri) => checkFile(uri)),
    vscode.commands.registerCommand('gglang.startRepl', () => startRepl()),
    vscode.commands.registerCommand('gglang.startQuest', () => startQuest())
  );

  if (typeof vscode.window.onDidCloseTerminal === 'function') {
    context.subscriptions.push(
      vscode.window.onDidCloseTerminal((terminal) => {
        if (terminal === replTerminal) {
          replTerminal = undefined;
        }
        if (terminal === questTerminal) {
          questTerminal = undefined;
        }
      })
    );
  }
}

function deactivate() {
  for (const terminal of [replTerminal, questTerminal]) {
    if (terminal) {
      try {
        terminal.dispose();
      } catch (_error) {
        // The terminal may already have been closed by the user.
      }
    }
  }
  replTerminal = undefined;
  questTerminal = undefined;
}

// ---------------------------------------------------------------------------
// Shell / command helpers
// ---------------------------------------------------------------------------

/**
 * Quote one argument for a POSIX-style shell using single quotes.
 * Embedded single quotes are emitted as '\''.
 */
function quoteShellArg(value) {
  return "'" + String(value).replace(/'/g, "'\\''") + "'";
}

/**
 * Split the configured executable string into argv-style tokens.
 * Supports single quotes, double quotes, and backslash escapes.
 */
function splitCommandLine(input) {
  const tokens = [];
  let current = '';
  let quote = null;
  let started = false;

  for (let i = 0; i < input.length; i += 1) {
    const ch = input[i];

    if (quote === "'") {
      if (ch === "'") {
        quote = null;
      } else {
        current += ch;
      }
      continue;
    }

    if (quote === '"') {
      if (ch === '"') {
        quote = null;
      } else if (
        ch === '\\' &&
        i + 1 < input.length &&
        (input[i + 1] === '"' || input[i + 1] === '\\')
      ) {
        current += input[i + 1];
        i += 1;
      } else {
        current += ch;
      }
      continue;
    }

    if (ch === "'" || ch === '"') {
      quote = ch;
      started = true;
    } else if (/\s/.test(ch)) {
      if (started) {
        tokens.push(current);
        current = '';
        started = false;
      }
    } else if (ch === '\\' && i + 1 < input.length) {
      current += input[i + 1];
      started = true;
      i += 1;
    } else {
      current += ch;
      started = true;
    }
  }

  if (started) {
    tokens.push(current);
  }
  return tokens;
}

function getExecutableConfig() {
  const configured = vscode.workspace
    .getConfiguration('gglang')
    .get('executable', DEFAULT_EXECUTABLE);
  const raw = (typeof configured === 'string' ? configured : '').trim();
  if (!raw) {
    return null;
  }
  const tokens = splitCommandLine(raw);
  if (tokens.length === 0) {
    return null;
  }
  return {
    raw,
    tokens,
    command: tokens[0],
    args: tokens.slice(1),
  };
}

function buildShellCommand(tokens, extraArgs) {
  return tokens.concat(extraArgs).map(quoteShellArg).join(' ');
}

function formatCommand(tokens) {
  return tokens
    .map((token) => (/\s/.test(token) ? quoteShellArg(token) : token))
    .join(' ');
}

function execFileAsync(command, args, options) {
  return new Promise((resolve) => {
    cp.execFile(
      command,
      args,
      Object.assign({ maxBuffer: 10 * 1024 * 1024, windowsHide: true }, options || {}),
      (error, stdout, stderr) => {
        const out = String(stdout || '');
        const err = String(stderr || '');
        if (!error) {
          resolve({ code: 0, signal: null, stdout: out, stderr: err });
          return;
        }
        if (typeof error.code === 'number') {
          resolve({ code: error.code, signal: error.signal || null, stdout: out, stderr: err });
          return;
        }
        if (error.signal) {
          resolve({ code: null, signal: error.signal, stdout: out, stderr: err });
          return;
        }
        resolve({ code: null, signal: null, error, stdout: out, stderr: err });
      }
    );
  });
}

// ---------------------------------------------------------------------------
// Target resolution and saving
// ---------------------------------------------------------------------------

function isGgDocument(document) {
  if (!document) {
    return false;
  }
  return document.languageId === 'gg' || /\.gg$/i.test(document.fileName || '');
}

function workspaceDirectory() {
  const folders = vscode.workspace.workspaceFolders;
  if (folders && folders.length > 0) {
    return folders[0].uri.fsPath;
  }
  return undefined;
}

function workingDirectory(file) {
  return workspaceDirectory() || (file ? path.dirname(file) : undefined);
}

function defaultDialogUri() {
  const editor = vscode.window.activeTextEditor;
  if (editor && editor.document.uri && editor.document.uri.scheme === 'file') {
    return vscode.Uri.file(path.dirname(editor.document.uri.fsPath));
  }
  return workspaceDirectory() ? vscode.Uri.file(workspaceDirectory()) : undefined;
}

/**
 * Resolve the .gg file to operate on:
 *  - a URI passed from an explorer context menu,
 *  - the active .gg editor (saved first), or
 *  - a file chosen by the user from an open dialog.
 * Returns undefined when the user cancels.
 */
async function resolveTargetUri(uriArg, actionLabel, actionVerb) {
  let candidate = uriArg;
  if (Array.isArray(candidate)) {
    candidate = candidate[0];
  }

  if (candidate && typeof candidate.fsPath === 'string') {
    const openDocument = vscode.workspace.textDocuments.find(
      (document) => document.uri && document.uri.toString() === candidate.toString()
    );
    if (openDocument && openDocument.isDirty) {
      const saved = await openDocument.save();
      if (!saved) {
        return undefined;
      }
    }
    return vscode.Uri.file(candidate.fsPath);
  }

  const editor = vscode.window.activeTextEditor;
  if (editor && isGgDocument(editor.document)) {
    const document = editor.document;
    if (document.isDirty || document.isUntitled) {
      const saved = await document.save();
      if (!saved) {
        return undefined;
      }
    }
    if (!document.isUntitled && document.uri && document.uri.fsPath) {
      return document.uri;
    }
    // An untitled document that is somehow still unsaved: fall through to the picker.
  }

  const picked = await vscode.window.showOpenDialog({
    canSelectMany: false,
    canSelectFiles: true,
    canSelectFolders: false,
    openLabel: actionLabel,
    title: `Select a GGLang file to ${actionVerb}`,
    defaultUri: defaultDialogUri(),
    filters: {
      'GGLang Files': ['gg'],
      'All Files': ['*'],
    },
  });

  if (!picked || picked.length === 0) {
    return undefined;
  }
  return picked[0];
}

// ---------------------------------------------------------------------------
// Diagnostics parsing
// ---------------------------------------------------------------------------

/**
 * Parse lines of the form `path:line:column: message` (optionally prefixed
 * with `syntax error at `) into structured entries.
 */
function parseErrorLines(text) {
  const results = [];
  const lines = String(text || '').split(/\r?\n/);
  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) {
      continue;
    }
    const cleaned = line.replace(/^(?:syntax error|[A-Za-z_][A-Za-z0-9_]*Error|error|warning)\s+at\s+/i, '');
    const match = /^(.+?):(\d+):(\d+):\s*(.*)$/.exec(cleaned);
    if (!match) {
      continue;
    }
    const lineNumber = parseInt(match[2], 10);
    const column = parseInt(match[3], 10);
    if (!Number.isFinite(lineNumber) || !Number.isFinite(column)) {
      continue;
    }
    if (lineNumber < 1 || column < 1) {
      continue;
    }
    results.push({
      file: match[1],
      line: lineNumber,
      column,
      message: match[4] || 'syntax error',
    });
  }
  return results;
}

function clearDiagnostics(uri) {
  if (diagnosticCollection) {
    diagnosticCollection.delete(uri);
  }
}

function setDiagnostics(uri, errors) {
  if (!diagnosticCollection) {
    return;
  }
  const diagnostics = errors.map((entry) => {
    const line = Math.max(0, entry.line - 1);
    const column = Math.max(0, entry.column - 1);
    const range = new vscode.Range(line, column, line, column + 1);
    const diagnostic = new vscode.Diagnostic(
      range,
      entry.message,
      vscode.DiagnosticSeverity.Error
    );
    diagnostic.source = DIAGNOSTIC_SOURCE;
    return diagnostic;
  });
  diagnosticCollection.set(uri, diagnostics);
}

// ---------------------------------------------------------------------------
// Output and error reporting
// ---------------------------------------------------------------------------

function writeOutput(line) {
  if (outputChannel) {
    outputChannel.appendLine(line);
  }
}

function appendMultiline(text) {
  String(text)
    .split(/\r?\n/)
    .forEach((line) => writeOutput(line));
}

function revealOutput() {
  if (outputChannel) {
    outputChannel.show(true);
  }
}

function showEmptyExecutableError() {
  const message =
    "The 'gglang.executable' setting is empty. Set it to the GGLang interpreter command (default: \"gglang\").";
  writeOutput(message);
  revealOutput();
  vscode.window.showErrorMessage(message);
}

function handleSpawnError(error, command) {
  const code = error && error.code;
  let message;
  if (code === 'ENOENT') {
    message =
      `GGLang executable '${command}' was not found. ` +
      "Install the interpreter (for example, run 'pip install -e .' in the gglang repository) " +
      "or set 'gglang.executable' to the correct command or path.";
  } else if (code === 'EACCES') {
    message =
      `GGLang executable '${command}' is not executable (permission denied). ` +
      "Check 'gglang.executable'.";
  } else {
    const detail = error && error.message ? error.message : String(error);
    message = `Failed to run GGLang executable '${command}': ${detail}`;
  }

  writeOutput(message);
  revealOutput();

  vscode.window.showErrorMessage(message, 'Show Output').then(
    (choice) => {
      if (choice === 'Show Output') {
        revealOutput();
      }
    },
    () => {}
  );
}

function showCommandError(action, error) {
  const detail = error && error.message ? error.message : String(error);
  vscode.window.showErrorMessage(`GGLang: failed to ${action}: ${detail}`);
}

// ---------------------------------------------------------------------------
// Commands
// ---------------------------------------------------------------------------

function getOrCreateRunTerminal(cwd) {
  const existing = vscode.window.terminals.find(
    (terminal) => terminal.name === RUN_TERMINAL_NAME
  );
  if (existing) {
    return existing;
  }
  const options = { name: RUN_TERMINAL_NAME };
  if (cwd) {
    options.cwd = cwd;
  }
  return vscode.window.createTerminal(options);
}

async function runFile(uriArg) {
  try {
    const target = await resolveTargetUri(uriArg, 'Run GGLang File', 'run');
    if (!target) {
      return;
    }

    const executable = getExecutableConfig();
    if (!executable) {
      showEmptyExecutableError();
      return;
    }

    const file = target.fsPath;
    const commandLine = buildShellCommand(executable.tokens, [file]);
    const terminal = getOrCreateRunTerminal(workingDirectory(file));
    terminal.show(false);
    terminal.sendText(commandLine, true);
  } catch (error) {
    showCommandError('run the GGLang file', error);
  }
}

async function checkFile(uriArg) {
  let target;
  try {
    target = await resolveTargetUri(uriArg, 'Check GGLang File', 'check');
  } catch (error) {
    showCommandError('check the GGLang file', error);
    return;
  }
  if (!target) {
    return;
  }

  const executable = getExecutableConfig();
  if (!executable) {
    showEmptyExecutableError();
    return;
  }

  const file = target.fsPath;
  const fileUri = vscode.Uri.file(file);
  const args = executable.args.concat(['--check', file]);
  const display = formatCommand(executable.tokens.concat(['--check', file]));
  writeOutput(`> ${display}`);

  let result;
  try {
    result = await execFileAsync(executable.command, args, {
      cwd: workingDirectory(file),
    });
  } catch (error) {
    clearDiagnostics(fileUri);
    handleSpawnError(error, executable.command);
    return;
  }

  if (result.error) {
    clearDiagnostics(fileUri);
    handleSpawnError(result.error, executable.command);
    return;
  }

  clearDiagnostics(fileUri);

  if (result.code === 0) {
    const stdout = result.stdout.trim();
    if (stdout) {
      appendMultiline(stdout);
      if (!/syntax\s+OK/i.test(stdout)) {
        writeOutput(`syntax OK: ${file}`);
      }
    } else {
      writeOutput(`syntax OK: ${file}`);
    }
    revealOutput();
    return;
  }

  const stderr = result.stderr.trim();
  const stdout = result.stdout.trim();
  let failureText;
  if (stderr) {
    failureText = stderr;
  } else if (stdout) {
    failureText = stdout;
  } else if (result.signal) {
    failureText = `gglang --check terminated by signal ${result.signal}`;
  } else {
    failureText = `gglang --check exited with code ${result.code}`;
  }

  appendMultiline(failureText);
  if (stderr && stdout) {
    appendMultiline(stdout);
  }

  const errors = parseErrorLines(stderr);
  if (errors.length > 0) {
    setDiagnostics(fileUri, errors);
  }
  revealOutput();
}

async function startRepl() {
  try {
    const executable = getExecutableConfig();
    if (!executable) {
      showEmptyExecutableError();
      return;
    }

    const commandLine = buildShellCommand(executable.tokens, ['repl']);

    if (replTerminal) {
      const oldTerminal = replTerminal;
      replTerminal = undefined;
      try {
        oldTerminal.dispose();
      } catch (_error) {
        // Ignore a terminal that was already disposed.
      }
    }

    const options = { name: REPL_TERMINAL_NAME };
    const cwd = workspaceDirectory();
    if (cwd) {
      options.cwd = cwd;
    }
    const terminal = vscode.window.createTerminal(options);
    replTerminal = terminal;
    terminal.show(false);
    terminal.sendText(commandLine, true);
  } catch (error) {
    showCommandError('start the GGLang REPL', error);
  }
}

async function startQuest() {
  try {
    const executable = getExecutableConfig();
    if (!executable) {
      showEmptyExecutableError();
      return;
    }

    const choice = await vscode.window.showQuickPick(QUEST_CHOICES, {
      placeHolder: 'Choose a GGLang quest',
      matchOnDetail: true,
    });
    if (!choice) {
      return;
    }

    const commandLine = buildShellCommand(executable.tokens, ['quest', choice.id]);

    if (questTerminal) {
      const oldTerminal = questTerminal;
      questTerminal = undefined;
      try {
        oldTerminal.dispose();
      } catch (_error) {
        // Ignore a terminal that was already disposed.
      }
    }

    const options = { name: QUEST_TERMINAL_NAME };
    const cwd = workspaceDirectory();
    if (cwd) {
      options.cwd = cwd;
    }
    const terminal = vscode.window.createTerminal(options);
    questTerminal = terminal;
    terminal.show(false);
    terminal.sendText(commandLine, true);
  } catch (error) {
    showCommandError('start the GGLang quest', error);
  }
}

module.exports = {
  activate,
  deactivate,
  _internal: {
    quoteShellArg,
    splitCommandLine,
    buildShellCommand,
    parseErrorLines,
  },
};
