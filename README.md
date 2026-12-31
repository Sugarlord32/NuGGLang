# GGLang

GGLang is a small, self-contained, Ruby-inspired programming language with
belts (pipelines), typed coercion, immutable-by-default references with
explicit `&mut` mutable borrows, private/public class methods, structured
exceptions, constants, parallel universes, a REPL, a CLI, and a VS Code
extension.

The implementation uses **only the Python standard library**: a hand-written
lexer, recursive-descent parser, and tree-walking interpreter. There are no
third-party runtime dependencies.

- CLI command: `gglang`
- File extension: `.gg`
- VS Code language id: `gg`
- Version: `1.0.0`

## Quick start

```sh
pip install -e .
gglang examples/hello.gg
```

You can also run straight from the checkout without installing:

```sh
./bin/gglang examples/hello.gg
python3 -m gglang examples/hello.gg
```

Or evaluate code directly:

```sh
gglang -e 'puts "Hello, world!"'
gglang -e 'puts [1, 2, 3] --> sum'
```

Start the interactive session with `gglang repl` (or just `gglang` on a
terminal):

```text
$ gglang repl
GGLang 1.0.0 interactive session
Type 'exit' or press Ctrl-D to quit.
gg> x = 5
=> 5
gg> def double(n)
..>   n * 2
..> end
gg> x --> double
=> 10
```

## CLI

```text
gglang <file.gg> [args...]     Run a GGLang program
gglang -e <code> [args...]     Run source given on the command line
gglang repl                    Start an interactive session
gglang --check <file.gg>       Check syntax without running
gglang --tokens <file.gg>      Print the token stream
gglang --ast <file.gg>         Print the parsed syntax tree

Options:
  -e, --eval CODE     Evaluate CODE
  -c, --check         Syntax-check the program
      --tokens        Print lexer tokens
      --ast           Print the AST
      --debug         Trace execution to stderr
  -v, --version       Show version
  -h, --help          Show this help
```

Arguments after a script filename are available in the `ARGV` list. If the
program defines a top-level `main` function, it is called after the module body
runs: zero-argument `main()` or one-argument `main(ARGV)`. If `main` returns an
integer, that becomes the process exit code.

## Language guide

### Values and types

Built-in value types include:

| Type | Examples |
| --- | --- |
| `int` | `42`, `0xFF`, `0b1010`, `0o755`, `1_000` |
| `float` | `3.14`, `1.5e-3` |
| `str` | `"hello"`, `'single'`, interpolation `"x = #{x}"` |
| `bool` | `true`, `false` |
| `nil` | `nil` |
| `list` | `[1, 2, 3]` |
| `dict` | `{:a => 1, :b => 2}` or `{"a" => 1}` |
| `symbol` | `:name`, `:"quoted name"` |
| `range` | `1..5` (inclusive), `1...5` (exclusive) |
| `ref` | `&x` (immutable reference), `&mut x` (mutable reference) |
| `function` / `class` / instance / `exception` | user-defined values |

Type aliases such as `integer`, `string`, `boolean`, `number`, `array`, `hash`,
`map`, and `any` are accepted in type annotations.

### Variables, declarations and constants

```ruby
x = 10                     # dynamically typed variable
x: int = 10                # typed variable; later assignments are checked
y := x + 1                 # inferred declaration (also creates a locked type)
const LIMIT = 100          # immutable constant
const NAME: str = "gg"     # typed constant
const COUNT := 3           # inferred constant
```

Constants cannot be reassigned, re-declared, or mutated through compound
assignment; violating this raises `ConstError`. Typed variables enforce their
type on assignment. In classes, `@name` denotes an instance variable, which can
also be typed or constant (`@name: str`, `const @TAG = "x"`), and `const NAME`
inside a class creates a class constant accessible as `ClassName.NAME`.

### Functions

```ruby
def greet(name: str, greeting: str = "Hello") -> str
  "#{greeting}, #{name}!"
end

puts greet("Ada")
puts greet("Ada", "Hi")
```

