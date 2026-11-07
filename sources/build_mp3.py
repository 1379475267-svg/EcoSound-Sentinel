"""Build a fresh MP3-enabled portable folder from the validated slim release."""
from pathlib import Path
import json
import shutil

APP = Path(__file__).resolve().parents[1]
ROOT = Path("D:/EcoSound-Releases")
BASE = ROOT / "EcoSoundSentinel-Windows-x64-20261021-slim-zh"
DEST = ROOT / "EcoSoundSentinel-Windows-x64-20261021-slim-zh-mp3"


def ignore(directory, names):
    ignored = {name for name in names if name == "__pycache__" or name.endswith((".pyc", ".pyo"))}
    if Path(directory) == BASE / "app":
        ignored.add("runs")
    if Path(directory) == BASE:
        ignored.update({"file-manifest.json", "验证结果.json", "测试范围.txt",
                        "runtime.log", "startup-error.txt", "smoke-result.txt", "check-result.txt"})
    return ignored


def main():
    if DEST.exists():
        raise RuntimeError("发布目录已存在，请核对后使用新的版本名。")
    shutil.copytree(BASE, DEST, ignore=ignore)
    for name in ("app.py", "pipeline.py", "test_pipeline.py"):
        shutil.copy2(APP / name, DEST / "app" / name)
    shutil.copy2(Path(__file__), DEST / "sources/build_mp3.py")
    shutil.copy2(APP / "README.md", DEST / "sources/INTEGRATION-README.md")
    settings = json.loads((DEST / "settings.json").read_text(encoding="utf-8"))
    settings["port"] = 8771
    (DEST / "settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    instructions = (DEST / "使用说明.txt").read_text(encoding="utf-8-sig")
    instructions = instructions.replace("WAV / FLAC / OGG", "MP3 / WAV / FLAC / OGG")
    instructions = instructions.replace("127.0.0.1:8768", "127.0.0.1:8771")
    (DEST / "使用说明.txt").write_text(instructions, encoding="utf-8-sig")
    (DEST / "版本说明.txt").write_text(
        "2026-10-21 MP3 支持版，基于精简简体中文版。\n"
        "上传 MP3 后自动解码为两个模型共用的 float32 WAV，保留采样率与声道，不调增益、不重采样。\n"
        "每次结果保留原始 original.mp3、分析用 input.wav、解码参数与各自 SHA-256。\n"
        "使用现有随包音频库，没有增加运行库或模型。\n"
        "分析和试听均不会自动播放声音；MP3 原有压缩损失无法恢复。\n"
        "需要保留整个文件夹，双击声境哨兵.exe；默认本机端口 8771。\n",
        encoding="utf-8-sig")
    scope = (DEST / "功能范围.txt").read_text(encoding="utf-8-sig")
    scope += "\n支持 MP3 / WAV / FLAC / OGG，最长 10 分钟、最大 200 MB；MP3 导入后自动解码。\n"
    (DEST / "功能范围.txt").write_text(scope, encoding="utf-8-sig")
    (DEST / "验证结果.json").write_text(json.dumps({"status": "PENDING"}), encoding="utf-8")
    print(str(DEST), flush=True)


if __name__ == "__main__":
    main()
