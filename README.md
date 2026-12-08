# zspec2py

> **This project now lives in the [Universal Refinement Machine](https://github.com/xagyg/universal-refinement-machine)
> repo**, in its [`python/`](https://github.com/xagyg/universal-refinement-machine/tree/main/python) folder, alongside the
> C# version and the shared examples and language reference. This repo is kept for reference.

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

## Example: a guessing game

`examples/guess_game.z` is the running example in this README:

```
%% driver: GuessingGame. Pick s? at random in 1 .. 100 and start the game.
%% Repeatedly read g? from standard input (re-prompt on anything that is not a
%% number from 1 to 100) and apply Guess, printing r! as "too low", "too high"
%% or "correct". Stop when r! = correct, then print
%% "You got it in <guesses> guesses."

RESULT ::= tooLow | tooHigh | correct

+-- Game ---
| secret : N
| guesses : N
| won : BOOL
|---
| 1 <= secret <= 100
+---

+-- InitGame ---
| Game'
| s? : N
|---
| 1 <= s? <= 100
| secret' = s?
| guesses' = 0
| won' = FALSE
+---

+-- Guess ---
| Delta Game
| g? : N
| r! : RESULT
|---
| won = FALSE
| 1 <= g? <= 100
| secret' = secret
| guesses' = guesses + 1
| (g? < secret and r! = tooLow and won' = FALSE) or
| (g? > secret and r! = tooHigh and won' = FALSE) or
| (g? = secret and r! = correct and won' = TRUE)
+---
```

From this zspec2py works out that `Game` is the state, `InitGame` the initial state
(with an input `s?`, the secret) and `Guess` the one operation. `Guess` is partial:
its precondition is `won = FALSE and 1 <= g? <= 100`, so after a win, or for a guess
out of range, the program must refuse. The `%% driver:` block asks for a playable
`main()` as well.

Other examples: `birthday_book.z` (Spivey's Birthday Book: given sets, schema
calculus, error cases), `bounded_queue.z` (sequences, a constant, partial
operations) and `guess.z` (the game without a driver).

## Install and run

```bash
pip install -e .[test]          # needs Python 3.10+; no dependencies for Ollama
pip install -e .[claude]        # only if you use the Claude backend

zspec2py parse examples/guess_game.z               # show the implied interface

# local model through Ollama (ollama pull qwen3-coder first)
zspec2py generate examples/guess_game.z -o out/guess_game.py --backend ollama

# or Claude (ant auth login, or set ANTHROPIC_API_KEY)
zspec2py generate examples/guess_game.z -o out/guess_game.py

zspec2py check examples/guess_game.z out/guess_game.py   # re-check any time
pytest out/                                           # the generated conformance test
python out/guess_game.py                              # play
```

On Windows, or anywhere the `zspec2py` script isn't on your PATH, use
`python -m zspec2py` instead, with backslash paths:

```powershell
python -m zspec2py generate examples\guess_game.z -o out\guess_game.py --backend ollama
```

`generate` writes `out/guess_game.py`, a copy of the spec, and
`out/test_guess_game.py`. Options: `--rounds` (default 4), `--runs`/`--steps`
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
`%%` lines, like the one at the top of the guessing game. The generator then also
writes a `main()`, so `python out/guess_game.py` plays the game, something like:

```
Your guess (1-100): 50
too high
Your guess (1-100): 25
too low
Your guess (1-100): 37
correct
You got it in 3 guesses.
```

The driver is not formal Z, so the conformance harness still checks only the class
(main() runs only under `if __name__ == "__main__"`). The generator does check that
`main()` and the guard are there and asks again if they are missing. Other `%%`
lines are ignored by the parser, so you can use `%% note:` for comments to readers.

## The generated program's interface

For the guessing game the module must have:

```python
class PreconditionError(Exception): ...

class Game:                            # the state schema
    def __init__(self, s): ...         # establishes InitGame; Init's input s? becomes s
    def abstract_state(self) -> dict:  # {"secret": int, "guesses": int, "won": bool}
    def guess(self, g) -> dict:        # Guess: input g?, returns {"r": "tooLow" | ...}

def main(): ...                        # only when the spec has a %% driver: block
```

A spec with axiomatic definitions also needs a module-level
`CONSTANTS = {"capacity": 3, ...}` (see `bounded_queue.z`).

* Method names are the operation names in snake_case; inputs drop the `?`; outputs
  are returned as a dict keyed by the name without the `!`.
* An output that the case taken leaves unconstrained can be left out of the dict (or
  set to `None`). Example (from `birthday_book.z`): in `(FindBirthday and Success) or NotKnown`, the
  `not_known` case says nothing about `date!`, so `{"result": "not_known"}` is right.
  The checker accepts an omission only if the schema holds for *every* value of that
  output, so leaving out a value the spec pins down still fails. Elements of a given
  set can't be invented: a program only has the ones it received or stored.
* Partial operations raise `PreconditionError` when their precondition is false and
  must leave the state unchanged: `guess(50)` after a win must raise it.
* `Init`'s inputs become constructor parameters (`s?` gives `Game(s)`); the checker
  passes in values that satisfy Init's precondition.
* `BOOL` is built in, with constants `TRUE` and `FALSE`, and maps to Python
  `True`/`False`. A free type you declare as `BOOL ::= TRUE | FALSE` (any name, any
  case of the constants) works the same way.
* Values: given-set elements are opaque (strings in tests), other free-type constants are
  their names as strings, sets are `set`, functions are `dict`, relations are sets of
  tuples, sequences are `list`.

**Which schemas become what.** The state is the schema that operations name with
`Delta`/`Xi`. Init is the schema that includes `State'` (preferably named `Init…`).
Operations are the schemas with `Delta`/`Xi` that are not parts of a larger
operation, so in `birthday_book.z`, `RAddBirthday == (AddBirthday and Success) or AlreadyKnown` gives the
one method `r_add_birthday`, not three. Run `zspec2py parse` to see the result.

## Dialect

Box schemas, as in the guessing game above. The `|` sidebars are optional, so these
two boxes are the same:

```
+-- Game ---              +- Game --
| secret : N              secret : N
| guesses : N             guesses : N
| won : BOOL              won : BOOL
|---                      ---
| 1 <= secret <= 100      1 <= secret <= 100
+---                      +-
```

* **open:** `+`, one or more hyphens, the name, optional trailing hyphens
* **divider** between declarations and predicates: three or more hyphens alone on a
  line, optionally after `|` (a line of just `--` is an empty comment)
* **close:** `+` and one or more hyphens alone on a line

A leading `|` is allowed on any line, and spaces around tokens don't matter. In
`Guess`, the lines ending in `or` continue onto the next line, so the three cases
form one predicate.

There is also a brace style, which you can mix with boxes in one file
(`examples/guess_braces.z` is the whole game written this way):

```
schema Game {
  secret : N
  guesses : N
  won : BOOL
  ---
  1 <= secret <= 100
}
```

The divider is `|` or three or more hyphens. Layout is free: the
body can start right after `{`, the closing `}` can end any line, and a short schema
fits on one line (use `;` between declarations or predicates on the same line).
`|` reads best in one-liners and `---` in multi-line schemas:

```
schema Point { x : N; y : N | x <= y }
```

The first `|` outside brackets is the divider; later ones belong to the predicates
(`forall x : S | P @ Q`, `{n : known | ...}`), and a `|` inside a declaration's
brackets, as in `x : {n : N | n < 5}`, is not a divider. On a line with other text,
`---` needs spaces around it.
Set braces inside the schema, such as `{n : known | birthday(n) = today?}`, are
matched up, so they don't close it. Nothing but a comment may follow the closing `}`.

An axiomatic definition is a box with no name (`+-` … `+-`), or `axdef { … }` in
brace style. Other paragraphs:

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
| relations | `=` `/=` `<` `<=` `>` `>=` `in` `notin` `subseteq` `subset` |
| sets | `{}` `{a, b}` `{x : S \| P @ e}` `union` (`\/`) `inter` (`/\`) `\` `#` `P` `P1` `F` `F1` `a .. b` `cross` |
| numbers | `N` `N1` `Z` `+` `-` `*` `div` `mod` `max` `min` |
| functions & relations | `<->` `-->` `-+>` `>->` `>+>` `-->>` `>->>` `\|->` `dom` `ran` `f(x)` `R~` `R(\| S \|)` `++` (override) `<\|` `<-\|` `\|>` `\|>>` |
| sequences | `seq` `seq1` `iseq` `<>` `<a, b>` `^` `head` `tail` `last` `front` `rev` `s(i)` |
| other | `(a, b)` `first` `second` `if P then e1 else e2` |
| booleans | `BOOL` with `TRUE` `FALSE` (built in; maps to Python `True`/`False`) |
| decorations | `x'` after, `x?` input, `x!` output |

Not-equals is only `/=`. `!=` is rejected, because `!` belongs to the name before it:
`r!=true` reads as the output `r!` equals `true`, and a `!` name the schema doesn't
declare is reported as an error that suggests `/=`.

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
src/zspec2py/lexer.py      tokens, newline handling
src/zspec2py/parser.py     paragraphs, declarations, predicates, expressions
src/zspec2py/spec.py       schema inclusion, Delta/Xi, decoration, schema calculus; finds state/Init/ops
src/zspec2py/evaluator.py  finite evaluation of Z predicates over Python values
src/zspec2py/checker.py    random-sequence conformance harness
src/zspec2py/generator.py  prompts, Claude and Ollama backends, the generate/check/repair loop
src/zspec2py/cli.py        the zspec2py command (parse, check, generate)
examples/                  birthday_book.z (robust ops), bounded_queue.z (partial ops, constants, sequences),
                           guess.z (BOOL, Init with an input), guess_game.z (with a driver),
                           guess_braces.z (brace style)
tests/                     parser/evaluator, checker (good and buggy implementations), generator loop
                           (both backends, with fake servers)
out/                       your generated programs (ignored by .gitignore)
```
