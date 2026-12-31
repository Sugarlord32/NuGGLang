# GGLang

GGLang is a small, self-contained, Ruby-inspired toy language for playing with
language ideas. It has belts (pipelines), parallel universes, references,
classes, exceptions, random stuff, and a few surprises tucked away.

It's written in plain Python with no third-party runtime dependencies: a
hand-written lexer, a recursive-descent parser, and a tree-walking interpreter.

- CLI: `gglang`
- File extension: `.gg`
- VS Code language id: `gg`
- Version: `1.1.0`

## Quick start

```sh
pip install -e .
gglang examples/hello.gg
```

No install needed if you're in the checkout:

```sh
./bin/gglang examples/hello.gg
python3 -m gglang examples/hello.gg
```

One-liners work too:

```sh
gglang -e 'puts "Hello, world!"'
gglang -e 'puts [1, 2, 3] --> sum'
```

Want guided practice? GGLang has built-in little quests:

```sh
gglang quest                 # list them
gglang quest belt-basics     # play one interactively
```

Inside a quest, use `:check`, `:hint`, `:solution`, and `:exit`. From the shell
you can also try `gglang quest <id> --hint`, `--solution`, `--start` (writes a
starter file), or `gglang quest <id> file.gg` to check saved code.

Quests start gentle and ramp up to extra-hard, super-expert, and a final
champion's road. Outsmarting a quest might even earn you a cheeky achievement.

Or hop into the REPL with `gglang repl` (or just `gglang` in a terminal):

```text
$ gglang repl
GGLang 1.1.0 interactive session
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
gglang <file.gg> [args...]     Run a program
gglang -e <code> [args...]     Run code from the command line
gglang repl                    Start an interactive session
gglang --check <file.gg>       Syntax-check without running
gglang --tokens <file.gg>      Dump the token stream
gglang --ast <file.gg>         Dump the parse tree
gglang quest [id] [file.gg]    Learn GGLang with quests

Options:
  -e, --eval CODE     Evaluate CODE
  -c, --check         Syntax-check only
      --tokens        Print lexer tokens
      --ast           Print the AST
      --debug         Trace execution to stderr
      --no-flavor     Turn off the error commentary
      --seed N        Seed the random stuff
  -v, --version       Show version
  -h, --help          Show help
```

Arguments after a script filename land in `ARGV`. If you define `main()` or
`main(ARGV)`, GGLang calls it after the file body runs. Returning an integer
from `main` sets the exit code.

Error messages occasionally have opinions. `--no-flavor` (or
`GGLANG_FLAVOR=0`) mutes them.

## A quick tour

### Values, variables, and constants

```ruby
x = 10                     # dynamically typed
x: int = 10                # typed; later assignments are checked
y := x + 1                 # inferred type
const LIMIT = 100          # constant

puts "x = #{x}"            # strings interpolate
p [1, 2, 3]                # lists
p {:a => 1, :b => 2}       # dicts
p 1..5                     # ranges (1...5 is exclusive)
```

There are ints, floats, strings, bools, `nil`, lists, dicts, symbols, ranges,
references, functions, and classes. Parameter and variable types are optional,
but checked whenever you write them down.

### Functions and classes

```ruby
def greet(name: str, greeting: str = "Hello") -> str
  "#{greeting}, #{name}!"
end

class Dog
  def initialize(name)
    @name = name
  end

  def speak()
    "#{@name} says woof"
  end

  private def secret()
    "woof"
  end
end

puts greet("Ada")
puts Dog.new("Rex").speak
```

Functions return their last expression. `initialize` is the constructor, and
`class Puppy < Dog` inherits (with `super` available). Methods are public by
default; `private` / `public` work as section switches or on a single `def`.
Calling a private method from outside raises `NoMethodError`.

### Belts

Belts pipe a value into the next step:

| Operator | What it does |
| --- | --- |
| `-->` | Pass the value through and keep the result |
| `->>` | Run a step for side effects, keep the original value |
| `~~>` | Same as `-->`, but coerce the value to the parameter's type first |
| `-:>` | Assign the value to a variable (or constant if uppercase) |

