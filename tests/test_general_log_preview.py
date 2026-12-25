import pytest

from auto_mas_general_adapter.plugin import Plugin


@pytest.mark.asyncio
async def test_editor_preview_uses_saved_path_and_explicit_draft(scheduler, tmp_path):
    _, scripts, _, sid = scheduler
    sample = tmp_path / "run-2026-10-01.log"
    sample.write_text("old")
    current = tmp_path / "run-2026-11-25.log"
    current.write_bytes(b"first\r\nlast\r\n")
    script = scripts[sid]
    script.script.log_path = sample
    script.script.log_path_format = "run-%Y-%m-%d"
    await script.commit()
    plugin = Plugin()

    async def preview(mode="tail", fmt=None):
        return await plugin.preview(str(sid), mode, 1, fmt=fmt)

    assert await preview() == (current.name, ["last"], True)
    assert await preview(fmt="") == (sample.name, ["old"], False)
    assert await preview(fmt="other-%Y") is None
    with pytest.raises(ValueError):
        await preview(fmt="%Q")
    sample.unlink()
    with pytest.raises(FileNotFoundError):
        await preview(fmt="")
    assert await preview("head") == (current.name, ["first"], True)
