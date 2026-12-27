import pytest

from djbench.names import clean


@pytest.mark.parametrize(
    ("title", "artist", "expected"),
    [
        # Guests move behind the artist, and promotion goes.
        ("Go (feat. Moby)", "Chris Stussy", "Go - Chris Stussy ft Moby"),
        (
            "Escape ft. Hayla (Spencer Brown Remix)",
            "Kx5",
            "Escape (Spencer Brown Remix) - Kx5 ft Hayla",
        ),
        ("Beware [TECH HOUSE]", "Klazer", "Beware - Klazer"),
        ("Mami | Official Video", "X", "Mami - X"),
        ("Africa (Kamarena Remix) [Free Download]", "Toto", "Africa (Kamarena Remix) - Toto"),
        # The wording of a remix stays whole.
        ("Call On Me (Tech House Mix)", "Eric Prydz", "Call On Me (Tech House Mix) - Eric Prydz"),
        (
            "Instant Crush | Anunnakis Remix",
            "Daft Punk",
            "Instant Crush (Anunnakis Remix) - Daft Punk",
        ),
        ("Duro - Extended Mix", "Scavo", "Duro (Extended Mix) - Scavo"),
        ("Dirty Cash (Money Talks)", "Stevie V", "Dirty Cash (Money Talks) - Stevie V"),
        # Shouting is calmed; initials and stage names aren't.
        ("BEATS FOR THE UNDERGROUND", "MAU P", "Beats for the Underground - Mau P"),
        ("LA MuDANZA", "Bad Bunny", "La Mudanza - Bad Bunny"),
        ("Need You", "CHRSTPHR & PNAU", "Need You - CHRSTPHR & PNAU"),
        ("BABA O'RILEY", "THE WHO", "Baba O'Riley - The Who"),
        # Artists: "A, B & C", once each, and duos keep their "&".
        (
            "Hold Up",
            "Late Replies · Kastro · Lewis · Kastro",
            "Hold Up - Late Replies, Kastro & Lewis",
        ),
        ("Alive", "HUGEL, Divolly & Markward", "Alive - Hugel, Divolly & Markward"),
        (
            "Anywhere",
            "Afrojack, Lucas & Steve, Dubvision",
            "Anywhere - Afrojack, Lucas & Steve & Dubvision",
        ),
        ("Joker", "Jackers vs. Miller", "Joker - Jackers vs Miller"),
        ("Untitled", "", "Untitled"),
    ],
)
def test_clean(title, artist, expected):
    assert clean(title, artist) == expected


def test_clean_leaves_a_tidy_name_alone():
    name = clean("Carry Me Home (Extended Mix)", "Above & Beyond & Zoë Johnston")
    assert name == "Carry Me Home (Extended Mix) - Above & Beyond & Zoë Johnston"