Parameters and return types are optional; when declared they are checked at
call/return time. Default arguments may refer to earlier parameters. Bare
zero-argument calls resolve to callable values when used as values. Functions
are first-class values; methods can be passed around and invoked later.

### Classes and inheritance

```ruby
class Animal
  def initialize(name: str)
    @name = name
  end

  def speak() -> str
    "#{@name} makes a sound"
  end
end

class Dog < Animal
  def speak() -> str
    "#{@name} says woof"
  end
end

d = Dog.new("Rex")
puts d.speak
```

`initialize` is the constructor. Methods, inherited methods, `super`,
instance variables, class constants, and method values are supported.
Methods defined in a method scope shadow outer functions/builtins for lookup
through the receiver, while method locals shadow receiver methods.

Methods are **public by default**. Use `private` and `public` as section
modifiers, or attach them directly to a single `def`:

```ruby
class Vault
  def initialize(code)
    @code = code
  end

  def check(guess)
    matches?(guess) ? "open" : "locked"
  end

  private def matches?(guess)
    guess == @code
  end

  private
  def audit_label()
    "vault"
  end
end

v = Vault.new("1234")
puts v.check("1234")   # open
v.matches?("1234")     # NoMethodError: private method
```

Private methods are callable only from methods running on the same instance
(implicitly, or through `self`/`this`). Calls with any other receiver — including
another instance of the same class — raise `NoMethodError`. Private methods are
inherited and remain callable internally by subclasses; standalone `private`
and `public` switch the visibility of following methods in the class body,
while `private def ...` / `public def ...` affect only that one definition.
The constructor `initialize` remains invokable through `ClassName.new`
regardless of its visibility setting.

### Control flow

```ruby
if x > 0
  puts "positive"
elsif x == 0
  puts "zero"
else
  puts "negative"
end

unless done
  work()
end

while x > 0
  x -= 1
end

until x == 10
  x += 1
end

loop do
  break if done
end

for item in [1, 2, 3]
  next if item == 2
  puts item
end

case value
when 1, 2
  puts "small"
when 3
  puts "three"
else
  puts "other"
end
```

Postfix modifiers are available for statements and pipes:
`do_work() if ready`, `x += 1 unless x > 10`, `return if done`.

### Exceptions

```ruby
begin
  raise ZeroDivisionError, "cannot divide by zero"
rescue ZeroDivisionError, ValueError => e
  puts e.type
  puts e.message
rescue => other
  puts other.message
else
  puts "no exception was raised"
ensure
  puts "always runs"
end
```

`raise` accepts a string (runtime error), `Type, message`, an exception object,
or `raise` inside a rescue to re-raise. Rescue clauses accept comma-separated
types, symbol/string names (`:value_error`), or a catch-all binding
(`rescue e` / `rescue => e`). Exception values expose `.message`, `.type`,
`.line`, `.to_s`, and `.is_a?`, and can be constructed with
`ValueError("message")` or `ValueError.new("message")`.

Built-in exception names:

`Exception`, `RuntimeError`, `ValueError`, `TypeError`, `NameError`,
`ConstError`, `IndexError`, `KeyError`, `ZeroDivisionError`, `AssertionError`,
`ArgumentError`, `CoercionError`, `NoMethodError`, `IOError`,
`AttributeError`, `TimelineCasualtyError`.

`CoercionError` is a subtype of `TypeError`; standard exception subclasses can
be caught as `Exception`.

### References

References are **immutable by default**, like Rust's `&T`: `&target` creates a
read-only view of a variable, list element, dict entry, instance variable, or
property. Use `&mut target` to create a mutable reference when the callee
should be allowed to write through it:

```ruby
def read(r: &int)
  r
end

def bump(r: &mut int)
  r = r + 1
end

value = 10
puts read(&value)       # 10
puts read(&mut value)   # 10 (a mutable ref can be read as immutable)

bump(&mut value)
puts value              # 11

read_only = &value
puts read_only.value    # 11
read_only.value = 20    # ConstError: immutable reference

mutable = &mut value
mutable.set(20)
puts value              # 20

const LIMIT = 100
puts (&LIMIT).value     # 100 (constants can be borrowed immutably)
```

