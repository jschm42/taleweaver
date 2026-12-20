"""Adventure feature modules: switch a feature on, off, or let the content decide.

* ``catalog``: the modules and how each one recognises its content in an adventure.
* ``settings``: the stored switch (``AdventureTemplate.features``) and its resolution.

Design notes: ``docs/specs/feature_modules.md``. The turn pipeline and the editor read the
resolved switches through this package; the modules' prompt and schema contributions are
added by the follow-up issues of the token-budget milestone.
"""
