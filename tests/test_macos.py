import sys
from pathlib import Path

import pytest
from app.services.common.custom_script import execute_script_task
from app.utils import ProcessManager, process

from auto_mas_general_adapter.launch import launch_script, stop_previous_script

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="macOS desktop")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("mode", "shell_shebang"),
    [(0o600, False), (0o700, False), (0o700, True)],
)
async def test_general_script_uses_its_own_directory_and_process(
    tmp_path, monkeypatch, mode, shell_shebang
):
    script = tmp_path / "示例 script.py"
    script.write_text(
        '#!/bin/sh\nprintf "%s" "${1:-hook}" > result'
        if shell_shebang
        else "import sys\nfrom pathlib import Path\nPath('result').write_text(sys.argv[1] if len(sys.argv) > 1 else 'hook')"
    )
    script.chmod(mode)
    monkeypatch.setattr(process, "kill_process", lambda path: pytest.fail(str(path)))
    await stop_previous_script(Path(sys.executable))
    manager = ProcessManager()
    await launch_script(manager, script, ["完整 参数"])
    try:
        assert await manager.launched_process.wait() == 0
        assert (tmp_path / "result").read_text() == "完整 参数"
    finally:
        await manager.kill()
    assert await execute_script_task(script, "前置")
    assert (tmp_path / "result").read_text() == "hook"
