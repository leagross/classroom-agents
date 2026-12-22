from sqlalchemy import create_engine

import db


def test_unreachable_database_disables_persistence_instead_of_crashing(monkeypatch, capsys):
    monkeypatch.setattr(db.connection, "_engine", create_engine("postgresql+psycopg2://u:p@no-such-host.invalid/db"))
    db.init_db()  # must not raise
    assert not db.is_enabled()
    assert "UNREACHABLE" in capsys.readouterr().out
    assert db.load_track("x") is None  # later calls are no-ops, as with no DATABASE_URL
