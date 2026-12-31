# Code for converting a FontFeatures object into feaLib statements
import fontTools.feaLib.ast as feaast
from fontFeatures import _language_system
from fontFeatures.feaLib.Routine import lookup_type
import copy


def add_language_system_statements(self, ff) -> None:
    self.hoist_languages()

    # aalt and size can only be scoped by top-level declarations.
    scope = {
        _language_system(pair)
        for tag in ("aalt", "size")
        for ref in self.features.get(tag, [])
        for pair in ref.languages or ref.routine.languages or []
    }
    if not scope and sum(map(len, self.scripts_and_languages.values())) < 2:
        return
    for script, languages in self.scripts_and_languages.items():
        for lang in languages:
            if not scope or (script, lang) in scope:
                ff.statements.append(feaast.LanguageSystemStatement(script, lang))


def asFea(self, **kwargs) -> str:
    return self.asFeaAST(**kwargs).asFea()


def _to_inline_class(glyphs) -> feaast.GlyphClass:
    return feaast.GlyphClass([feaast.GlyphName(x) for x in glyphs])


def reorderAndResolve(self) -> list[int]:
    from fontFeatures import Chaining

    # Arrange the routines based on dependencies

    # First pass ensures all are references and resolves them. We do this in
    # two passes because if any bare Routines got in there, they're going to
    # to be added to the end of the routine list.
    self.resolveAllRoutines()

    # Second pass reorders
    ordering = list(range(0, len(self.routines)))
    ptr = len(self.routines) - 1
    while ptr >= 0:
        routine = self.routines[ptr]
        if not any(isinstance(r, Chaining) for r in routine.rules):
            ptr = ptr - 1
            continue

        later = []
        for r in routine.rules:
            for lookuplist in r.lookups:
                if not lookuplist:
                    continue
                for lookup in lookuplist:
                    lookup.routine.usecount = (
                        999  # Always explicitly list referenced lookups
                    )
                    ix = self.routines.index(lookup.routine)
                    if ix > ptr:
                        later.append(ix)
        for ix in later:
            f = ordering.pop(ordering.index(ix))
            ordering.insert(ptr, f)
        ptr = ptr - 1
    return ordering


def asFeaAST(self, do_gdef=True) -> feaast.FeatureFile:
    """Returns this font's features as a feaLib AST object, for later
    translation to AFDKO code."""
    from fontFeatures import Routine

    ff = feaast.FeatureFile()

    add_language_system_statements(self, ff)
    has_declarations = bool(ff.statements)

    if do_gdef:
        add_gdef(self, ff)

    # In OpenType, we need to rearrange the routines such that all rules for
    # a given languagesystem, lookup type, and lookup flags, appear in the
    # same lookup. Also, lookups with the same languagesystem need to appear next
    # to one another, because FEA syntax is stupid.

    # Now arrange them by type/etc.
    for k, v in self.features.items():
        for reference in v:
            routine = reference.routine
            # If a rule has >1 language it must first be split
            newrules = []
            for r in routine.rules:
                if len(r.languages or []) > 1:
                    for language in r.languages:
                        newrule = copy.copy(r)
                        newrule.languages = [language]
                        newrules.append(newrule)
                else:
                    newrules.append(r)
            routine.rules = newrules
            partitioned = self.partitionRoutine(
                routine,
                lambda rule: tuple(
                    [tuple(rule.languages or []), type(rule), lookup_type(rule)]
                ),
            )
            if routine.name and partitioned and len(partitioned) > 1:
                for p in partitioned:
                    rule = p.rules[0]
                    language = (rule.languages or [("DFLT", "dflt")])[0]
                    p.name = p.name + "%s_%s_%s_%i" % (
                        language[0].strip(),
                        language[1].strip(),
                        type(rule).__name__,
                        lookup_type(rule),
                    )

    for r in self.routines:
        r.usecount = 0
        # Bubble up flags and languages
        if r.rules and not r.flags:
            r.flags = r.rules[0].flags
        if r.rules and not r.languages:
            r.languages = r.rules[0].languages

    # Next, we'll ensure that all chaining lookups are resolved and in the right order
    newRoutines = [self.routines[i] for i in reorderAndResolve(self)]

    # Preamble
    for k in newRoutines:
        assert isinstance(k, Routine)
        if not k.name and k.usecount != 1:
            k.name = self.gensym("Routine_")
        pre = k.feaPreamble(self)
        if k.rules:
            ff.statements.extend(pre)

    for k, v in self.namedClasses.items():
        asclass = _to_inline_class(v)
        ff.statements.append(feaast.GlyphClassDefinition(k, asclass))

    ff.statements.append(feaast.Comment(""))

    for k in newRoutines:
        if k.rules:
            ff.statements.append(k.asFeaAST())

    for tag, references in self.features.items():
        for ref in references:
            # Split the output into blocks, not the references in the model.
            languages = ref.languages or ref.routine.languages
            if tag in ("aalt", "size"):
                languages = None
            elif not languages and has_declarations:
                # Another input's declarations must not capture this feature.
                languages = [("DFLT", "dflt")]
            for pair in languages or [None]:
                block = feaast.FeatureBlock(tag)
                if pair:
                    script, lang = _language_system(pair)
                    block.statements.append(feaast.ScriptStatement(script))
                    block.statements.append(feaast.LanguageStatement("%4s" % lang))
                block.statements.append(ref.asFeaAST(expand=tag == "aalt"))
                ff.statements.append(block)
    return ff


def add_gdef(self, ff):
    gdef = feaast.TableBlock("GDEF")
    gc = self.glyphclasses
    categories = {"base": [], "mark": [], "ligature": [], "component": []}
    for k, v in gc.items():
        categories[v] = categories.get(v, []) + [k]
    if categories:
        gdef.statements.append(
            feaast.GlyphClassDefStatement(
                _to_inline_class(categories["base"]),
                _to_inline_class(categories["mark"]),
                _to_inline_class(categories["ligature"]),
                _to_inline_class(categories["component"]),
            )
        )
        ff.statements.append(gdef)