Reference parameters use `param: &Type` for an immutable reference and
`param: &mut Type` for a mutable reference (`&any` / `&mut any` accept any
target type). Passing `&x` to a `&mut Type` parameter raises `TypeError`;
passing `&mut x` to a `&Type` parameter is allowed and gives read-only access
inside that function. Writing to an immutable reference parameter, or creating
`&mut` to a constant (`&mut K`) or to a string index (`&mut s[0]`), raises
`ConstError` / `TypeError`. String indexes can still be borrowed immutably with
`&s[0]`.

`ref.value` is a property (read-only for immutable references), `ref.get()`
reads the target, and `ref.set(v)` writes it for mutable references only.
`ref.mutable?` / `ref.is_mutable?` and `ref.immutable?` / `ref.is_immutable?`
report the reference's capability, and generic methods such as `.type` and
`.is_a?` are available on references too. Writes through a reference to a typed
target are type-checked. Uninitialized variables cannot be referenced.

To forward a mutable reference parameter to another function, reborrow it with
`&mut r`; an immutable parameter cannot be reborrowed mutably:

```ruby
def inc(r: &mut int)
  r += 1
end

def twice(r: &mut int)
  inc(&mut r)
  inc(&mut r)
end

x = 0
twice(&mut x)
puts x            # 2
```

### Belts (pipes)

Belts pass the value on the left into a step on the right. GGLang supports four
belt operators plus repetition and conditional modifiers:

| Operator | Name | Behavior |
| --- | --- | --- |
| `-->` | belt | Pass the incoming value to the right-hand step and use its result as the new belt value. |
| `->>` | tap belt | Execute the right-hand step for its side effects, discard its result, and keep the incoming belt value. |
| `~~>` | coercion belt | Same as `-->`, but coerces the incoming value to the matched parameter's declared type before the call. |
| `-:>` | assignment belt | Assign the incoming value to a variable, constant, or `@instance` variable; an optional `: Type` locks the type. |

```ruby
def add(a, b)
  a + b
end

def double(x)
  x * 2
end

puts 5 --> add(_, 3) --> double     # 16
puts 5 --> add(_, 3) --> puts       # prints 8, then outer puts(nil)

puts 5 ->> add(_, 3) --> add(_, 10) # tap discards the +3: prints 15
x = 5 ->> add(_, 3)
puts x                              # 5

0 --> add(_, 1) {5}                 # repetition: 5
5 --> double if false               # conditional step: 5
0 --> double {3} if true            # combine modifiers: 0

"42" ~~> add(_, 8)                  # coerces "42" to int? only if add is typed
"hello" -:> greeting
42 -:> answer: int
```

Details:

- A bare callable on the right of `-->` / `~~>` receives the incoming value as
  its argument: `5 --> double`.
- In an explicit call, `_` marks the placeholder that receives the belt value:
  `5 --> add(_, 3)` and `5 --> add(3, _)` both pass `5` as the placeholder and
  use the result. An explicit call without `_` is evaluated independently and
  replaces the belt value (`10 --> add(5, 3)` produces `8`).
- A right-hand step that is a plain expression evaluates in an environment
  where `_` is bound to the incoming value; a non-callable expression replaces
  the belt value.
- `->>` evaluates the step using the same placeholder rules, including side
  effects, repetition, and `if` modifiers, but always returns the original
  incoming value. It is ideal for logging/validation taps in a belt chain.
- `~~>` coerces against the declared parameter type of the function or method,
  including collections (`str` to `list`, list pairs to `dict`, `str` to
  `symbol`, list to `range`) and user classes (constructed via `initialize`
  with type-checked coercion). Failures raise `CoercionError`. The original
  source value is never mutated.
- `-:>` with an uppercase target creates a constant, otherwise a variable.
  Typed assignment pipes check and lock the type like typed declarations.
- Modifiers after a belt step: `{N}` repeats the step `N` times (non-negative
  integer literal) and `if cond` conditionally skips it; both use `_` for the
  current value and can be combined.

### Parallel universes

The `--< { ... } >--` construct evaluates several branches on the same incoming
belt value. Each branch expression is evaluated with `_` bound to that value;
all branch results are merged in source order into a list:

