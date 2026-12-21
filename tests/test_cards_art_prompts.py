"""Image prompts for cards stay short enough for low-cost image models."""

import pytest

from backend.engine.cards.art import card_art_prompt
from backend.engine.cards.art_prompts import MAX_ART_PROMPT_WORDS, clip_art_prompt
from backend.engine.cards.base_set import BASE_SET_CARDS
from backend.engine.cards.card_generator import CardDraftSchema, normalize_card_draft
from backend.engine.cards.models import CardKind


@pytest.mark.parametrize(
    ("raw", "short"),
    [
        ('"A fox leaps.  Dark forest."', "A fox leaps. Dark forest."),
        ("A fox leaps. " + "detail " * 40 + "end.", "A fox leaps."),
        ("fox " * 50, " ".join(["fox"] * MAX_ART_PROMPT_WORDS)),
        ("", ""),
    ],
)
def test_long_prompts_lose_their_last_sentences(raw, short):
    assert clip_art_prompt(raw) == short


def test_the_setting_behind_the_motif_survives_the_limit():
    prompt = (
        "A cloaked smuggler lifts a glowing brass lantern high above the bow of a narrow boat. "
        "Behind them a dark harbor with one tall lighthouse in thick fog, pale green light."
    )
    assert clip_art_prompt(prompt) == prompt


def test_generated_cards_get_a_short_prompt():
    draft = CardDraftSchema(
        name="Fox", kind=CardKind.TRICK, cost=1, image_prompt="A fox leaps. " + "fur " * 60
    )
    assert normalize_card_draft(draft).image_prompt == "A fox leaps."


def test_the_prompt_of_a_card_without_one_has_no_game_terms():
    for card in BASE_SET_CARDS.values():
        prompt = card_art_prompt(card)
        assert "Visual themes" not in prompt
        assert len(prompt.split()) <= 60, prompt
