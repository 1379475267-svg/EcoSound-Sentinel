"""Time-aligned visualization; no inference result or historical evidence writes."""
import io

import numpy as np
import soundfile as sf
from matplotlib.figure import Figure

from pcen_view import draw_window

BG = "#10141e"


def style(ax, title, start, end, duration):
    ax.set_facecolor(BG)
    ax.set_title(title, loc="left", color="white", fontsize=11)
    ax.tick_params(colors="#c8cbd2", labelsize=9)
    ax.set_xlabel("时间（秒）", color="#c8cbd2")
    ax.set_ylabel("频率（赫兹）", color="#c8cbd2")
    ax.set_xlim(start, end)
    if duration < end:
        ax.axvspan(max(start, duration), end, color="gray", alpha=.35)


def draw_net_axes(axes, windows, start, end, duration):
    for channel, ax in enumerate(axes):
        for window in windows:
            branch = window["branches"][channel]
            times = branch["times"] + window["start"]
            step = branch["hop_samples"] / 48000
            values = branch["values"]
            ax.imshow(values, origin="upper", aspect="auto", cmap="magma",
                      extent=(times[0] - step / 2, times[-1] + step / 2, 0, len(values)))
            centers = branch["centers_hz"]
            ticks = [f for f in (50, 150, 500, 1000, 2000, 3000, 4000, 8000, 15000)
                     if centers[0] <= f <= centers[-1]]
            ax.set_yticks(np.interp(ticks, centers, np.arange(len(centers)) + .5), [str(f) for f in ticks])
            if start < window["start"] < end:
                ax.axvline(window["start"], color="white", alpha=.45, linewidth=.8, linestyle="--")
        style(ax, "BirdNET · 模型频谱分支 " + str(channel + 1), start, end, duration)
        if not windows:
            ax.text(.5, .5, "此区间没有 BirdNET 分析窗口", transform=ax.transAxes,
                    ha="center", color="white")


def draw_stft(ax, audio_path, start, end, duration):
    info = sf.info(audio_path)
    samples, sr = sf.read(audio_path, start=int(start * info.samplerate),
                          stop=min(info.frames, int(end * info.samplerate)),
                          dtype="float32", always_2d=True)
    mono = samples.mean(axis=1)
    if len(mono):
        if len(mono) < 1024:
            mono = np.pad(mono, (0, 1024 - len(mono)))
        ax.specgram(mono, NFFT=1024, Fs=sr, noverlap=768, cmap="magma",
                    xextent=(start, start + len(mono) / sr))
    ax.set_ylim(0, min(info.samplerate / 2, 15000))
    style(ax, "原始音频 · STFT 频谱", start, end, duration)


def comparison(png, clip, events, windows, audio_path, duration):
    start, end = clip["start_time"], clip["end_time"]
    fig = Figure(figsize=(12, 11), facecolor=BG)
    axes = fig.subplots(4, 1, sharex=True)
    draw_window(png, clip, events, duration, ax=axes[0])
    axes[0].set_title("BirdBox · PCEN 增强频谱与检测框", loc="left", color="white", fontsize=11)
    draw_net_axes(axes[1:3], windows, start, end, duration)
    draw_stft(axes[3], audio_path, start, end, duration)
    fig.tight_layout()
    return fig


def figure_png(fig):
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=150, facecolor=fig.get_facecolor())
    return buffer.getvalue()
