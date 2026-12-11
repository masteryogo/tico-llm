

def test_saving_config_keeps_fields_this_build_does_not_know(tmp_path) -> None:
    """An older daemon sharing config.json must not erase a newer one's settings."""
    import json

    from tico_llm.core.config import load_settings, save_persisted_config

    settings = load_settings(data_dir=tmp_path)
    settings.ensure_dirs()
    settings.config_path.write_text(
        json.dumps({"from_a_future_build": {"keep": "me"}}), encoding="utf-8"
    )

    save_persisted_config(settings, {"routing_mode": "local"})

    saved = json.loads(settings.config_path.read_text(encoding="utf-8"))
    assert saved["from_a_future_build"] == {"keep": "me"}
    assert saved["routing_mode"] == "local"
