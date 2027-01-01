"""配置测试共用的真实激活与落盘隔离。"""

from pathlib import Path

from app.config import NodeState, config_manager


async def activate_config(config, path: Path | None = None):
    if path is not None:
        await config_manager.flush()
        for root in list(config_manager.iter_persist_roots()):
            if root.persist_path == path:
                config_manager.unregister_root(root)
        config_manager.register_root(config, path)
    if config.activation_state == NodeState.INACTIVE:
        await config.activate()
    await config_manager.flush()
    return config


async def create_runtime_tree(*, script_id="script", user_id="user"):
    """建立不启动执行器的真实运行树，供预下载状态和路径发布回归共用。"""
    from app.models.task import TaskItem, TaskScriptItem, TaskUserItem

    root = TaskItem()
    await root.activate()
    sid = root.scripts.add(
        TaskScriptItem, payload={"info": {"script_id": script_id, "name": "Script"}}
    )
    await root.scripts.commit()
    script = root.scripts[sid]
    uid = script.users.add(
        TaskUserItem, payload={"info": {"user_id": user_id, "name": "User"}}
    )
    await script.users.commit()
    await root.set_current_index(0)
    return root, script, script.users[uid]
