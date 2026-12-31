"""沿用宿主的快照标记。单文件按内容校验，目录仍由宿主恢复。"""

import hashlib
from os import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from auto_mas_core.utils import io


def _digest(path: Path) -> str:
    with path.open("rb") as stream:
        return "file:" + hashlib.file_digest(stream, "sha256").hexdigest()


def _copy(source: Path, target: Path, *, expected=None, before_replace=None) -> str:
    # 在目标卷暂存，校验实际写入的副本，写满或读失败都不覆盖原文件。
    target = Path(io.native_path(target, force=True))
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as tmp:
        staged = Path(tmp) / "config.tmp"
        if not io.copy_file_snapshot(Path(io.native_path(source, force=True)), staged):
            raise FileNotFoundError(source)
        digest = _digest(staged)
        if expected is not None and digest != expected:
            raise ValueError("原生配置文件快照摘要不匹配，已保留快照")
        if before_replace:
            before_replace(digest)
        replace(staged, target)
        return digest


def commit_native_file_snapshot(snapshot: Path, live: Path, *, script_id: str) -> None:
    snapshot.mkdir(parents=True, exist_ok=True)
    exists = live.exists()
    target = snapshot / "config.temp"
    # 刷新时旧文件仍由原标记引用。新标记提交失败时不可提前覆盖它。
    staged = snapshot / "config.next"
    baseline = _copy(live, staged) if exists else "file:absent"
    io.write_native_config_snapshot(
        snapshot, script_id=script_id, original_exists=exists, baseline=baseline
    )
    if exists:
        replace(staged, target)
    else:
        target.unlink(missing_ok=True)
        staged.unlink(missing_ok=True)


def restore_native_file(snapshot, live, state):
    if state.original_exists:
        # 标记提交后、换名之前中断时，仅恢复与已提交摘要一致的那份文件。
        source = snapshot / "config.temp"
        staged = snapshot / "config.next"
        if staged.is_file() and _digest(staged) == state.baseline:
            source = staged
        _copy(source, live, expected=state.baseline)
    else:
        live.unlink(missing_ok=True)


def _mark(snapshot, script_id, digest, *, pending):
    state = io.read_native_config_snapshot(snapshot, expected_script_id=script_id)
    if state is None:
        raise ValueError("未找到已提交的原生配置快照")
    io.write_native_config_snapshot(
        snapshot,
        script_id=script_id,
        original_exists=state.original_exists,
        baseline=state.baseline,
        injected=state.injected if pending else digest,
        pending_injected=digest if pending else None,
    )


def mark_native_config_injected(snapshot, live, *, script_id):
    fingerprint = _digest(live) if live.is_file() else io.dir_fingerprint(live)
    _mark(snapshot, script_id, fingerprint, pending=False)


def inject(snapshot, live, source, *, script_id, file_mode):
    # 必须在换入之前记录即将生效的指纹，强退时可区分账号副本与外部手改。
    def pending(fingerprint):
        _mark(snapshot, script_id, fingerprint, pending=True)

    if file_mode:
        fingerprint = _copy(source, live, before_replace=pending)
    else:
        with TemporaryDirectory(dir=snapshot.parent) as tmp:
            staged = Path(tmp) / "config"
            io.replace_dir(source, staged)
            fingerprint = io.dir_fingerprint(staged)
            pending(fingerprint)
            io.swap_in_dir(staged, live)
    _mark(snapshot, script_id, fingerprint, pending=False)


def _preserve(snapshot: Path, kind: str):
    target = snapshot.with_suffix("." + kind)
    if target.exists():
        target = target.with_name(f"{target.name}-{uuid4()}")
    snapshot.rename(target)
    marker = snapshot.with_suffix(".ready.json")
    if marker.exists():
        marker.rename(target.with_name(target.name + ".ready.json"))


def recover_native_config(snapshot, live, *, expected_script_id, file_mode):
    state = io.read_native_config_snapshot(
        snapshot, expected_script_id=expected_script_id
    )
    if not snapshot.exists():
        return "cleared"
    # 老版单文件快照可能没有归属标记，不能当作目录或半成品静默清空。
    if (
        state is None
        or state.baseline.startswith("file:") != file_mode
        or state.fingerprint_version != io.NATIVE_CONFIG_FINGERPRINT_VERSION
    ):
        _preserve(snapshot, "legacy")
        return "legacy"
    if not file_mode:
        return io.recover_native_config(
            snapshot,
            live,
            expected_script_id=expected_script_id,
            preserve_on_mismatch=True,
        )
    current = _digest(live) if live.exists() else "file:absent"
    if current == state.baseline:
        result = "intact"
    elif not live.exists() or state.matches_injected(current):
        restore_native_file(snapshot, live, state)
        result = "restored"
    else:
        _preserve(snapshot, "unresolved")
        return "skipped"
    io.clear_native_config_snapshot(snapshot)
    return result
