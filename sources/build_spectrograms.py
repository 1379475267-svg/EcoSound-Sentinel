"""Create a new MP3 portable build with three aligned spectrogram views."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil


APP = Path(__file__).resolve().parents[1]
ROOT = Path("D:/EcoSound-Releases")
BASE = ROOT / "EcoSoundSentinel-Windows-x64-20261021-slim-zh-mp3"
DEST = ROOT / "EcoSoundSentinel-Windows-x64-20261022-slim-zh-mp3-spectrograms"
APP_FILES = (
    "app.py",
    "pipeline.py",
    "pcen_view.py",
    "birdnet_view.py",
    "spectra_view.py",
    "names_zh.py",
    "ui_zh.py",
)


def ignore(directory: str, names: list[str]) -> set[str]:
    ignored = {name for name in names if name == "__pycache__" or name.endswith((".pyc", ".pyo"))}
    current = Path(directory)
    if current == BASE / "app":
        ignored.add("runs")
    if current == BASE:
        ignored.update({"file-manifest.json", "runtime.log", "startup-error.txt",
                        "smoke-result.txt", "check-result.txt"})
    return ignored


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main() -> None:
    if not BASE.is_dir():
        raise FileNotFoundError(f"找不到已发布的 MP3 基础包：{BASE}")
    if DEST.exists():
        raise FileExistsError(f"新版本目录已存在，未覆盖：{DEST}")
    for name in APP_FILES:
        if not (APP / name).is_file():
            raise FileNotFoundError(f"缺少工作台文件：{APP / name}")

    bundle = BASE / "engines/BirdNET-Analyzer"
    required_runtime = (
        bundle / "BirdNET-Analyzer.exe",
        bundle / "_internal/tensorflow/lite/python/_pywrap_tensorflow_interpreter_wrapper.pyd",
        bundle / "_internal/birdnet_analyzer/checkpoints/V2.4/BirdNET_GLOBAL_6K_V2.4_Model_FP32.tflite",
    )
    missing = [path for path in required_runtime if not path.is_file()]
    if missing:
        raise FileNotFoundError("便携包缺少 BirdNET 频谱读取所需组件：" + ", ".join(map(str, missing)))

    print(f"复制基础包到新目录：{DEST}", flush=True)
    shutil.copytree(BASE, DEST, ignore=ignore)
    target_app = DEST / "app"
    for name in APP_FILES:
        shutil.copy2(APP / name, target_app / name)
    shutil.copy2(Path(__file__), DEST / "sources/build_spectrograms.py")
    shutil.copy2(APP / "README.md", DEST / "sources/INTEGRATION-README.md")

    settings_path = DEST / "settings.json"
    settings = json.loads(settings_path.read_text(encoding="utf-8"))
    settings["port"] = 8772
    settings_path.write_text(json.dumps(settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    usage_path = DEST / "使用说明.txt"
    usage = usage_path.read_text(encoding="utf-8-sig").replace("127.0.0.1:8771", "127.0.0.1:8772")
    usage += "\n频谱查看：结果页默认打开‘频谱对照’，包含 BirdBox PCEN、BirdNET 模型内部双梅尔频谱和原始 STFT；可在标签页单独查看。切换同一时间窗时三类图按秒对齐。\n"
    usage += "BirdNET 频谱从随包 V2.4 模型的中间特征重新计算，仅用于观察，不会改动模型预测或分析记录。\n"
    usage_path.write_text(usage, encoding="utf-8-sig")

    scope_path = DEST / "功能范围.txt"
    scope = scope_path.read_text(encoding="utf-8-sig")
    scope += "\n频谱视图：BirdBox 官方 PCEN 增强频谱、BirdNET V2.4 模型内部两路梅尔特征、原始音频 STFT；同一时间窗对齐显示。BirdNET 特征仅供解释，不参与预测。\n"
    scope_path.write_text(scope, encoding="utf-8-sig")

    (DEST / "版本说明.txt").write_text(
        "2026-10-22 频谱展示版，基于简体中文版 MP3 便携包。\n"
        "新增 BirdBox PCEN、BirdNET V2.4 内部频谱特征和原始音频 STFT 的对照与单独查看。\n"
        "BirdNET 频谱为使用随包模型重新取得的中间特征；不改变推理参数、模型输出或历史分析数据。\n"
        "支持 MP3 / WAV / FLAC / OGG；默认本机端口 8772。\n"
        "请保留整个文件夹，双击声境哨兵.exe；建议解压到英文路径。\n"
        "本版功能代码已并入发布目录；本版尚未运行验证，不沿用旧包验证结论。\n",
        encoding="utf-8-sig")
    (DEST / "验证结果.json").write_text(json.dumps({
        "status": "NOT_RUN",
        "based_on": BASE.name,
        "new_feature": "BirdBox PCEN, BirdNET V2.4 intermediate spectrograms, original STFT",
        "feature_validation": "not_run",
        "inference_changed": False,
        "audio_played": False,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (DEST / "测试范围.txt").write_text(
        "此版本从已完成 MP3 离线包复制，并替换工作台视图代码。\n"
        "新增 BirdNET 模型内部特征读取和三类频谱对照尚未在本版本启动或运行验证。\n"
        "原基础包的历史验证仅适用于其原有功能，不代表本次新增频谱功能已通过验证。\n"
        "本次构建没有运行声学识别、没有播放录音，也没有改写历史分析。\n",
        encoding="utf-8-sig")

    files = sorted(path for path in DEST.rglob("*") if path.is_file()
                   and "__pycache__" not in path.parts
                   and path.suffix.lower() not in (".pyc", ".pyo")
                   and path.name != "file-manifest.json")
    manifest = [dict(path=path.relative_to(DEST).as_posix(), bytes=path.stat().st_size,
                     sha256=digest(path)) for path in files]
    (DEST / "file-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"完成：{DEST}", flush=True)
    print(f"文件清单：{len(manifest)} 个文件", flush=True)


if __name__ == "__main__":
    main()
