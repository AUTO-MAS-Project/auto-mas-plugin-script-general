import pytest
from app.execution_session import ExecutionSessionSpec


@pytest.mark.asyncio
async def test_general_adapter_can_be_loaded_by_child_session(
    scheduler, tmp_path, monkeypatch
):
    from app.config import ConfigCollection, config_manager
    from app.core import Config, Plugin
    from app.execution_session.worker_entry import _import_plugin_class
    from app.models.config.game import GameDeviceEntry, GameEntry
    from app.plugin.base.script import ExecutionSessionCheckContext

    _, scripts, _, sid = scheduler
    script = scripts[sid]
    (tmp_path / "run.exe").touch()
    script.script.script_path = tmp_path / "run.exe"
    script.script.config_path = tmp_path / "config"
    script.script.log_path = tmp_path / "run.log"
    await script.commit()
    with Plugin.execution_adapter(script) as (decl, module):
        adapter = _import_plugin_class(module)
        assert adapter().decl is decl
        assert adapter.script_type_key == "General"
        ctx = ExecutionSessionCheckContext(
            session=ExecutionSessionSpec.resolve("child_session")
        )
        assert await decl.execution_session_reason(script, ctx) is None
        script.game_options.enabled = True
        for kind in ("URL", "Emulator", "Client"):
            script.game_options.type = kind
            await script.commit()
            assert (
                await decl.execution_session_reason(script, ctx) == "unsupported_config"
            )

        games = ConfigCollection.build([GameEntry])
        await games.activate()
        client = games.add(GameEntry, payload={"info": {"type": "client"}})
        emulator = games.add(GameEntry)
        await games.commit()
        monkeypatch.setitem(config_manager._collections, "games", games)
        monkeypatch.setattr(Config, "GameConfig", games)
        for target, owner, reason in (
            (client, script, None),
            (emulator, next(iter(script.users.values())), "unsupported_config"),
        ):
            device = games[target].devices.add(GameDeviceEntry)
            await games[target].devices.commit()
            owner.game.game_id = target
            owner.game.device_id = device
            await owner.commit()
            assert await decl.execution_session_reason(script, ctx) == reason
