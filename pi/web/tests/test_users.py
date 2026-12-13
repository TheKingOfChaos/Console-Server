import os
import sys

import pytest

from console_web.users import LastAdminError, Role, UserError, UserStore


@pytest.fixture
def store(tmp_path):
    return UserStore(tmp_path / "users.db")


def test_create_and_verify(store):
    u = store.create("Alice", "correct-horse", Role.ADMIN)
    assert u.username == "alice" and u.role == Role.ADMIN and u.source == "local"
    v = store.verify("ALICE", "correct-horse")
    assert v is not None and v.username == "alice" and v.last_login is not None
    assert store.get("alice").enabled


def test_wrong_password_none(store):
    store.create("alice", "correct-horse", Role.VIEWER)
    assert store.verify("alice", "wrong-password") is None
    assert store.verify("nobody", "x") is None


def test_disabled_user_cannot_verify(store):
    store.create("root", "correct-horse", Role.ADMIN)
    store.create("bob", "correct-horse", Role.OPERATOR)
    store.set_enabled("bob", False)
    assert store.verify("bob", "correct-horse") is None


def test_last_admin_protected(store):
    store.create("a1", "correct-horse", Role.ADMIN)
    with pytest.raises(LastAdminError):
        store.set_enabled("a1", False)
    with pytest.raises(LastAdminError):
        store.set_role("a1", Role.OPERATOR)
    with pytest.raises(LastAdminError):
        store.delete("a1")
    store.create("a2", "correct-horse", Role.ADMIN)
    store.set_role("a1", Role.VIEWER)
    with pytest.raises(LastAdminError):
        store.delete("a2")
    store.set_enabled("a1", False)
    store.delete("a1")


def test_ldap_admin_does_not_count(store):
    store.create("a1", "correct-horse", Role.ADMIN)
    store.record_ldap_login("ldapadmin", Role.ADMIN)
    with pytest.raises(LastAdminError):
        store.delete("a1")


def test_ldap_user_has_no_password(store):
    u = store.record_ldap_login("Carol", Role.OPERATOR)
    assert u.source == "ldap" and u.username == "carol"
    assert store.verify("carol", "") is None
    assert store.verify("carol", "anything-long-enough") is None
    u2 = store.record_ldap_login("carol", Role.ADMIN)
    assert u2.role == Role.ADMIN and u2.last_login is not None


def test_validation(store):
    with pytest.raises(UserError):
        store.create("bad name", "correct-horse", Role.VIEWER)
    with pytest.raises(UserError):
        store.create("ok", "short", Role.VIEWER)
    store.create("ok", "correct-horse", Role.VIEWER)
    with pytest.raises(UserError):
        store.create("ok", "correct-horse", Role.VIEWER)
    with pytest.raises(UserError):
        store.set_password("ok", "short")
    store.set_password("ok", "another-long-pass")
    assert store.verify("ok", "another-long-pass")
    assert Role.parse("Admin") == Role.ADMIN
    with pytest.raises(UserError):
        Role.parse("root")


def test_list(store):
    store.create("b", "correct-horse", Role.VIEWER)
    store.create("a", "correct-horse", Role.ADMIN)
    assert [u.username for u in store.list()] == ["a", "b"]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes")
def test_db_file_mode_0600(tmp_path):
    UserStore(tmp_path / "users.db")
    assert (os.stat(tmp_path / "users.db").st_mode & 0o777) == 0o600


def test_verify_does_not_hold_db_lock(store, monkeypatch):
    import threading
    import time
    store.create("alice", "correct-horse", Role.ADMIN)
    started = threading.Event()
    real = store._ph

    class SlowHasher:
        def verify(self, h, p):
            started.set()
            time.sleep(1.5)
            return real.verify(h, p)

        def __getattr__(self, name):
            return getattr(real, name)

    monkeypatch.setattr(store, "_ph", SlowHasher())
    res = {}
    t = threading.Thread(
        target=lambda: res.update(u=store.verify("alice", "correct-horse")))
    t.start()
    assert started.wait(5)
    t0 = time.monotonic()
    assert store.get("alice") is not None
    assert len(store.list()) == 1
    store.create("bob", "correct-horse", Role.VIEWER)  # write also not blocked
    assert time.monotonic() - t0 < 1.0
    t.join()
    assert res["u"] is not None


def test_password_length_cap(store):
    with pytest.raises(UserError):
        store.create("big", "x" * 1025, Role.VIEWER)
    store.create("ok", "x" * 1024, Role.VIEWER)
    assert store.verify("ok", "x" * 1025) is None
    assert store.verify("ok", "x" * 1024) is not None


def test_invalid_role_is_user_error(store):
    with pytest.raises(UserError):
        store.create("a", "correct-horse", 99)
    store.create("a", "correct-horse", Role.ADMIN)
    with pytest.raises(UserError):
        store.set_role("a", 0)
    with pytest.raises(UserError):
        store.record_ldap_login("l", 7)


def test_chmod_error_policy(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise PermissionError("nope")

    monkeypatch.setattr(os, "chmod", boom)
    if os.name == "nt":
        UserStore(tmp_path / "users.db")  # ignored on Windows
    else:
        with pytest.raises(OSError):
            UserStore(tmp_path / "users.db")
