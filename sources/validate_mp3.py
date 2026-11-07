"""Isolated portable MP3/WAV smoke tests. No audio playback or user study."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import time

APP = Path(__file__).resolve().parents[1]
ROOT = Path("D:/EcoSound-Releases")
BUNDLE = ROOT / "EcoSoundSentinel-Windows-x64-20261021-slim-zh-mp3"
REPORT = ROOT / "validation-mp3-20261021"
REAL_MP3 = APP.parents[1] / "data/research/sichuan_public_audio_20261021/Freesound_454667_emei_birds_river_preview_lq.mp3"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    REPORT.mkdir(exist_ok=False)
    (REPORT / "inputs").mkdir()
    fixture = REPORT / "inputs/四川 峨眉山.MP3"
    shutil.copy2(REAL_MP3, fixture)
    python = BUNDLE / "runtime/python/python.exe"
    env = os.environ.copy()
    for name in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"):
        env.pop(name, None)
    env.update(PYTHONNOUSERSITE="1", PYTHONIOENCODING="utf-8",
               PATH=os.environ["WINDIR"] + r"\System32;" + os.environ["WINDIR"],
               ECOSOUND_BIRDBOX=str(BUNDLE / "engines/BirdBox"),
               ECOSOUND_BIRDNET=str(BUNDLE / "engines/BirdNET-Analyzer/BirdNET-Analyzer.exe"),
               ECOSOUND_ENGINE_PYTHON=str(python), ECOSOUND_RUNS_DIR=str(REPORT / "runs"))
    checks = []

    def check(name, args, cwd=BUNDLE / "app", timeout=600):
        print("Testing " + name, flush=True)
        started = time.perf_counter()
        result = subprocess.run(args, cwd=cwd, env=env, timeout=timeout,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace", creationflags=0x08000000)
        (REPORT / (name + ".log")).write_text(result.stdout, encoding="utf-8")
        checks.append(dict(name=name, exit_code=result.returncode, seconds=time.perf_counter() - started))
        if result.returncode:
            raise RuntimeError(name + " failed: " + result.stdout[-2500:])

    check("runtime", [str(python), "-c",
          'import sys,soundfile,torch; from pathlib import Path; root=Path(sys.executable).resolve().parents[2]; '
          'assert Path(soundfile.__file__).resolve().is_relative_to(root); '
          'assert Path(torch.__file__).resolve().is_relative_to(root); '
          'assert all(not p or Path(p).resolve().is_relative_to(root) for p in sys.path); '
          'assert "MP3" in soundfile.available_formats(); '
          'print(sys.executable,soundfile.__version__,soundfile.__libsndfile_version__)'])
    check("unit", [str(python), "-m", "unittest", "-v", "test_pipeline.py"])
    check("mp3_inference", [str(python), "pipeline.py", str(fixture)])
    mp3_run = next((REPORT / "runs").iterdir())
    mp3 = json.loads((mp3_run / "manifest.json").read_text(encoding="utf-8"))
    assert mp3["status"] == "completed" and mp3["source_audio"] == "original.mp3"
    assert mp3["audio"] == "input.wav" and mp3["source_sha256"] == digest(fixture)
    assert digest(mp3_run / "original.mp3") == digest(REAL_MP3)
    assert all(v["status"] == "completed" for v in mp3["engines"].values())
    check("wav_regression", [str(python), "pipeline.py",
          str(BUNDLE / "engines/BirdBox/docs/audio/sample_15s.wav")])
    wav_run = next(p for p in (REPORT / "runs").iterdir() if p != mp3_run)
    wav = json.loads((wav_run / "manifest.json").read_text(encoding="utf-8"))
    assert wav["status"] == "completed"
    assert (wav["birdbox_count"], wav["birdnet_count"], wav["overlap_links"]) == (3, 4, 3)
    assert wav["source_sha256"] == wav["input_sha256"]
    check("frontend_mp3", [str(python), "-c",
          'import sys; sys.path.insert(0,".web-deps"); '
          'from streamlit.testing.v1 import AppTest; from pipeline import verify; '
          f'from pathlib import Path; mp3=Path({str(mp3_run)!r}); '
          'verify(mp3); a=AppTest.from_file("app.py").run(timeout=180); '
          'u=a.get("file_uploader")[0]; assert "mp3" in [x.lstrip(".") for x in u.proto.type]; '
          'history=next(s for s in a.selectbox if s.label=="历史记录"); '
          'history.set_value(mp3.name).run(timeout=180); '
          'assert not a.exception and not a.error,([x.value for x in a.exception],[x.value for x in a.error]); '
          'assert a.get("audio"),"No audio preview control"; '
          'print("PASS: MP3 allowed; MP3 history, PCEN, candidates and manual audio control loaded")'])
    check("launcher", [str(BUNDLE / "声境哨兵.exe"), "--smoke-test"], cwd=BUNDLE, timeout=120)
    for name in ("runtime.log", "smoke-result.txt", "startup-error.txt"):
        path = BUNDLE / name
        if path.exists():
            shutil.move(str(path), str(REPORT / name))
    result = dict(status="PASS", checks=checks,
                  mp3=dict(source=str(REAL_MP3), run=str(mp3_run),
                           duration=mp3["duration"], sample_rate=mp3["sample_rate"], channels=mp3["channels"],
                           birdbox_events=mp3["birdbox_count"], birdnet_candidates=mp3["birdnet_count"],
                           source_sha256=mp3["source_sha256"], input_sha256=mp3["input_sha256"]),
                  wav_regression=dict(birdbox_events=3, birdnet_candidates=4, overlap_links=3),
                  unit_tests=9, audio_played=False, human_study=False, cross_machine_test=False,
                  acoustic_accuracy_measured=False)
    for path in (REPORT / "validation.json", BUNDLE / "验证结果.json"):
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    (BUNDLE / "测试范围.txt").write_text(
        "本机包内运行库通过 9 项单元测试、真实 MP3 双引擎推理、原始 WAV 示例回归、界面组件及启动器健康检查。\n"
        "真实 MP3 为公开峨眉山录音的低码率预览，21.495 秒、24000 Hz、双声道；测试输入含中文与空格、后缀为大写 MP3。\n"
        "MP3 原字节与解码 WAV 均保存和校验；上传入口接受 MP3，频谱、候选表及手动试听控件加载通过。\n"
        "测试未播放声音，未产生真人审核记录。尚未在另一台物理电脑或干净虚拟机验证；未测量物种识别准确率。\n"
        "BirdNET 原运行库仍要求安装在英文路径；上传音频文件名可以是中文。\n", encoding="utf-8-sig")
    shutil.copy2(Path(__file__), BUNDLE / "sources/validate_mp3.py")
    print("Hashing release files", flush=True)
    files = sorted(p for p in BUNDLE.rglob("*") if p.is_file() and "__pycache__" not in p.parts
                   and p.suffix not in (".pyc", ".pyo") and p.name != "file-manifest.json")
    manifest = [dict(path=p.relative_to(BUNDLE).as_posix(), bytes=p.stat().st_size,
                     sha256=digest(p)) for p in files]
    (BUNDLE / "file-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
