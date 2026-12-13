import pytest

from console_web import identity


def make_ports(path, boards):
    path.mkdir(parents=True, exist_ok=True)
    for b in boards:
        for j in (1, 2, 16):
            (path / f"b{b}p{j:02d}").write_text("", encoding="utf-8")


@pytest.mark.parametrize("boards, model", [(0, ""), (1, "CON0116"), (2, "CON0132"),
                                           (3, "CON0148"), (4, "CON0148")])
def test_model_from_board_count(tmp_path, boards, model):
    d = tmp_path / "dev/rs232"
    make_ports(d, range(1, boards + 1))
    (d / "notaport").write_text("", encoding="utf-8")
    assert identity.board_count(d) == boards
    assert identity.model(boards) == model


def test_board_count_missing_dir_and_gaps(tmp_path):
    assert identity.board_count(tmp_path / "nope") == 0
    make_ports(tmp_path / "r", [1, 3])
    assert identity.board_count(tmp_path / "r") == 2


def test_description_auto_and_override():
    assert identity.description("", "CON0148") == "TKOC Computer And Design CON0148 console server"
    assert identity.description("", "") == "TKOC Computer And Design console server"
    assert identity.description("Rack 7 console", "CON0116") == "Rack 7 console"


def test_boards_present(tmp_path):
    assert identity.boards_present(tmp_path / "nope") == set()
    make_ports(tmp_path / "r", [1, 3])
    assert identity.boards_present(tmp_path / "r") == {1, 3}