```ruby
def add(a: int, b: int)
  a + b
end

puts 5 --> add(_, 3)       # 8
puts "hi" --> to_str       # bare builtins work as belt steps
5 ->> puts                 # prints 5, still evaluates to 5
puts "42" ~~> add(_, 8)    # 50
"hi" -:> greeting          # greeting == "hi"
```

`_` is the incoming value inside an explicit call. Add `{N}` to repeat a step
or `if cond` to skip it.

### References

References are read-only by default; add `mut` when the callee should be able
to write through one.

```ruby
def bump(r: &mut int)
  r += 1
end

x = 10
look = &x
puts look.value            # 10

bump(&mut x)
puts x                     # 11
```

`&x` works as `&int` (or `&any`); `&mut x` is needed for `&mut int`. Refs also
have `.get()`, `.set(v)` (mutable only), and `.mutable?` / `.immutable?`.

### Parallel universes

Branches see the same incoming value as `_`; `>--` merges the results into a
list in source order.

```ruby
p 5 --< {x: _ + 3, y: _ - 2} >--          # [8, 3]
puts 5 --< {x: _ + 3, y: _ - 2} >-- sum   # 11
```

A step right after `>--` runs on the merged list, so `>-- sum` adds everything
up. Universes can nest, and inside a branch the short `--< ... >--` form means
`_ --< ... >--`:

```ruby
p 5 --< {
  a: --< {n: _ + 1, m: _ + 2} >--,
  b: --< {x: _ + 3, y: _ + 4} >--
} >--                                      # [6, 7, 8, 9]
```

Just remember to close every universe you open with `>--`.

### Exceptions

```ruby
begin
  raise ValueError, "nope"
rescue ValueError => e
  puts "#{e.type}: #{e.message}"
rescue => other
  puts other.message
ensure
  puts "always runs"
end
```

`raise` takes a message string, `Type, message`, or an exception object.
Exceptions have `.type`, `.message`, `.line`, and `.to_s`; `rescue` can catch
one type, several, a catch-all, or re-raise with bare `raise`.

### Built-ins and random toys

Useful everyday built-ins: `puts`, `print`, `p`, `input`, `len`, `type`,
`assert`, `int`, `float`, `str`, `to_str`/`to_s`, `bool`, `symbol`, `append`, `pop`, `remove`,
`abs`, `min`, `max`, `sum`, `sorted`, `range`, `read_file`, `write_file`, and
`exit`.

Lists, dicts, strings, ranges, and numbers have the usual Ruby-ish methods
(`map`, `filter`, `reduce`, `sort`, `join`, `keys`, `values`, `upcase`,
`round`, and friends). `maybe` is a bool decided by a coin flip, and there are
some random playthings like `dice(n)`, `coinflip()`, `pick(items)`, and
`shuffle(items)`. Pass `--seed N` to make random runs repeatable.

## Examples

Runnable programs live in [`examples/`](examples):

- `hello.gg` — the basics, functions, and `main(ARGV)`
- `belts.gg` — all the belt operators and modifiers
- `universes.gg` — flat and nested parallel universes
- `refs_exceptions.gg` — references and exception handling
- `classes.gg` — classes, inheritance, visibility, and list helpers
- `fun.gg` — random toys and a bit of nonsense

Run them all:

```sh
for f in examples/*.gg; do gglang "$f"; done
```

## VS Code extension

The extension source lives in [`vscode-gglang/`](vscode-gglang/), with a
packaged build at
[`vscode-gglang/gglang-1.1.0.vsix`](vscode-gglang/gglang-1.1.0.vsix).

```sh
code --install-extension vscode-gglang/gglang-1.1.0.vsix
```

It adds `.gg` syntax highlighting, snippets, file run/check commands, a REPL
launcher, a quest picker, and the `gglang.executable` setting. See
[`vscode-gglang/README.md`](vscode-gglang/README.md) for the full rundown.

## Development

The test suite is plain `unittest`:

```sh
python3 -m unittest discover -s tests -q
python3 -m compileall -q gglang tests
```

The interpreter lives in `gglang/`, examples in `examples/`, tests in `tests/`,
and the extension in `vscode-gglang/`.

## License

Apache-2.0. See [`LICENSE`](LICENSE).
