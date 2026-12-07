# zspec2py

Give it a Z specification written in plain ASCII; it writes a Python program that
implements it, and proves the program against the spec by testing every step.

```
spec.z  ──parse──▶  state / Init / operations  ───LLM────▶  spec.py
                                                    ▲           │
                                                    └─failures──┤ conformance harness
                                                                ▼
                                                         PASS + test_spec.py
```

1. **Parse** the spec: given sets, free types, abbreviations, axiomatic
   definitions, schema boxes, `Delta`/`Xi`, schema inclusion, decoration (`S'`) and
   schema calculus (`A and B`, `A or B`).
2. **Generate**: an LLM writes a module with a fixed interface derived from the spec:
   Claude (`claude-opus-5-5`) or a local model through Ollama (`qwen3-coder`).
3. **Check**: the harness drives the module with random operation sequences and
   evaluates the spec's own predicates on every step: the state invariant, `Init`,
   each operation's predicate over (before, inputs, after, outputs), and correct
   refusals of partial operations.
4. **Repair**: failures (the counterexample state and the exact Z conjuncts that
   were false) go back to the model, which fixes the code. This repeats until the module
   passes or `--rounds` is used up.

The checker works on its own too, so you can check a hand-written implementation.

## Install and run

```bash
pip install -e .[test]          # needs Python 3.10+; no dependencies for Ollama
pip install -e .[claude]        # only if you use the Claude backend

zspec2py parse    examples/birthday_book.z            # show the implied interface

# local model through Ollama (ollama pull qwen3-coder first)
zspec2py generate examples/birthday_book.z -o out/birthday_book.py --backend ollama

# or Claude (ant auth login, or set ANTHROPIC_API_KEY)
zspec2py generate examples/birthday_book.z -o out/birthday_book.py
zspec2py check    examples/birthday_book.z out/birthday_book.py
pytest out/                                           # the generated conformance test
```

On Windows, or anywhere the `zspec2py` script isn't on your PATH, use
`python -m zspec2py` instead, with backslash paths:

```powershell
python -m zspec2py generate examples\birthday_book.z -o out\birthday_book.py --backend ollama
```

`generate` writes `out/birthday_book.py`, a copy of the spec, and
`out/test_birthday_book.py`. Options: `--rounds` (default 4), `--runs`/`--steps`
(harness size), `--seed`, `--model`.

### Backends

| | `--backend claude` (default) | `--backend ollama` |
|---|---|---|
| model | `claude-opus-5-5` | `qwen3-coder` (any pulled model via `--model`) |
| server | Anthropic API | `--ollama-url`, else `$OLLAMA_HOST`, else `http://localhost:11434` |
| tuning | `--effort low…max` (default `high`) | `--num-ctx` context tokens (default 32768) |

Ollama's own default context is small, so zspec2py asks for 32K tokens; a long spec
plus several repair rounds can need more (`--num-ctx 65536`), and it warns when the
prompt fills the window. Each repair round resends the whole conversation, so a
local model gets slower round by round. The harness and the repair loop are the same
for both backends; a weaker model may simply need more `--rounds`.

## Command-line programs (`%% driver:`)

By default the output is a class you import. To get a runnable program as well,
describe it in the spec with a `%% driver:` block: informal English, any number of
`%%` lines. The generator then also writes a `main()`.

```
%% driver: GuessingGame. Pick s? at random in 1 .. 100 and start the game.
%% Repeatedly read g? from standard input (re-prompt on anything that is not a
%% number from 1 to 100) and apply Guess, printing r! as "too low", "too high"
%% or "correct". Stop when r! = correct, then print
%% "You got it in <guesses> guesses."
```

```bash
zspec2py generate examples/guess_game.z -o out/guess_game.py --backend ollama
python out/guess_game.py
```

The driver is not formal Z, so the conformance harness still checks only the class
(main() runs only under `if __name__ == "__main__"`). The generator does check that
`main()` and the guard are there and asks again if they are missing. Other `%%`
lines are ignored by the parser, so you can use `%% note:` for comments to readers.

## The generated program's interface

For a state schema `BirthdayBook` with operations `RAddBirthday`, … the module must have:

```python
class PreconditionError(Exception): ...
CONSTANTS = {"capacity": 3}          # only if the spec has axiomatic definitions

class BirthdayBook:
    def __init__(self): ...           # establishes the Init schema
    def abstract_state(self) -> dict: # {"known": set, "birthday": dict}: the Z state
    def r_add_birthday(self, name, date) -> dict:   # inputs name?, date?; returns {"result": ...}
```

* Method names are the operation names in snake_case; inputs drop the `?`; outputs
  are returned as a dict keyed by the name without the `!`.
* An output that the case taken leaves unconstrained can be left out of the dict (or
  set to `None`). Example: in `(FindBirthday and Success) or NotKnown`, the
  `not_known` case says nothing about `date!`, so `{"result": "not_known"}` is right.
  The checker accepts an omission only if the schema holds for *every* value of that
  output, so leaving out a value the spec pins down still fails. Elements of a given
  set can't be invented: a program only has the ones it received or stored.
