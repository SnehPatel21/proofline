"""The small inference model, with its answers scripted. Only the pinned download touches the network, and never here."""
import pytest

from proofline import nli


class Scripted(nli.ConflictReader):
    def __init__(self, conflict, gap):
        self.conflict, self.gap, self.asked = conflict, gap, []

    def entails(self, text, statement):
        self.asked.append(text)
        return self.conflict if statement in nli.CONFLICT else self.gap


@pytest.mark.parametrize(("conflict", "gap", "answer"), [(0.9, 0.2, True), (0.1, 0.8, False), (0.4, 0.4, False)])
def test_the_stronger_reading_wins_and_a_tie_is_a_gap(conflict, gap, answer):
    reader = Scripted(conflict, gap)
    assert reader("The claim states four. The document says five.") is answer
    assert reader.asked[0] == "The line says four. The record says five."


def test_a_download_with_the_wrong_hash_is_refused(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PROOFLINE_CACHE", str(tmp_path))
    target = nli.cache_folder() / "tokenizer.json"
    target.parent.mkdir(parents=True)
    target.write_text("{}")
    with pytest.raises(RuntimeError, match="checksum"):
        nli.fetch("tokenizer.json")
    assert nli.load() is None and "did not load" in capsys.readouterr().err    # said at the start, not in the middle of a run
