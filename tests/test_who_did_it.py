"""Who did it? A note that names somebody else for a piece of work must not become the applicant's own.

The first check knew one shape, a name at the start of a sentence, and got 17 of the first 38 wordings here wrong. The
second went by a list of jobs, and "The smith mended two gates" was still read as the writer's work.
"""
import pytest

from proofline.domains.resume import check, done_by_the_writer, statement
from proofline.evidence import read
from proofline.model import SUPPORTED


def credited_to_another(line, note):
    return [c for c in check(line, read({"e1": note}, ["e1"])) if c.verdict != SUPPORTED and c.reason_code == "ROLE_BELONGS_TO_ANOTHER"]


@pytest.mark.parametrize(("line", "note"), [
    ("Wrote the parser and the search page.", "I wrote the parser, Olga wrote the search page and Tim did the server."),
    ("Wrote the parser and the search page for an archive tool built by four students.", "Four of us. I wrote the parser, Olga wrote the search page and Tim did the server."),
    ("Wrote the parser and set up the server.", "I wrote the parser and Tim set up the server."),
    ("Planted the hedge.", "I dug the beds; my uncle planted the hedge."),
    ("Planted the hedge.", "I dug the beds while my uncle planted the hedge."),
    ("Built the stage for the school play.", "I painted the backdrop. Two volunteers built the stage."),
    ("Built the lamp.", "The engineer built the lamp."),
    ("Built the reading lamp for the lab.", "The other engineer built the reading lamp, I ordered the parts."),
    ("As an engineer, built the reading lamp.", "The other engineer built the reading lamp, I ordered the parts."),
    ("Wrote the menu.", "I worked with Lena, who wrote the menu."),
    ("Designed the logo and the flyer.", "I made the flyer. The logo was designed by a freelance artist."),
    ("Drew the map and the legend.", "Hana drew the map and the legend, I printed them."),
    ("Trained the new cashiers.", "The manager set the prices and trained the new cashiers."),
    ("Repaired both bicycles.", "Two bicycles came in broken. The mechanic did both, I handed over the tools."),
    ("Fixed the leak in the boat house.", "The leak in the boat house was fixed by my brother, I held the torch."),
    ("Taught the beginners' class.", "On Mondays I opened the hall, and Ines taught the beginners' class."),
    # jobs that are on no list
    ("Mended two gates.", "I fed the goats. The smith mended two gates."),
    ("Fed the goats and mended two gates.", "I fed the goats. The smith mended two gates."),
    ("Painted the hallway.", "The decorator painted the hallway, I moved the furniture."),
    ("Wrote the wedding song.", "My flatmate wrote the wedding song."),
    ("Repaired the organ.", "An organ restorer repaired the organ."),
    ("Baked the cake.", "The landlady baked the cake."),
    ("Translated the leaflet.", "The interpreter translated the leaflet into Polish and I laid it out."),
    ("Designed the poster.", "The illustrator designed the poster."),
    ("Cut the tiles.", "The tiler cut the tiles, I mixed the grout."),
    ("Drew the plans for the extension.", "A surveyor drew the plans for the extension."),
    ("Sewed the costumes.", "A parent sewed the costumes."),
    ("Sewed the costumes.", "Two parents sewed the costumes."),
    ("Shot the film.", "A camerawoman shot the film."),
    ("Shot the film.", "The film was shot by a camerawoman."),
    ("Tuned the piano.", "The piano was tuned by a specialist from Leeds."),
    ("Built the oven.", "I drew the oven, a stonemason from the village built it."),
    ("Repaired the oven.", "The old postman from the village repaired the oven."),
])
def test_work_of_somebody_else_raises_a_doubt(line, note):
    found = credited_to_another(line, note)
    assert found and all(c.quotes and not c.firm for c in found)          # wording can be read in two ways, so the reader decides, with the sentence in view


