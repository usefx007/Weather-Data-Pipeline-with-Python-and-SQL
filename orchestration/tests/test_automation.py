"""Offline checks; no Docker, external API, or live warehouse required."""
import json
from pathlib import Path
import shutil
import sys
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'orchestration'))
import run_batch
from metadata_url import metadata_url


def test_metadata_credentials_encoded():
    assert metadata_url({'POSTGRES_USER':'a@b','POSTGRES_PASSWORD':'a:/#%','POSTGRES_DB':'db'}) == 'postgresql+psycopg2://a%40b:a%3A%2F%23%25@postgres/db'


def test_run_path_is_stable_and_isolated(tmp_path):
    a = run_batch.run_directory(tmp_path, '../run/1')
    assert a.parent == tmp_path / 'runs'
    assert a == run_batch.run_directory(tmp_path, '../run/1')
    assert a != run_batch.run_directory(tmp_path, 'run/2')
    with pytest.raises(ValueError):
        run_batch.run_directory(tmp_path, '')


def test_failed_extraction_invalidates_previous_manifests(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / 'extraction'))
    import config
    import extract_weather
    monkeypatch.setattr(config, 'RAW_DATA_DIR', tmp_path)
    monkeypatch.setattr(extract_weather, 'setup_logging', lambda **kw: None)
    monkeypatch.setattr(extract_weather, 'extract_all_cities', lambda **kw: {
        'is_fully_successful': False, 'successful_cities': ['Cairo'], 'saved_files': ['one.json']})
    batch = tmp_path / 'batch'
    batch.mkdir()
    for name in ('extraction.json', 'transformation.json'):
        (batch / name).write_text('{}')
    with pytest.raises(RuntimeError, match='Not all cities'):
        run_batch.extract(batch, '2026-12-11T00:00:00+00:00')
    assert not (batch / 'extraction.json').exists()
    assert not (batch / 'transformation.json').exists()
    assert len(list(batch.glob('attempt-*/extraction_report.json'))) == 1
    with pytest.raises(FileNotFoundError):
        run_batch.staging_csv(batch)


def test_sample_batch_transforms_and_load_path_is_current(tmp_path):
    batch = tmp_path / 'batch'
    attempt = batch / 'attempt-fixture'
    shutil.copytree(ROOT / 'data/raw', attempt / 'raw')
    run_batch.publish_json(batch / 'extraction.json', {'attempt': attempt.name,
        'cities': ['cairo','alexandria','mansoura','aswan','port_said']})
    run_batch.transform(batch)
    csv = run_batch.staging_csv(batch)
    assert csv.parent.parent == attempt
    import pandas as pd
    df = pd.read_csv(csv)
    assert len(df) == 3600
    assert df.groupby('city_key').size().eq(720).all()
    assert not df.duplicated(['city_key','recorded_at']).any()
    # Clearing extraction and publishing another attempt invalidates old staging.
    newer = batch / 'attempt-new'
    newer.mkdir()
    run_batch.publish_json(batch / 'extraction.json', {'attempt': newer.name, 'cities': []})
    with pytest.raises(RuntimeError, match='different extraction'):
        run_batch.staging_csv(batch)


def test_incomplete_transform_blocks_loading(tmp_path):
    batch = tmp_path / 'batch'
    attempt = batch / 'attempt-partial'
    shutil.copytree(ROOT / 'data/raw/cairo', attempt / 'raw/cairo')
    run_batch.publish_json(batch / 'extraction.json', {'attempt': attempt.name,
        'cities': ['cairo', 'aswan']})
    with pytest.raises(RuntimeError, match='Incomplete transformation'):
        run_batch.transform(batch)
    assert not (batch / 'transformation.json').exists()


def test_init_admin_reuses_existing(monkeypatch):
    import init_airflow
    monkeypatch.setenv('AIRFLOW_ADMIN_USERNAME', 'admin')
    with patch.object(init_airflow.subprocess, 'check_output', return_value=json.dumps([{'username':'admin'}])), patch.object(init_airflow.subprocess, 'run') as create:
        init_airflow.main()
        create.assert_not_called()


def test_successful_extraction_publishes_only_latest_attempt(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / 'extraction'))
    import config
    import extract_weather
    monkeypatch.setattr(config, 'RAW_DATA_DIR', tmp_path)
    monkeypatch.setattr(extract_weather, 'setup_logging', lambda **kw: None)
    seen = []
    def fake_extract(**kw):
        seen.append(kw)
        shutil.copytree(ROOT / 'data/raw', config.RAW_DATA_DIR)
        return {'is_fully_successful': True,
                'successful_cities': [c['display_name'] for c in config.CITIES.values()],
                'saved_files': [str(p) for p in config.RAW_DATA_DIR.glob('*/*.json')]}
    monkeypatch.setattr(extract_weather, 'extract_all_cities', fake_extract)
    batch = tmp_path / 'batch'
    run_batch.extract(batch, '2026-12-11T00:00:00+00:00')
    first, _ = run_batch.selected_attempt(batch)
    run_batch.extract(batch, '2026-12-11T00:00:00+00:00')
    second, _ = run_batch.selected_attempt(batch)
    assert first != second and first.exists()
    assert seen == [{'start_date':'2026-11-07','end_date':'2026-12-06'}] * 2
    run_batch.transform(batch)
    assert run_batch.staging_csv(batch).parent.parent == second