```ruby
def add(a, b)
  a + b
end

def sub(a, b)
  a - b
end

p 5 --< {x: add(_, 3), y: sub(_, 2)} >--   # [8, 3]
puts 5 --< {x: add(_, 3), y: sub(_, 2)} >-- sum   # 11
```

`>--` merges the open universe into a list. A step written immediately after
`>--` on the same line is applied implicitly to that merged list, so
`>-- sum` calls `sum(merged_list)`. You can also write an explicit belt:
`>-- --> sum`. Further belts and method calls continue normally from the
merged value.

Branches can contain **nested sub-universes**. Nested universe results are
flattened into the enclosing merged list, while ordinary list results inside a
branch are preserved as list values:

```ruby
p 5 --< {
  a: --< {n: add(_, 1), m: add(_, 2)} >--,
  b: --< {x: add(_, 3), y: add(_, 4)} >--
} >--                                      # [6, 7, 8, 9]

p 5 --< {
  a: --< {n: add(_, 1), m: add(_, 2)} >-- sum,
  b: --< {x: add(_, 3), y: add(_, 4)} >-- sum
} >--                                      # [13, 17]
```

Inside a branch, the leading short form `--< { ... } >--` is equivalent to
`_ --< { ... } >--`. Nested universes can nest arbitrarily deep. The bracketed
dictionary keys are labels; results are ordered by source order and keys are
not retained after merging.

Every opened universe must be closed with `>--`. Leaving a branch unmerged (or
closing an inner branch without its own `>--`) raises
`TimelineCasualtyError` with an `orphaned non-merged branch` message. It is
also a catchable GGLang exception name. A bare `>--` with no open universe is
a syntax error.

### Built-in functions

`print`, `puts`, `p`, `input`, `len`, `type`, `assert`, `int`, `float`, `str`,
`bool`, `symbol`, `append`, `pop`, `remove`, `abs`, `min`, `max`, `sum`,
`sorted`, `range`, `read_file`, `write_file`, `exit`.

Notes:

- `puts` prints each argument on its own line (nested lists are flattened for
  display); `print` separates arguments with spaces and adds a newline; `p`
  uses an inspect-style representation and returns its argument(s).
- `sum(list_or_range)` reduces a collection; `sum(a, b, ...)` adds arguments
  directly, so `sum(_, 3)` works inside belt branches and `>-- sum` reduces a
  merged branch list.
- `min`/`max` accept either a collection or multiple arguments.
- `int()`, `float()`, `str()`, `bool()`, `symbol()` perform explicit casts.
- `read_file(path)` / `write_file(path, content)` provide basic file access.

### Built-in methods

Common methods (invalid calls raise `NoMethodError` / `ArgumentError`):

- Lists: `length`, `size`, `empty?`, `push`/`append`, `pop`, `shift`,
  `unshift`, `insert`, `remove`, `delete_at`, `include?`, `index`, `reverse`,
  `reverse!`, `sort`, `sort!`, `join`, `first`, `last`, `clear`, `map`/`collect`,
  `filter`/`select`, `reject`, `reduce`/`inject`, `each`, `any?`, `all?`,
  `count`, `sum`, `concat`, `dup`, `copy`, `min`, `max`, `slice`.
- Dicts: `length`, `size`, `empty?`, `keys`, `values`, `items`, `include?`,
  `has_key?`, `key?`, `get`, `remove`/`delete`, `merge`, `update`, `clear`,
  `each`.
- Strings: `length`, `size`, `empty?`, `upper`/`upcase`, `lower`/`downcase`,
  `capitalize`, `strip`/`trim`, `lstrip`, `rstrip`, `chars`, `reverse`,
  `split`, `include?`, `startswith`/`start_with?`, `endswith`/`end_with?`,
  `index`, `replace`, `repeat`, `slice`, `to_int`/`to_i`, `to_float`/`to_f`,
  `to_sym`, `ord`.
- Numbers: `abs`, `to_int`/`to_i`, `to_float`/`to_f`, `even?`, `odd?`,
  `round`, `floor`, `ceil`, `sqrt`.
