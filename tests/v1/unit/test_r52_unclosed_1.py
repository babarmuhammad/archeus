"""archeus/infra/db/migrate.py `migrations`: reading each migration file must close it. An
unclosed file warns ResourceWarning when it is freed, and on Windows it keeps the file locked
until then. The probe records every warning emitted while the listing runs (no file is left
for the garbage collector to find later)."""

import gc

import pytest
import warnings

from archeus.infra.db import migrate


def _listing_warnings(directory):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always', ResourceWarning)
        migrate.migrations(str(directory))
        gc.collect()
    return [w for w in caught if issubclass(w.category, ResourceWarning)]


@pytest.mark.xfail(strict=True, reason="migrate.py:38 migrations() opens each file without closing it (open(...).read()), so a ResourceWarning is emitted for every migration file")
def test_listing_the_migrations_leaves_no_file_open(tmp_path):
    (tmp_path / '0001_one.sql').write_text('CREATE TABLE one (x);\n', encoding='utf-8')
    (tmp_path / '0002_two.sql').write_text('CREATE TABLE two (x);\n', encoding='utf-8')
    assert _listing_warnings(tmp_path) == []


def test_the_listing_still_returns_each_migration_text(tmp_path):
    (tmp_path / '0001_one.sql').write_text('CREATE TABLE one (x);\n', encoding='utf-8')
    assert migrate.migrations(str(tmp_path)) == [(1, '0001_one.sql', 'CREATE TABLE one (x);\n')]
