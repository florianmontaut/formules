"""Comparaisons, and / or / not, if(condition; si vrai; si faux) et nan."""
import numpy as np
import pytest

from formules import FormulaError, evaluate, parse, references, units
from formules.nodes import (AddNode, AndNode, AssignmentNode, CompareNode, FuncNode,
                            NotNode, NumberNode, OrNode, VariableNode)


def value(text, **variables):
    return evaluate(parse(text), variables)


@pytest.mark.parametrize("text, op", [
    ("a < b", "<"), ("a <= b", "<="), ("a > b", ">"), ("a >= b", ">="),
    ("a == b", "=="), ("a != b", "!="), ("a ≤ b", "<="), ("a ≥ b", ">="), ("a ≠ b", "!="),
])
def test_operateurs_de_comparaison(text, op):
    assert parse(text) == CompareNode(op, VariableNode("a"), VariableNode("b"))


def test_priorites():
    # comparaison sous + - ; and sous or ; not sur une comparaison
    assert parse("a + 1 > b") == CompareNode(">", AddNode(VariableNode("a"), NumberNode(1)),
                                             VariableNode("b"))
    a, b, c = (CompareNode(">", VariableNode(n), NumberNode(0)) for n in "abc")
    assert parse("a > 0 or b > 0 and c > 0") == OrNode(a, AndNode(b, c))
    assert parse("NOT a > 0 AND b > 0") == AndNode(NotNode(a), b)
    assert parse("(a > 0 or b > 0) and c > 0") == AndNode(OrNode(a, b), c)
    # affectation et arguments de fonction acceptent les conditions
    assert parse("m = a > 0") == AssignmentNode("m", a)
    assert parse("if(a > 0; 1; 2)") == FuncNode("if", [a, NumberNode(1), NumberNode(2)])
    # and( ; ) en position d'opérande : fonction
    assert parse("and(a > 0; b > 0)") == FuncNode("and", [a, b])


def test_erreurs_de_syntaxe():
    with pytest.raises(FormulaError, match="chained"):
        parse("a < b < c")
    with pytest.raises(FormulaError, match="!="):
        parse("!a")
    with pytest.raises(FormulaError):
        parse("a > ")


def test_comparaisons_et_logique_point_par_point():
    x = np.array([1.0, 2.0, 3.0, np.nan])
    assert np.array_equal(value("x > 1.5", x=x), [0, 1, 1, np.nan], equal_nan=True)
    assert np.array_equal(value("x == 2 or x == 3", x=x), [0, 1, 1, np.nan], equal_nan=True)
    assert np.array_equal(value("x > 1 and not x > 2", x=x), [0, 1, 0, np.nan],
                          equal_nan=True)
    assert np.array_equal(value("and(x > 1; x < 3)", x=x), [0, 1, 0, np.nan], equal_nan=True)
    assert value("2 >= 2") == 1.0 and value("not 1") == 0.0 and value("1 != 1") == 0.0
    # une condition sert de facteur : signal masqué
    assert np.array_equal(value("(x > 1.5) * x", x=x), [0, 2, 3, np.nan], equal_nan=True)


def test_if():
    x = np.array([-2.0, 0.0, 3.0, np.nan])
    assert np.array_equal(value("if(x > 0; x; -x)", x=x), [2, 0, 3, np.nan], equal_nan=True)
    assert np.array_equal(value("if(x > 0; x)", x=x), [np.nan, np.nan, 3, np.nan],
                          equal_nan=True)                         # si faux : nan
    assert np.array_equal(value("if(x > 0; 1; 0)", x=x), [0, 0, 1, np.nan], equal_nan=True)
    assert value("IF(1 < 2; 10; 20)") == 10 and value("if(0; 10; 20)") == 20
    assert np.isnan(value("if(0; 10)")) and np.isnan(value("if(nan; 1; 2)"))
    # condition scalaire : la branche écartée n'est pas calculée (log(-1) lèverait)
    assert value("if(1; 5; log(-1))") == 5
    with pytest.raises(FormulaError, match="if"):
        value("if(1)")
    with pytest.raises(FormulaError, match="and"):
        value("and(1)")


def test_nan_est_une_constante():
    assert np.isnan(value("nan")) and np.isnan(value("nan + 1"))
    assert references(parse("if(x > 0; x; nan)")) == ({"x"}, set())


def test_unites():
    report = units.analyse(parse("if([I] > 1; [V]; 0)"), {"[I]": "A", "[V]": "V"})
    assert report.unit.text == "V" and not report.issues
    report = units.analyse(parse("([I] > 1) * [V]"), {"[I]": "A", "[V]": "V"})
    assert report.unit.text == "V"
    report = units.analyse(parse("if([I] > 1; [V]; [I])"), {"[I]": "A", "[V]": "V"})
    assert report.unit is None and "incompatibles" in report.issues[0]
    report = units.analyse(parse("[I] > [V]"), {"[I]": "A", "[V]": "V"})
    assert report.unit is None and "incompatibles" in report.issues[0]
    report = units.analyse(parse("[I] > 1 and not [V] < 0"), {"[I]": "A", "[V]": "V"})
    assert report.unit.dimensionless and not report.issues
    assert units.analyse(parse("if([I] > 1; [V])"), {"[I]": "A", "[V]": "V"}).unit.text == "V"
