from fontFeatures import FontFeatures, Substitution, Routine
from fontFeatures.feaLib import FeaParser
from fontFeatures.shaperLib.Buffer import Buffer
from fontFeatures.shaperLib.Shaper import Shaper
from babelfont import load
import pytest


@pytest.mark.skip("Font too broken to use")
def test_double_application():
    font = load("tests/data/acbe26ce904463c690fb67f70679447059d13ee4.otf")
    buf = Buffer(font, glyphs=["dvKA", "dvVirama", "dvKA", "dvVirama", "dvKA"])
    rule = Substitution([["dvKA"], ["dvVirama"]], [["dvK"]])
    rule.apply_to_buffer(buf)
    assert buf.serialize(position=False) == "dvK|dvK|dvKA"


def test_multiple_applications():
    font = load("tests/data/LibertinusSans-Regular.otf")
    buf = Buffer(font, glyphs=["A", "B", "C"])
    r = Routine()
    r.addRule(Substitution([["A"]], [["X"]]))
    r.addRule(Substitution([["B"]], [["Y"]]))
    r.apply_to_buffer(buf)
    assert buf.serialize(position=False) == "X|Y|C"


def test_namedclass_in_slot():
    font = load("tests/data/LibertinusSans-Regular.otf")
    buf = Buffer(font, glyphs=["A", "B", "C"])
    r = Routine()
    r.addRule(Substitution([["G", "@AB"]], [["X"]]))
    r.apply_to_buffer(buf, namedclasses={"AB": ["A", "B"]})
    assert buf.serialize(position=False) == "X|X|C"


@pytest.mark.parametrize(
    "features",
    [
        "feature liga { sub A B by C; } liga;",
        "lookup L { sub A B by C; } L; feature liga { lookup L; } liga;",
    ],
)
def test_language_systems_apply_to_unscoped_lookups(features):
    systems = "languagesystem latn dflt; languagesystem latn DEU; "
    ff = FeaParser(systems + features).parse()
    font = load("tests/data/LibertinusSans-Regular.otf")
    for script, language, expected in [
        ("Latin", None, "C"),
        ("Latin", "DEU ", "C"),
        ("Latin", "FRA ", "C"),
        ("Arabic", None, "A|B"),
    ]:
        buf = Buffer(
            font, glyphs=["A", "B"], direction="LTR", script=script, language=language
        )
        Shaper(ff, font).execute(buf)
        assert buf.serialize(position=False) == expected


@pytest.mark.parametrize(
    "system, language, expected",
    [
        (("DFLT", "*"), None, "C"),
        (("*", "*"), None, "C"),
        (("*", "dflt"), None, "C"),
        (("*", "ROM "), "ROM ", "C"),
        (("*", "ROM "), None, "A|B"),
        (("grek", "*"), None, "A|B"),
    ],
)
def test_language_system_wildcards(system, language, expected):
    ff = FontFeatures()
    rule = Substitution([["A"], ["B"]], [["C"]], languages=[system])
    ff.addFeature("liga", [Routine(rules=[rule])])
    font = load("tests/data/LibertinusSans-Regular.otf")
    buf = Buffer(
        font, glyphs=["A", "B"], direction="LTR", script="Latin", language=language
    )
    Shaper(ff, font).execute(buf)
    assert buf.serialize(position=False) == expected


def test_language_system_with_older_script_tag():
    ff = FeaParser(
        "languagesystem mymr dflt; feature liga { sub A B by C; } liga;"
    ).parse()
    font = load("tests/data/LibertinusSans-Regular.otf")
    buf = Buffer(font, glyphs=["A", "B"], direction="LTR", script="Myanmar")
    Shaper(ff, font).execute(buf)
    assert buf.serialize(position=False) == "C"


def test_language_systems_stay_local_to_each_input():
    latin = FeaParser("languagesystem latn dflt; feature liga { sub A B by C; } liga;")
    cyrillic = FeaParser("languagesystem cyrl dflt; feature calt { sub A by X; } calt;")
    ff = cyrillic.parse() + latin.parse()
    font = load("tests/data/LibertinusSans-Regular.otf")
    for script, expected in [("Latin", "C"), ("Cyrillic", "X|B")]:
        buf = Buffer(font, glyphs=["A", "B"], direction="LTR", script=script)
        Shaper(ff, font).execute(buf)
        assert buf.serialize(position=False) == expected
