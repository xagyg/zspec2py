"""Box schemas with and without the '|' sidebars."""
from pathlib import Path

from zspec2py import load_spec
from zspec2py.checker import check_file

HERE = Path(__file__).parent

BARE = """
RESULT ::= tooLow | tooHigh | correct

+- Game --
secret:N
guesses:N
won:BOOL
---
1<=secret<=100
+-

+- InitGame
Game'
s?:N
---
1<=s?<=100
secret'=s?
guesses'=0
won'=FALSE
+-

+- Guess -
Delta Game
g?:N
r!:RESULT
---
won=FALSE
1<=g?<=100
secret'=secret
guesses'=guesses+1
(g?<secret and r!=tooLow and won'=FALSE) or
(g?>secret and r!=tooHigh and won'=FALSE) or
(g?=secret and r!=correct and won'=TRUE)
+-
"""


def summary(spec):
    return (spec.state.decls, spec.state.pred, spec.init.pred,
            [(o.name, o.decls, o.pred) for o in spec.operations])


def test_bare_boxes_match_barred_boxes():
    barred = load_spec((HERE.parent / "examples" / "guess.z").read_text())
    bare = load_spec(BARE)
    assert summary(bare) == summary(barred)


def test_bare_spec_checks(tmp_path):
    (tmp_path / "g.z").write_text(BARE)
    assert check_file(tmp_path / "g.z", HERE / "impls" / "guess_good.py").ok


def test_mixed_styles_and_comments():
    spec = load_spec("""
[ITEM]
+-
| capacity : N1
---
capacity <= 5
+-

+-- Queue ---
| items : seq ITEM   -- a comment
|---
-- a comment line in the predicate part
#items <= capacity
+---
""")
    assert spec.constants[0][0] == "capacity"
    assert [n for n, _ in spec.schemas["Queue"].decls] == ["items"]


def test_double_hyphen_line_is_a_comment():
    spec = load_spec("""
+- S
x : N
--
y : N
---
x < y
--
+-
""")
    assert [n for n, _ in spec.schemas["S"].decls] == ["x", "y"]
