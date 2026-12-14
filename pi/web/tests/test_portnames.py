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


def test_rename_legacy_logs(tmp_path):
    names = ["b1p05.log", "b1p05.log.1", "b2p01.log.2.gz", "b3p16.log",
             "serial9.log", "b4p01.log", "b1p17.log", "b1p05.txt", "notes"]
    for n in names:
        (tmp_path / n).write_text(n, encoding="utf-8")
    (tmp_path / "serial48.log").write_text("newer", encoding="utf-8")  # b3p16 must not overwrite
    (tmp_path / "b1p06.log").mkdir()                                   # not a file: left alone
    assert portnames.rename_legacy_logs(tmp_path) == 3
    left = sorted(p.name for p in tmp_path.iterdir())
    assert left == sorted(["serial5.log", "serial5.log.1", "serial17.log.2.gz", "b3p16.log",
                           "serial48.log", "serial9.log", "b4p01.log", "b1p17.log", "b1p05.txt",
                           "notes", "b1p06.log"])
    assert (tmp_path / "serial5.log").read_text(encoding="utf-8") == "b1p05.log"
    assert (tmp_path / "serial48.log").read_text(encoding="utf-8") == "newer"
    assert portnames.rename_legacy_logs(tmp_path) == 0        # safe to run again


def test_rename_legacy_logs_missing_dir(tmp_path):
    assert portnames.rename_legacy_logs(tmp_path / "nope") == 0
    assert portnames.rename_legacy_logs(str(tmp_path)) == 0   # a str path works too
