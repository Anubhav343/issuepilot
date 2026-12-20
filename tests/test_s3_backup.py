"""Tests for the backup script's key naming and commands, with a fake S3 client so nothing touches AWS."""

import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "s3_backup.py"
spec = importlib.util.spec_from_file_location("s3_backup", SCRIPT)
s3_backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s3_backup)


class FakeS3:
    def __init__(self):
        self.uploads = []
        self.downloads = []

    def upload_file(self, filename, bucket, key):
        self.uploads.append((filename, bucket, key))

    def download_file(self, bucket, key, filename):
        self.downloads.append((bucket, key, filename))

    def list_objects_v2(self, Bucket, Prefix):
        stamp = datetime(2026, 12, 20, 2, 0, tzinfo=timezone.utc)
        return {"Contents": [{"Key": Prefix + "a.sql.gz", "Size": 42, "LastModified": stamp}]}


@pytest.fixture
def fake(monkeypatch):
    client = FakeS3()
    monkeypatch.setattr(s3_backup, "make_client", lambda: client)
    monkeypatch.setenv("BACKUP_BUCKET", "test-bucket")
    return client


def test_backup_key_is_dated_and_in_the_postgres_folder():
    now = datetime(2026, 12, 20, 2, 5, 9, tzinfo=timezone.utc)
    assert s3_backup.backup_key(now) == "postgres/2026/12/issuepilot-20261220T020509Z.sql.gz"


def test_upload_uses_the_given_key(fake, tmp_path):
    file = tmp_path / "dump.sql.gz"
    file.write_bytes(b"data")
    assert s3_backup.main(["upload", str(file), "--key", "custom/key"]) == 0
    assert fake.uploads == [(str(file), "test-bucket", "custom/key")]


def test_upload_without_a_key_makes_a_backup_key(fake, tmp_path):
    file = tmp_path / "dump.sql.gz"
    file.write_bytes(b"data")
    s3_backup.main(["upload", str(file)])
    _, _, key = fake.uploads[0]
    assert key.startswith("postgres/") and key.endswith(".sql.gz")


def test_upload_of_a_missing_file_exits_without_calling_s3(fake, tmp_path):
    with pytest.raises(SystemExit):
        s3_backup.main(["upload", str(tmp_path / "missing")])
    assert fake.uploads == []


def test_download_passes_bucket_key_and_destination(fake, tmp_path):
    s3_backup.main(["download", "postgres/x.sql.gz", str(tmp_path / "x.sql.gz")])
    assert fake.downloads == [("test-bucket", "postgres/x.sql.gz", str(tmp_path / "x.sql.gz"))]


def test_list_prints_the_objects(fake, capsys):
    s3_backup.main(["list", "postgres/"])
    assert "postgres/a.sql.gz" in capsys.readouterr().out


def test_a_missing_bucket_setting_exits(monkeypatch):
    monkeypatch.delenv("BACKUP_BUCKET", raising=False)
    monkeypatch.setattr(s3_backup, "make_client", lambda: object())
    with pytest.raises(SystemExit):
        s3_backup.main(["list"])
