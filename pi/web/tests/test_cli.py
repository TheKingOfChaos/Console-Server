import pytest

from console_web import cli
from console_web.users import Role, UserStore


def run(capsys, *argv):
    code = cli.main(list(argv))
    out, err = capsys.readouterr()
    return code, out, err


def test_reset_password_prints_new_password(settings, capsys):
    store = UserStore(settings.users_db)
    store.create("alice", "old-password-1", Role.OPERATOR)
    code, out, err = run(capsys, "reset-password", "alice")
    assert code == 0
    pw = out.strip()
    assert len(pw) == 16 and pw.isalnum()
    assert store.verify("alice", pw) is not None
    assert store.verify("alice", "old-password-1") is None
    assert "alice" in err


def test_reset_password_unknown_user_fails(settings, capsys):
    UserStore(settings.users_db)
    code, out, err = run(capsys, "reset-password", "nobody")
    assert code == 1 and out == ""
    assert "no such user" in err


def test_create_admin(settings, capsys):
    code, out, _ = run(capsys, "create-admin", "admin")
    assert code == 0
    pw = out.strip()
    assert len(pw) == 16
    store = UserStore(settings.users_db)
    user = store.verify("admin", pw)
    assert user is not None and user.role == Role.ADMIN and user.source == "local"


def test_create_admin_if_no_admin_skips_when_one_exists(settings, capsys):
    store = UserStore(settings.users_db)
    store.create("boss", "boss-password-1", Role.ADMIN)
    code, out, err = run(capsys, "create-admin", "admin", "--if-no-admin")
    assert code == 0 and out == ""
    assert store.get("admin") is None
    assert "already" in err


def test_create_admin_takes_password_from_environment(settings, capsys, monkeypatch):
    monkeypatch.setenv("CONSOLE_WEB_ADMIN_PASSWORD", "given-password-1")
    code, out, _ = run(capsys, "create-admin", "admin", "--if-no-admin")
    assert code == 0 and out == ""  # the caller knows it; never echoed
    assert UserStore(settings.users_db).verify("admin", "given-password-1") is not None


def test_create_admin_rejects_short_environment_password(settings, capsys, monkeypatch):
    monkeypatch.setenv("CONSOLE_WEB_ADMIN_PASSWORD", "short")
    code, out, err = run(capsys, "create-admin", "admin")
    assert code == 1 and out == ""
    assert "at least" in err


def test_usage_error(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["bogus"])
    assert e.value.code == 2
