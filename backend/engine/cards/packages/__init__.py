"""Talewyrd packages: ``.cardz`` (cards) and ``.deckz`` (one deck with its cards).

Format and import rules: ``docs/specs/card_library.md``.

* ``schema``: the manifest ``talewyrd.json`` and the limits.
* ``content``: checked package content in memory and the change hashes.
* ``reader`` / ``writer``: ZIP archive <-> checked package content.
* ``export``: package content from a player's collection.
* ``plan`` / ``preview``: what an import would do, and how the player sees it.
* ``pending``: uploaded packages waiting for the player's confirmation.
* ``source``: a hand-written JSON source with own cards and decks (``scripts/card_workshop.py``).
* ``store``: carries out a plan in one transaction.
"""
