"""Local-only dual-engine integration preview; no automatic audio playback."""
import io
import json
from pathlib import Path
from urllib.parse import unquote
import tempfile
import zipfile

from ui_zh import event_id, history_label
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import soundfile as sf
import streamlit as st

from pipeline import BOX, RUNS, HERE, SUPPORTED_AUDIO_EXTENSIONS, run, verify
from names_zh import load_names, display_name, display_row
from pcen_view import official_clips, official_png, draw_window, source_fingerprint
from birdnet_view import ModelSpectrogramReader, model_path, load_signal, features_for_view
from spectra_view import comparison, draw_net_axes, draw_stft, figure_png

st.set_page_config(page_title="声境哨兵 · 双引擎分析", page_icon="🐦", layout="wide")
st.markdown("""<style>
.block-container {padding-top: 2rem; padding-bottom: 2rem; max-width: 1250px;}
[data-testid="stMetric"] {padding: .4rem 0;}
[data-testid="stMetricValue"] {font-size: 1.65rem;}
[data-testid="stSidebar"] .block-container {padding-top: 1rem;}
</style>""", unsafe_allow_html=True)
st.title("声境哨兵")

with st.sidebar:
    st.subheader("新分析")
    box_conf = st.slider("鸟声检测阈值", .01, .99, .20, .01)
    net_conf = st.slider("物种候选阈值", .01, .99, .10, .01)


with st.sidebar:
    uploaded = st.file_uploader("上传录音", type=[ext[1:] for ext in SUPPORTED_AUDIO_EXTENSIONS])
    c1, c2 = st.columns(2)
    start_upload = c1.button("开始分析", disabled=uploaded is None, type="primary")
    start_demo = c2.button("示例")
if start_upload or start_demo:
    try:
        with st.status("分析中…", expanded=False) as status:
            if start_demo:
                dest = run(BOX / "docs/audio/sample_15s.wav", box_conf, net_conf, st.write)
            else:
                with tempfile.TemporaryDirectory(prefix="ecosound-upload-") as temp:
                    source = Path(temp) / Path(uploaded.name).name
                    source.write_bytes(uploaded.getbuffer())
                    dest = run(source, box_conf, net_conf, st.write)
            st.session_state["run_id"] = dest.name
            status.update(label="分析完成", state="complete")
    except Exception as exc:
        st.error(str(exc))

runs = sorted([p for p in RUNS.glob("*") if (p / "manifest.json").is_file()], reverse=True)
if not runs:
    st.stop()
names = [p.name for p in runs]
chosen = st.sidebar.selectbox("历史记录", names,
                      index=names.index(st.session_state.get("run_id")) if st.session_state.get("run_id") in names else 0,
                      format_func=lambda name: history_label(RUNS / name))
dest = RUNS / chosen
try:
    meta = verify(dest)
except Exception as exc:
    st.error(str(exc))
    st.stop()
if meta["status"] != "completed":
    st.error("此任务未完成。")
    st.caption("中文名采用 BirdNET 中文标签与本地名称表；无中文译名时显示英文。")
    st.write({"分析状态": "已完成" if meta["status"] == "completed" else "未完成", "时长/秒": meta["duration"], "采样率/赫兹": meta["sample_rate"], "声道数": meta["channels"], "鸟声检测阈值": meta["parameters"]["birdbox_conf"], "物种候选阈值": meta["parameters"]["birdnet_conf"]})
    st.download_button("下载原始分析清单", (dest / "manifest.json").read_bytes(), f"{chosen}-manifest.json", "application/json")
    st.stop()
data = json.loads((dest / "aligned.json").read_text(encoding="utf-8"))
events = data["events"]
chinese_names = load_names()
cols = st.columns(3)
cols[0].metric("鸟声片段", meta["birdbox_count"])
cols[1].metric("物种候选", meta["birdnet_count"])
cols[2].metric("时间关联", meta["overlap_links"])
st.caption(f"{unquote(meta['original_filename'])} · {meta['duration']:.1f} 秒")

st.subheader("鸟声频谱")

@st.cache_data(max_entries=2, show_spinner="正在生成增强频谱…")
def load_pcen(audio_path, input_hash, source_hashes):
    return official_clips(audio_path)


@st.cache_resource(show_spinner="正在准备 BirdNET 频谱…")
def net_reader(path, model_modified):
    return ModelSpectrogramReader()


@st.cache_data(max_entries=2, show_spinner=False)
def net_signal(audio_path, input_hash):
    return load_signal(audio_path)


