"""Token sesi disimpan sebagai hash, bukan teks asli."""

import hashlib

from features import auth


class _Cur:
    def __init__(self, row=None):
        self.calls = []
        self._row = row

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        return self

    def fetchone(self):
        return self._row


class _Conn:
    def __init__(self, cur):
        self._cur = cur

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def cursor(self):
        return self._cur

    def commit(self):
        pass

    def close(self):
        pass


def test_hash_token_is_sha256_hex():
    assert auth.hash_token('abc') == hashlib.sha256(b'abc').hexdigest()
    assert len(auth.hash_token('abc')) == 64


def test_verify_token_queries_with_hash(monkeypatch):
    cur = _Cur(row=None)
    monkeypatch.setattr(auth, 'get_db_connection', lambda: _Conn(cur))
    auth.verify_token('rahasia')
    assert cur.calls[0][1] == (auth.hash_token('rahasia'),)
    assert all('rahasia' not in str(p) for _, p in cur.calls)


def test_logout_deletes_by_hash(monkeypatch):
    cur = _Cur()
    monkeypatch.setattr(auth, 'get_db_connection', lambda: _Conn(cur))
    auth.logout('rahasia')
    assert cur.calls[0][1] == (auth.hash_token('rahasia'),)
