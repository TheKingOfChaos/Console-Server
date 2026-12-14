import pytest

from console_web import portnames


def test_names():
    assert len(portnames.ALL) == 48
    assert portnames.ALL[0] == "serial1" and portnames.ALL[-1] == "serial48"


def test_number_board_jack_device():
    assert portnames.number("serial17") == 17
    assert portnames.board("serial17") == 2
    assert portnames.jack("serial17") == 1
    assert portnames.device("serial48") == "b3p16"
    assert portnames.device("serial5") == "b1p05"


def test_from_legacy():
    assert portnames.from_legacy("b2p01") == "serial17"
    assert portnames.from_legacy("b1p05") == "serial5"
    assert portnames.from_legacy("b4p01") is None
    assert portnames.from_legacy("serial5") is None


@pytest.mark.parametrize("bad", ["serial05", "serial49", "serial0", "b1p01", ""])
def test_number_rejects(bad):
    with pytest.raises(ValueError):
        portnames.number(bad)