@st.cache_data(max_entries=8, show_spinner=False)
def net_features(audio_path, input_hash, start, end, path, model_modified):
    return features_for_view(net_reader(path, model_modified), net_signal(audio_path, input_hash), start, end)

try:
    clips = load_pcen(str(dest / meta["audio"]), meta["input_sha256"], source_fingerprint())
    if not clips:
        st.warning("本段录音未生成可展示的 BirdBox 窗口。")
    else:
        box_events = [e for e in events if e["engine"] == "birdbox"]
        strongest = max(box_events, key=lambda e: e["score"], default=None)
        focus = (strongest["start"] + strongest["end"]) / 2 if strongest else 1.5
        default_window = min(range(len(clips)), key=lambda i: abs((clips[i]["start_time"] + clips[i]["end_time"]) / 2 - focus))
        window = st.selectbox("时间窗", range(len(clips)), index=default_window,
                              format_func=lambda i: f"第 {i+1}/{len(clips)} 窗 · {clips[i]['start_time']:.2f}–{clips[i]['end_time']:.2f} 秒",
                              key=f"pcen-window-{chosen}")
        clip = clips[window]
        png = official_png(clip["pcen"])
        audio_path = str(dest / meta["audio"])
        model = model_path()
        try:
            if meta["parameters"].get("birdnet_overlap", 0) != 0:
                raise ValueError("此历史任务的 BirdNET 重叠参数暂不支持频谱重算。")
            net_windows = net_features(audio_path, meta["input_sha256"], clip["start_time"],
                                       clip["end_time"], str(model), model.stat().st_mtime_ns)
            net_error = None
        except Exception as exc:
            net_windows, net_error = [], str(exc)
        compare_tab, overlay, net_tab, original_tab = st.tabs(["频谱对照", "BirdBox", "BirdNET", "原始频谱"])
        with compare_tab:
            if net_error:
                st.warning("BirdNET 频谱暂不可用：" + net_error)
            fig = comparison(png, clip, events, net_windows, audio_path, meta["duration"])
            st.pyplot(fig)
            st.download_button("下载频谱对照", figure_png(fig), f"{chosen}-spectra-{window+1}.png", "image/png")
            plt.close(fig)
        with overlay:
            pcen_fig = draw_window(png, clip, events, meta["duration"])
            st.pyplot(pcen_fig)
            plt.close(pcen_fig)
            with st.expander("PCEN 原图"):
                st.image(png, width=512)
            st.download_button("下载 BirdBox 频谱", png, f"{chosen}-pcen-{window+1}.png", "image/png")
        with net_tab:
            if net_error:
                st.warning(net_error)
            fig, axes = plt.subplots(2, 1, figsize=(12, 6), facecolor="#10141e", sharex=True)
            draw_net_axes(axes, net_windows, clip["start_time"], clip["end_time"], meta["duration"])
            fig.tight_layout()
            st.pyplot(fig)
            st.download_button("下载 BirdNET 频谱", figure_png(fig), f"{chosen}-birdnet-{window+1}.png", "image/png")
            plt.close(fig)
            st.caption("当前 V2.4 模型内部特征重算，保留原有 3 秒分析窗口；不改变识别结果。")
        with original_tab:
            fig, ax = plt.subplots(figsize=(12, 4), facecolor="#10141e")
            draw_stft(ax, audio_path, clip["start_time"], clip["end_time"], meta["duration"])
            fig.tight_layout()
            st.pyplot(fig)
            st.download_button("下载原始音频频谱", figure_png(fig), f"{chosen}-stft-{window+1}.png", "image/png")
            plt.close(fig)
except Exception as exc:
    st.error(f"增强频谱生成失败：{exc}")

with st.expander("时间轴"):
    fig, ax = plt.subplots(figsize=(13, 2.5))
    for e in events:
        y = 1 if e["engine"] == "birdbox" else 0
        ax.broken_barh([(e["start"], e["end"] - e["start"])], (y-.22, .44),
                       facecolors="#16a085" if y else "#5b6ee1", alpha=.65)
    ax.set_yticks([0, 1], ["物种候选", "鸟声检测"])
    ax.set_xlim(0, meta["duration"])
    ax.set_xlabel("时间（秒）")
    ax.grid(axis="x", alpha=.2)
    st.pyplot(fig)
    plt.close(fig)
    
st.subheader("识别结果")
if meta["birdnet_count"] == 0:
    st.caption("没有达到当前阈值的物种候选。")
filter_value = st.radio("候选范围", ["全部", "有时间关联", "仅单侧检出"], horizontal=True)
filtered = [e for e in events if filter_value == "全部" or
            (e["relation"] == "time_overlap") == (filter_value == "有时间关联")]
