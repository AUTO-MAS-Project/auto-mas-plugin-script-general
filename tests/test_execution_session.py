from app.execution_session import ExecutionSessionSpec
from app.plugin.base.script import ExecutionSessionCheckContext

from auto_mas_general_adapter import PLUGIN
from auto_mas_general_adapter.config import GeneralConfig


async def test_general_only_supports_main_session():
    config = GeneralConfig.build()
    for session, expected in (("main", None), ("child_session", "unsupported_config")):
        context = ExecutionSessionCheckContext(
            session=ExecutionSessionSpec.resolve(session)
        )
        assert await PLUGIN.decl.execution_session_reason(config, context) == expected