* Partial operations raise `PreconditionError` when their precondition is false and
  must leave the state unchanged.
* If `Init` has inputs (`s? : N` in `examples/guess.z`), they become constructor
  parameters: `Game(s)`.
* `BOOL` is built in, with constants `TRUE` and `FALSE`, and maps to Python
  `True`/`False`. A free type you declare as `BOOL ::= TRUE | FALSE` (any name, any
  case of the constants) works the same way.
* Values: given-set elements are opaque (strings in tests), other free-type constants are
  their names as strings, sets are `set`, functions are `dict`, relations are sets of
  tuples, sequences are `list`.

**Which schemas become what.** The state is the schema that operations name with
`Delta`/`Xi`. Init is the schema that includes `State'` (preferably named `Init…`).
Operations are the schemas with `Delta`/`Xi` that are not parts of a larger
operation, so `RAddBirthday == (AddBirthday and Success) or AlreadyKnown` gives the
one method `r_add_birthday`, not three. Run `zspec2py parse` to see the result.

## Dialect

Box schemas (lines starting with `|`, separator `|---`, closed by `+--`; any number
of dashes works in all three):

```
+-- AddBirthday ---
| Delta BirthdayBook
| name? : NAME
| date? : DATE
|---
| name? notin known
| birthday' = birthday union {name? |-> date?}
+--
```

An axiomatic definition is a box with no name (`+--` … `+--`). Other paragraphs:

```
[NAME, DATE]                                  -- given sets
REPORT ::= ok | already_known | not_known     -- free type (enumeration)
limit == 10                                   -- abbreviation
Success == [ result! : REPORT | result! = ok ]           -- horizontal schema
RAdd == (AddBirthday and Success) or AlreadyKnown        -- schema calculus
```

Lines in the predicate part are joined with `and`. A line continues the previous one
if either ends/starts with an operator or brackets are open. `-- ` starts a comment.
Lines starting with `%%` are annotations the parser skips: `%% driver:` (see above)
and `%% note:` for remarks to readers.

| Meaning | ASCII |
|---|---|
| logic | `and` `or` `not` `=>` `<=>` `true` `false` |
| quantifiers | `forall x : S \| P @ Q`, `exists`, `exists1` |
| relations | `=` `/=` (or `!=`) `<` `<=` `>` `>=` `in` `notin` `subseteq` `subset` |
| sets | `{}` `{a, b}` `{x : S \| P @ e}` `union` (`\/`) `inter` (`/\`) `\` `#` `P` `P1` `F` `F1` `a .. b` `cross` |
| numbers | `N` `N1` `Z` `+` `-` `*` `div` `mod` `max` `min` |
| functions & relations | `<->` `-->` `-+>` `>->` `>+>` `-->>` `>->>` `\|->` `dom` `ran` `f(x)` `R~` `R(\| S \|)` `++` (override) `<\|` `<-\|` `\|>` `\|>>` |
| sequences | `seq` `seq1` `iseq` `<>` `<a, b>` `^` `head` `tail` `last` `front` `rev` `s(i)` |
| other | `(a, b)` `first` `second` `if P then e1 else e2` |
| booleans | `BOOL` with `TRUE` `FALSE` (built in; maps to Python `True`/`False`) |
| decorations | `x'` after, `x?` input, `x!` output |

A quantifier's body stops at the end of its line; put it in parentheses to span lines.

## What the checker can and can't tell you

* It is testing, not proof: it explores small states built from 4 atoms per given
  set and small numbers. Use `--runs`, `--steps` and `--seed` to explore more.
* The precondition it enforces is the *explicit* one: the conjuncts that mention no
  after-state or output. That matches the usual Z style (`name? notin known`), but if
  your precondition is only implied by the post-state it will be missed.
* Quantifiers and comprehensions over `N`/`Z` can't be evaluated; those conjuncts
  are skipped with a warning (bounded ranges like `1 .. n` are fine).
* Applying a function outside its domain makes the enclosing atomic predicate false.
* Not supported yet: generic definitions, `lambda`/`mu`/`let`, free types with
  constructors, schema hiding/piping/composition, and more than one state schema.

## Layout

```
zspec2py/lexer.py      tokens, newline handling
zspec2py/parser.py     paragraphs, declarations, predicates, expressions
zspec2py/spec.py       schema inclusion, Delta/Xi, decoration, schema calculus; finds state/Init/ops
zspec2py/evaluator.py  finite evaluation of Z predicates over Python values
zspec2py/checker.py    random-sequence conformance harness
zspec2py/generator.py  prompts, Claude and Ollama backends, the generate/check/repair loop
examples/              birthday_book.z (robust ops), bounded_queue.z (partial ops, constants, sequences),
                       guess.z (BOOL, Init with an input), guess_game.z (with a driver)
tests/                 parser/evaluator, checker (good and buggy implementations), generator loop
                       (both backends, with fake servers)
out/                   your generated programs (ignored by .gitignore)
```
