import json
from uuid import uuid4

import pytest
from app.config import ConfigCollection, config_manager
from app.utils import io as config_io

from auto_mas_general_adapter.config import GeneralConfig, GeneralUserConfig


async def test_general_legacy_accounts_migrate_without_changing_ids(tmp_path):
    from unittest.mock import Mock

    from app.core.config.upgrade import backup_legacy_general_documents

    from auto_mas_general_adapter.share_service import GeneralShareService

    path = tmp_path / "scripts.yaml"
    sid, first, second, hook = map(str, [uuid4(), uuid4(), uuid4(), uuid4()])

    def collection(kind, rows):
        return {"order": [{"uid": uid, "type": kind} for uid in rows], "data": rows}

    legacy = {
        "Info": {"Name": "原脚本"},
        "UserData": collection(
            "GeneralUserConfig",
            {
                first: {
                    "Info": {"Name": "旧账号", "Base": "native", "Status": False},
                    "Notify": {"Enabled": True, "IfSendStatistic": True},
                    "Notify_CustomWebhooks": collection(
                        "Webhook", {hook: {"Info": {"Name": "旧通知"}}}
                    ),
                },
                second: {"Info": {"Name": "另一账号"}},
            },
        ),
    }
    path.write_text(
        json.dumps(collection("GeneralConfig", {sid: legacy})), encoding="utf-8"
    )
    original = path.read_bytes()
    assert backup_legacy_general_documents(tmp_path)
    scripts = ConfigCollection.build([GeneralConfig], file=path)
    await scripts.activate()
    script = scripts[sid]
    assert script.info.name == "原脚本"
    assert [str(u.uid) for u in script.users.values()] == [first, second]
    account = script.users[first]
    assert account.info.name == "旧账号" and not account.info.enabled
    assert account.info.mode == "native"
    assert account.notify.enabled and account.notify.if_send_statistic
    assert account.custom_webhooks[hook].Info.Name == "旧通知"
    share = GeneralShareService(
        scripts=Mock(get_script=Mock(return_value=script)), config_center=Mock()
    )
    template, _ = share.build_share_config(sid, "分享")
    assert not {"users", "UserData", "execution_session"} & template.keys()
    script.info.name = "更新"
    await script.commit()
    await config_manager.flush()
    saved = config_io.read_dict_file(path)["data"][sid]
    assert not backup_legacy_general_documents(tmp_path)
    assert (tmp_path / "legacy-general-plugin" / path.name).read_bytes() == original
    assert "UserData" not in saved
    row = saved["users"]["data"][first]
    assert "Notify_CustomWebhooks" not in row
    assert row["custom_webhooks"]["data"][hook]["Info"]["Name"] == "旧通知"
    with pytest.raises(ValueError, match="UserData"):
        GeneralConfig.normalize_payload({**legacy, "users": {}})


@pytest.mark.asyncio
async def test_general_status_survives_reload(tmp_path, monkeypatch):
    from app.core import Config

    from auto_mas_general_adapter.config import GeneralUserConfig

    path = tmp_path / "scripts.yaml"
    scripts = ConfigCollection.build([GeneralConfig], file=path)
    await scripts.activate()
    sid = scripts.add(GeneralConfig)
    await scripts.commit()
    uid = scripts[sid].users.add(GeneralUserConfig, payload={"Info": {"Status": True}})
    await scripts[sid].users.commit()
    for enabled in (False, True):
        monkeypatch.setattr(Config, "ScriptConfig", scripts)
        assert await Config.update_user(
            str(sid), str(uid), {"Info": {"Status": enabled}}
        )
        await config_manager.flush()
        scripts = ConfigCollection.build([GeneralConfig], file=path)
        await scripts.activate()
        user = scripts[sid].users[uid]
        assert user.info.enabled is enabled


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "info", [{"plan_id": None}, {"plan_id": "invalid"}, "not a group"]
)
async def test_general_invalid_plan_update_uses_field_validation(info, monkeypatch):
    from app.core import Config
    from pydantic import ValidationError

    scripts = ConfigCollection.build([GeneralConfig])
    await scripts.activate()
    sid = scripts.add(GeneralConfig)
    await scripts.commit()
    users = scripts[sid].users
    uid = users.add(GeneralUserConfig)
    await users.commit()
    monkeypatch.setattr(Config, "ScriptConfig", scripts)
    with pytest.raises(ValidationError, match="info"):
        await Config.update_user(str(sid), str(uid), {"info": info})
    assert users[uid].info.plan_id == "-"


def test_legacy_json_conversion_keeps_nested_users_and_ownership():
    from app.core.config.upgrade import convert_legacy

    from auto_mas_general_adapter.config import UniversalPlanConfig

    sid, uid, pid = [str(uuid4()) for _ in range(3)]
    scripts = ConfigCollection.build([GeneralConfig])
    plans = ConfigCollection.build([UniversalPlanConfig])

    def old(key, kind, data):
        return {"instances": [{"uid": key, "type": kind}], key: data}

    script = convert_legacy(
        old(
            sid,
            "GeneralConfig",
            {
                "Info": {"Name": "旧托管"},
                "Run": {"ProxyTimesLimit": 0},
                "Script": {"ConfigPathMode": "文件夹"},
                "SubConfigsInfo": {
                    "UserData": old(
                        uid,
                        "GeneralUserConfig",
                        {
                            "Info": {
                                "Status": False,
                                "PlanMode": pid,
                                "RemainedDay": 0,
                                "Name": "旧账号",
                            },
                        },
                    )
                },
            },
        ),
        scripts,
    )["data"][sid]
    plan = convert_legacy(
        old(
            pid,
            "UniversalPlanConfig",
            {
                "Info": {
                    "Name": "旧计划",
                    "ScriptId": sid,
                    "ResetHour": 0,
                    "ResetMinute": 0,
                },
            },
        ),
        plans,
    )["data"][pid]
    assert script["info"]["name"] == "旧托管"
    assert script["run"]["proxy_times_limit"] == 0
    assert script["script"]["config_path_mode"] == "Folder"
    account = script["users"]["data"][uid]["info"]
    assert account["name"] == "旧账号" and not account["enabled"]
    assert account["remained_day"] == 0 and str(account["plan_id"]) == pid
    assert str(plan["info"]["script_id"]) == sid and plan["info"]["reset_hour"] == 0
