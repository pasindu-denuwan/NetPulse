"""
Unit tests for SettingsStore persistence and validation.
"""

from src.app.data.settings_store import SettingsStore


def test_settings_defaults(tmp_path):
    s_file = tmp_path / "test_settings.json"
    store = SettingsStore(settings_file=s_file)

    assert store.proxy_host == "192.168.16.2"
    assert store.proxy_port == 3128
    assert store.timeout_seconds == 4.0
    assert store.proxy_url == "http://192.168.16.2:3128"


def test_settings_save_and_reload(tmp_path):
    s_file = tmp_path / "test_settings.json"
    store = SettingsStore(settings_file=s_file)

    store.proxy_host = "10.0.0.50"
    store.proxy_port = 8080
    store.timeout_seconds = 5.5

    # Reload in a new instance
    store2 = SettingsStore(settings_file=s_file)
    assert store2.proxy_host == "10.0.0.50"
    assert store2.proxy_port == 8080
    assert store2.timeout_seconds == 5.5


def test_settings_validation_invalid_host(tmp_path):
    s_file = tmp_path / "test_settings.json"
    store = SettingsStore(settings_file=s_file)

    failed = False
    try:
        store.proxy_host = "invalid$$$host@!"
    except ValueError:
        failed = True
    assert failed, "Expected ValueError on invalid host"


def test_settings_validation_invalid_port(tmp_path):
    s_file = tmp_path / "test_settings.json"
    store = SettingsStore(settings_file=s_file)

    failed1 = False
    try:
        store.proxy_port = 999999
    except ValueError:
        failed1 = True
    assert failed1, "Expected ValueError on port 999999"

    failed2 = False
    try:
        store.proxy_port = -1
    except ValueError:
        failed2 = True
    assert failed2, "Expected ValueError on port -1"


def test_settings_reset(tmp_path):
    s_file = tmp_path / "test_settings.json"
    store = SettingsStore(settings_file=s_file)

    store.proxy_host = "10.0.0.1"
    store.proxy_port = 9090
    assert store.proxy_host == "10.0.0.1"

    store.reset_to_defaults()
    assert store.proxy_host == "192.168.16.2"
    assert store.proxy_port == 3128