st.dataframe([display_row(e, chinese_names) for e in filtered], width="stretch", hide_index=True)
if filtered:
    selected = st.selectbox("检查候选", filtered,
                            format_func=lambda e: f"{event_id(e)} · {e['start']:.2f}–{e['end']:.2f}秒 · {display_name(e, chinese_names)}")
    linked_ids = {link["birdnet_id"] if selected["engine"] == "birdbox" else link["birdbox_id"]
                  for link in data["links"] if selected["id"] in (link["birdbox_id"], link["birdnet_id"])}
    with st.expander("关联候选"):
        st.dataframe([display_row(e, chinese_names) for e in events if e["id"] in linked_ids], width="stretch", hide_index=True)
    audio = dest / meta["audio"]
    lo = max(0, selected["start"] - 1)
    hi = min(meta["duration"], lo + 20, selected["end"] + 1)
    samples, sr = sf.read(audio, start=int(lo * meta["sample_rate"]),
                          stop=int(hi * meta["sample_rate"]), always_2d=True)
    mono = samples.mean(axis=1)
    st.caption(f"试听 · {lo:.2f}–{hi:.2f} 秒")
    st.audio(samples.T, sample_rate=sr)
    with st.expander("原始音频频谱 · STFT"):
        if len(mono) >= 1024:
            fig, ax = plt.subplots(figsize=(13, 3))
            ax.specgram(mono, Fs=sr, NFFT=1024, noverlap=768, xextent=(lo, hi), cmap="magma")
            for e in events:
                if e["engine"] == "birdbox" and e["start"] < hi and e["end"] > lo:
                    ax.add_patch(Rectangle((e["start"], e["low_hz"]), e["end"]-e["start"],
                                           e["high_hz"]-e["low_hz"], fill=False, edgecolor="#59ffc2", linewidth=1.4))
            ax.set_xlim(lo, hi)
            ax.set_ylim(0, min(sr/2, 16000))
            ax.set_xlabel("时间（秒）")
            ax.set_ylabel("频率（赫兹）")
            st.pyplot(fig)
            plt.close(fig)
    with st.form("review"):
        st.write("复核备注")
        reviewer = st.text_input("复核者")
        decision = st.selectbox("判断", ["尚不确定", "支持此候选", "不支持此候选"])
        note = st.text_area("备注")
        if st.form_submit_button("保存备注"):
            if not reviewer.strip() or not note.strip():
                st.error("请填写复核者和判断依据。")
            else:
                from datetime import datetime, timezone
                record = dict(at=datetime.now(timezone.utc).isoformat(), event_id=selected["id"],
                              run_id=chosen, reviewer=reviewer.strip(), decision=decision, note=note,
                              input_sha256=meta["input_sha256"], type="personal_note_not_ground_truth")
                with (dest / "review_notes.jsonl").open("a", encoding="utf-8") as f:
                    f.write(json.dumps(record, ensure_ascii=False) + "\n")
                st.success("已追加保存。")
    if (dest / "review_notes.jsonl").exists():
        with st.expander("查看本次分析的备注历史"):
            rows = [json.loads(line) for line in (dest / "review_notes.jsonl").read_text(encoding="utf-8").splitlines()]
            st.dataframe([{"时间": r["at"], "原始编号": r["event_id"], "复核者": r["reviewer"], "判断": r["decision"], "备注": r["note"]} for r in rows], hide_index=True)
with st.expander("分析说明与参数"):
    st.caption("BirdBox PCEN 由官方函数重新生成，绿框为合并事件。时间重叠仅表示候选关联；模型分数独立，物种结果待复核。备注不自动成为真实标签。")
    st.caption("中文名采用 BirdNET 中文标签与本地名称表；无中文译名时显示英文。")
    st.write({"分析状态": "已完成" if meta["status"] == "completed" else "未完成", "时长/秒": meta["duration"], "采样率/赫兹": meta["sample_rate"], "声道数": meta["channels"], "鸟声检测阈值": meta["parameters"]["birdbox_conf"], "物种候选阈值": meta["parameters"]["birdnet_conf"]})
    st.download_button("下载原始分析清单", (dest / "manifest.json").read_bytes(), f"{chosen}-manifest.json", "application/json")
st.download_button("下载候选 CSV", (dest / "events.csv").read_bytes(), f"{chosen}-events.csv", "text/csv")
if st.button("打包结果"):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for p in dest.rglob("*"):
            if p.is_file():
                z.write(p, p.relative_to(dest).as_posix())
    st.download_button("下载结果包", buffer.getvalue(), f"{chosen}.zip", "application/zip")
