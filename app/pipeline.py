"""Isolated, full-audio BirdBox/BirdNET orchestration. No production-store access."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import time
import uuid

HERE = Path(__file__).resolve().parent
RUNS = Path(os.environ.get("ECOSOUND_RUNS_DIR", str(HERE / "runs")))
BOX = Path(os.environ.get("ECOSOUND_BIRDBOX", str(Path.home() / "Downloads/BirdBox")))
NET = Path(os.environ.get("ECOSOUND_BIRDNET", r"C:\Program Files (x86)\BirdNET-Analyzer\BirdNET-Analyzer.exe"))
SUPPORTED_AUDIO_EXTENSIONS = (".wav", ".flac", ".ogg", ".mp3")


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def save(path, value):
    path = Path(path)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    temp.replace(path)


def number(value):
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("结果包含非有限数值")
    return value


def event(engine, index, start, end, score, label, duration, **extra):
    start, end, score = map(number, (start, end, score))
    # BirdNET may pad the final window; retain raw boundaries and clip display bounds.
    if start < 0 or end <= start or start >= duration or not 0 <= score <= 1:
        raise ValueError(f"{engine} 第 {index} 行的时间或分数非法")
    return dict(id=f"{engine}-{index:05d}", engine=engine, start=start,
                end=min(end, duration), raw_end=end, score=score, label=label, **extra)


def read_box(path, duration, audio):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if "audio_file" in raw and Path(raw["audio_file"]).resolve() != Path(audio).resolve():
        raise ValueError("BirdBox 音频来源不匹配")
    result = []
    for i, d in enumerate(raw["detections"]):
        if d.get("filename", Path(audio).name) != Path(audio).name:
            raise ValueError("BirdBox 事件来源不匹配")
        low, high = number(d["freq_low_hz"]), number(d["freq_high_hz"])
        if not 0 <= low < high:
            raise ValueError("BirdBox 频段非法")
        result.append(event("birdbox", i, d["time_start"], d["time_end"],
                            d.get("avg_confidence", d.get("confidence")), d["species"], duration,
                            low_hz=low, high_hz=high))
    return result


def read_net(path, duration, audio):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"Start (s)", "End (s)", "Scientific name", "Common name", "Confidence", "File"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("BirdNET CSV 字段不完整")
        rows = []
        for i, d in enumerate(reader):
            if Path(d["File"]).name != Path(audio).name:
                raise ValueError("BirdNET 音频来源不匹配")
            rows.append(event("birdnet", i, d["Start (s)"], d["End (s)"], d["Confidence"],
                              d["Scientific name"], duration, common_name=d["Common name"]))
        return rows


def align(boxes, nets):
    """Many-to-many positive time overlap; touching boundaries are not matches."""
    links = []
    matched = set()
    for b in boxes:
        for n in nets:
            overlap = min(b["end"], n["end"]) - max(b["start"], n["start"])
            if overlap > 0:
                links.append(dict(birdbox_id=b["id"], birdnet_id=n["id"],
                                  overlap_seconds=overlap,
                                  box_coverage=overlap / (b["end"] - b["start"])))
                matched.update((b["id"], n["id"]))
    events = [dict(e, relation="time_overlap" if e["id"] in matched else "single_engine")
              for e in boxes + nets]
    return dict(events=events, links=links,
                note="时间重叠仅为候选关联；不证明同一声源、鸟类范围、物种正确或模型一致。两侧分数不融合。")


def execute(command, cwd, log):
    started = time.perf_counter()
    with log.open("wb") as f:
        result = subprocess.run(command, cwd=cwd, stdout=f, stderr=subprocess.STDOUT,
                                timeout=1800, shell=False,
                                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    if result.returncode:
        raise RuntimeError(f"退出码 {result.returncode}，详见 {log.name}")
    return time.perf_counter() - started


def inspect_audio(source):
    import soundfile as sf
    source = Path(source)
    if source.suffix.lower() not in SUPPORTED_AUDIO_EXTENSIONS:
        raise ValueError("支持 MP3、WAV、FLAC、OGG 音频")
    if source.stat().st_size > 200 * 1024**2:
        raise ValueError("文件超过 200 MB")
    try:
        info = sf.info(source)
    except (sf.LibsndfileError, RuntimeError) as exc:
        raise ValueError("无法读取音频，请检查文件是否损坏或内容与扩展名是否一致。") from exc
    if source.suffix.lower() == ".mp3" and info.format != "MP3":
        raise ValueError("文件扩展名为 MP3，但内容不是有效的 MP3 音频。")
    if not math.isfinite(info.duration) or not 0 < info.duration <= 600:
        raise ValueError("支持 10 分钟以内的录音")
    return info


def prepare_audio(source, dest):
    """Keep source bytes; decode MP3 once to shared float32 WAV, without resampling."""
    import numpy as np
    import soundfile as sf
    source, dest = Path(source), Path(dest)
    is_mp3 = source.suffix.lower() == ".mp3"
    original = dest / ("original.mp3" if is_mp3 else "input" + source.suffix.lower())
    source_hash = sha(source)
    shutil.copyfile(source, original)
    if sha(original) != source_hash:
        raise ValueError("复制期间源音频发生变化，请重新导入。")
    info = inspect_audio(original)
    provenance = dict(source_audio=original.name, source_sha256=source_hash,
                      preprocessing=dict(operation="byte_copy"))
    if not is_mp3:
        return original, info, provenance
    audio = dest / "input.wav"
    frames = 0
    try:
        with sf.SoundFile(original) as reader, sf.SoundFile(
                audio, "w", samplerate=reader.samplerate, channels=reader.channels,
                format="WAV", subtype="FLOAT") as writer:
            for block in reader.blocks(blocksize=65536, dtype="float32", always_2d=True):
                frames += len(block)
                if frames > reader.samplerate * 600:
                    raise ValueError("MP3 实际解码时长超过 10 分钟")
                if not np.isfinite(block).all():
                    raise ValueError("MP3 解码包含异常数值，请检查录音。")
                writer.write(block)
    except (sf.LibsndfileError, RuntimeError) as exc:
        raise ValueError("MP3 解码失败，请检查文件是否完整。") from exc
    if not frames:
        raise ValueError("MP3 解码后没有可分析的音频。")
    provenance["preprocessing"] = dict(
        operation="mp3_decode_to_wav_float32", decoder="soundfile/libsndfile",
        soundfile_version=sf.__version__, libsndfile_version=sf.__libsndfile_version__,
        source_format=info.format, source_sample_rate=info.samplerate,
        source_channels=info.channels, decoded_frames=frames,
        resampled=False, gain_applied=False, channels_changed=False)
    return audio, sf.info(audio), provenance


def run(source, box_conf=.2, net_conf=.1, progress=lambda message: None):
    source = Path(source).resolve()
    inspect_audio(source)
    if not all(math.isfinite(x) and 0 <= x <= 1 for x in (box_conf, net_conf)):
        raise ValueError("阈值须在 0 到 1 之间")
    python = Path(os.environ.get("ECOSOUND_ENGINE_PYTHON", str(BOX / ".venv/Scripts/python.exe")))
    model = BOX / "models/Just-Bird.pt"
    script = BOX / "src/inference/detect_birds.py"
    checkpoints = NET.parent / "_internal/birdnet_analyzer/checkpoints/V2.4"
    artifacts = [python, model, script, NET,
                 checkpoints / "BirdNET_GLOBAL_6K_V2.4_Model_FP32.tflite",
                 checkpoints / "BirdNET_GLOBAL_6K_V2.4_Labels.txt"]
    for p in artifacts:
        if not p.is_file():
            raise FileNotFoundError(f"缺少组件：{p}")
    dest = RUNS / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
    dest.mkdir(parents=True, exist_ok=False)
    if source.suffix.lower() == ".mp3":
        progress("正在读取 MP3…")
    audio, info, provenance = prepare_audio(source, dest)
    manifest = dict(status="running", run_id=dest.name, original_filename=source.name,
                    created_utc=datetime.now(timezone.utc).isoformat(), duration=info.duration,
                    sample_rate=info.samplerate, channels=info.channels, audio=audio.name,
                    input_sha256=sha(audio), **provenance,
                    artifacts={str(p): sha(p) for p in artifacts},
                    adapter_sha256=sha(__file__), playback_automatic=False,
                    parameters=dict(birdbox_conf=box_conf, birdnet_conf=net_conf,
                                    birdnet_overlap=0, birdnet_merge_consecutive=1,
                                    alignment="positive_time_overlap_v1"), engines={})
    save(dest / "manifest.json", manifest)
    commands = {
        "birdbox": [str(python), str(script), "--audio", str(audio), "--model", str(model),
                    "--species-mapping", "Just-Bird", "--conf", str(box_conf),
                    "--output-path", str(dest / "birdbox"),
                    "--output-format", "json-with-algorithm-metadata", "simplified-csv",
                    "--num-workers", "1"],
        "birdnet": [str(NET), str(audio), "-o", str(dest / "birdnet"), "--rtype", "csv",
                    "--min_conf", str(net_conf), "--overlap", "0", "--merge_consecutive", "1",
                    "--lat", "-1", "--lon", "-1", "-t", "2", "-b", "1"]}
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            pending = {}
            for engine, command in commands.items():
                (dest / engine).mkdir()
                manifest["engines"][engine] = dict(command=command, status="running")
                pending[pool.submit(execute, command, BOX if engine == "birdbox" else dest / engine,
                                    dest / engine / "runtime.log")] = engine
            save(dest / "manifest.json", manifest)
            for future in as_completed(pending):
                engine = pending[future]
                try:
                    seconds = future.result()
                    manifest["engines"][engine].update(status="completed", seconds=seconds)
                    progress(f"{engine} 分析完成，耗时 {seconds:.1f} 秒")
                except Exception as exc:
                    manifest["engines"][engine].update(status="failed", error=str(exc))
                    progress(f"{engine} 分析失败，日志已保存")
                save(dest / "manifest.json", manifest)
        if any(e["status"] != "completed" for e in manifest["engines"].values()):
            raise RuntimeError(f"分析未全部完成，请查看 {dest / 'manifest.json'}")
        if sha(audio) != manifest["input_sha256"]:
            raise ValueError("分析期间输入文件发生变化")
        if sha(dest / manifest["source_audio"]) != manifest["source_sha256"]:
            raise ValueError("分析期间原始音频发生变化")
        box_path = dest / "birdbox/with_algorithm_metadata.json"
        net_paths = list((dest / "birdnet").rglob("*.BirdNET.results.csv"))
        if len(net_paths) != 1:
            raise ValueError("BirdNET 结果数量异常")
        boxes = read_box(box_path, info.duration, audio)
        nets = read_net(net_paths[0], info.duration, audio)
        merged = align(boxes, nets)
        save(dest / "aligned.json", merged)
        with (dest / "events.csv").open("w", encoding="utf-8-sig", newline="") as f:
            fields = ["id", "engine", "start", "end", "raw_end", "score", "label",
                      "common_name", "low_hz", "high_hz", "relation"]
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(merged["events"])
        manifest.update(status="completed", birdbox_count=len(boxes), birdnet_count=len(nets),
                        overlap_links=len(merged["links"]))
    except Exception as exc:
        manifest.update(status="failed", error=str(exc))
        raise
    finally:
        manifest["output_sha256"] = {str(p.relative_to(dest)): sha(p) for p in dest.rglob("*")
                                     if p.is_file() and p.name not in ("manifest.json", "manifest.tmp")}
        save(dest / "manifest.json", manifest)
    return dest


def verify(dest):
    manifest = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
    for name, digest in manifest["output_sha256"].items():
        path = (dest / name).resolve()
        if not path.is_relative_to(dest.resolve()) or not path.is_file() or sha(path) != digest:
            raise ValueError(f"证据文件校验失败：{name}")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("audio", type=Path)
    args = parser.parse_args()
    print(run(args.audio, progress=print))