@pytest.mark.parametrize(("line", "note"), [
    ("Built the shed.", "Later built the shed behind the shop."),
    ("Made the posters for the school fair.", "Also made the posters for the school fair."),
    ("Taught yoga.", "Mondays taught yoga in the community hall."),
    ("Wrote the parser.", "I wrote the parser, Olga wrote the search page and Tim did the server."),
    ("Wrote the parser for a search tool.", "Olga wrote the search page. I wrote the parser for the search tool."),
    ("Drew the map and the legend.", "I drew the map and the legend, Hana printed them."),
    ("Wrote the map and the login page.", "I wrote the map and the login page, Hana did the design."),
    ("Coached an under-9 team with a parent.", "My brother and I coach the under-9 team."),
    ("Ran the stall with a neighbour.", "Mr Okafor and I ran the stall every Saturday."),
    ("Translated the menu into Spanish.", "The chef wrote the menu and I translated it into Spanish."),
    ("Translated the menu into Spanish.", "The chef wrote the menu, I translated the menu into Spanish."),
    ("Tested the app with 12 people.", "Hana built the app, I tested it with 12 people."),
    ("Set up the server.", "Set up the server, Hana wrote the client."),
    ("Trained two new cashiers.", "The manager asked me to train two new cashiers and I did."),
    ("Prepared the slides that Lena presented.", "I prepared the slides, Lena presented them."),
    ("Kept the accounts, which the treasurer checked.", "Kept the accounts. The treasurer checked them."),
    ("Built the front end in React.", "Built the front end in React; Omar built the back end."),
    ("Sorted the parts in Excel.", "I listed the parts, Excel did the sorting."),
    ("Organised the rota.", "Often organised the rota when the manager was away."),
    ("Ran the kitchen on Sundays.", "Sundays ran the kitchen alone."),
    ("Taught the class with Ines.", "Ines and me taught the class."),
    ("Supported the manager who planned the shifts.", "The manager planned the shifts, I supported her."),
    # things that act, groups the writer belongs to, and sentences that name what was done first
    ("Collected 3,000 pages with a crawler.", "I wrote a crawler. The crawler collected 3,000 pages."),
    ("Cut errors by half.", "The parser cut errors by half. I wrote it."),
    ("Raised £450 at the spring fair.", "The spring fair raised £450. I ran the cake stall."),
    ("Won the quiz.", "Our team won the quiz."),
    ("Painted the fence.", "The old fence painted, two gates mended."),
    ("Mended two gates.", "Two gates mended."),
    ("Taught yoga.", "The second year taught yoga twice a week."),
    ("Repaired the organ with an organ restorer.", "An organ restorer and I repaired the organ."),
    ("Repaired the organ with an organ restorer.", "The restorer repaired the organ with me."),
    ("Made the cake.", "The customer asked for a cake and I made it."),
    ("Sorted the parcels.", "The computer sorted the list, I sorted the parcels."),
    ("Wrote the user manual.", "The user manual written in two weeks."),
    ("Planted 40 trees.", "The council gave us 40 trees and we planted them."),
    ("Built a stage.", "The stage I built with two others stood for a week."),
    ("Assisted the smith who mended two gates.", "The smith mended two gates and I assisted him."),
    ("Ran errands for the landlady who baked the cake.", "The landlady baked the cake. I ran errands for her."),
    ("Repaired the barn roof.", "The barn roof repaired last spring."),
    ("Won the prize for the best cake.", "My cake won the prize for the best cake."),
    ("Trained the new waiter.", "The owner hired a new waiter and I trained him."),
])
def test_the_writers_own_work_raises_none(line, note):
    assert not credited_to_another(line, note)


@pytest.mark.parametrize(("words", "note", "own"), [
    ("mended two gates", "I fed the goats. The smith mended two gates.", False),
    ("mended two gates", "Fed the goats, mended two gates. Olga cleaned.", True),
    ("collected 3,000 pages", "Olga wrote a crawler. The crawler collected 3,000 pages.", False),
    ("painted the fence", "Olga cooked. The fence was painted in May.", True),
    ("won the quiz", "Our team won the quiz. Olga knew the last answer.", False),
])
def test_when_the_notes_show_the_writer_doing_it(words, note, own):
    assert done_by_the_writer(words, read({"e1": note}, ["e1"])) is own


def test_a_doubt_about_one_part_is_asked_as_a_sentence_of_its_own():
    """Asked about a whole line with four true parts in it, the model waved the fifth through."""
    line = "Wrote the parser and the search page for an archive tool built by four students."
    [found] = credited_to_another(line, "Four of us. I wrote the parser, Olga wrote the search page and Tim did the server.")
    assert statement(found, line).startswith("I wrote the search page")