- Ranges: `first`, `last`, `length`, `size`, `to_list`, `to_a`, `include?`,
  `each`, plus list-style `map`, `filter`, `reduce`, `any?`, `all?`, `sum`,
  `join`, `min`, `max`, `sort`, `count`.
- Symbols: `name`, `to_sym`.
- References: `get`, `set` (mutable references only), `value`,
  `mutable?`/`is_mutable?`, `immutable?`/`is_immutable?`.
- All values: `to_s`, `inspect`, `nil?`, `type`, `is_a?`.

## Examples

Runnable examples live in [`examples/`](examples):

- `hello.gg` — basics, functions, optional `main(ARGV)`
- `belts.gg` — `-->`, `->>`, `~~>`, `-:>`, modifiers
- `universes.gg` — flat and nested parallel universes
- `refs_exceptions.gg` — immutable and mutable references plus
  `begin`/`rescue`/`ensure`
- `classes.gg` — classes, inheritance, method visibility, constants, list
  methods

Run them all:

```sh
for f in examples/*.gg; do gglang "$f"; done
```

## VS Code extension

The extension lives in [`vscode-gglang/`](vscode-gglang/) and its packaged VSIX
is [`vscode-gglang/gglang-1.0.0.vsix`](vscode-gglang/gglang-1.0.0.vsix).

Features:

- Syntax highlighting for `.gg` files, including all belt operators (`-->`,
  `->>`, `~~>`, `-:>`), parallel-universe markers (`--<`, `>--`), immutable
  and mutable references (`&x`, `&mut x`), and `private` / `public` method
  visibility modifiers, plus strings with interpolation, numbers, keywords,
  types, builtins, symbols, constants, and punctuation.
- Language configuration: comments, brackets, auto-closing, folding, and
  indentation rules.
- Snippets for functions, classes, control flow, exceptions, typed/inferred
  variables, constants, belts, tap belts, flat/nested parallel universes,
  reference parameters, and private/public methods.
- Commands:
  - **GGLang: Run File** (`gglang.runFile`, `Ctrl+Alt+R` / `Cmd+Alt+R`)
  - **GGLang: Check File** (`gglang.checkFile`, `Ctrl+Alt+C` / `Cmd+Alt+C`)
  - **GGLang: Start REPL** (`gglang.startRepl`)
- `gglang.executable` setting (default `gglang`; supports command arguments such
  as `python3 -m gglang`).
- Problems-panel diagnostics parsed from compiler/checker errors, including
  `TimelineCasualtyError`.

Install the packaged extension:

```sh
code --install-extension vscode-gglang/gglang-1.0.0.vsix
```

See [`vscode-gglang/README.md`](vscode-gglang/README.md) for full extension
documentation, snippets, and packaging instructions.

## Tests and verification

The test suite uses Python's built-in `unittest`:

```sh
python3 -m unittest discover -s tests -q
```

There are 371 tests covering the lexer, parser, core evaluation, builtins,
control flow, functions/classes and method visibility, belts/references,
exceptions, and parallel universes.

Useful checks:

```sh
python3 -m compileall -q gglang tests
python3 -m gglang --check examples/universes.gg
python3 -m unittest discover -s tests -q
```

## Project layout

```text
bin/gglang                 Launcher script for running from the checkout
gglang/
  lexer.py                 Hand-written lexer and string interpolation
  parser.py                Recursive-descent parser + AST construction
  ast.py                   AST dataclasses
  interpreter.py           Tree-walking evaluator, belts, universes, classes
  runtime.py               Runtime values, environments, refs, exception types
  builtins.py              Built-in functions and methods
  errors.py                Syntax/runtime error types incl. TimelineCasualtyError
  cli.py                   CLI flags, file/eval runner, REPL
  __main__.py              `python -m gglang` entry point
tests/                     unittest suite
examples/                  Runnable example programs
vscode-gglang/             VS Code extension source and packaged .vsix
pyproject.toml             Package metadata and console script
setup.py                   Compatibility shim for legacy tools
```

## License

Apache-2.0. See [`LICENSE`](LICENSE).
