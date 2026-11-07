"""Display adapter using installed BirdBox preprocessing and image renderer."""
import io
from pathlib import Path
import sys
import tempfile
import ui_zh

import numpy as np
from PIL import Image
import soundfile as sf

from pipeline import BOX, sha


def source_fingerprint():
    paths = [BOX / 'src/config.py', BOX / 'src/inference/utils/pcen_inference.py',
             BOX / 'src/inference/utils/spectrogram_render.py']
    return tuple(sha(p) for p in paths)


def official_clips(audio_path):
    sys.path.insert(0, str(BOX / 'src'))
    from inference.utils.pcen_inference import compute_pcen_for_inference
    audio, sr = sf.read(audio_path, dtype='float32', always_2d=True)
    return compute_pcen_for_inference(audio.mean(axis=1), sr, verbose=False, num_workers=1)[0]


def official_png(pcen):
    sys.path.insert(0, str(BOX / 'src'))
    from inference.utils.spectrogram_render import render_spectrogram_image
    from inference.utils.pcen_inference import get_fft_and_pcen_settings
    settings = get_fft_and_pcen_settings()
    with tempfile.TemporaryDirectory(prefix='ecosound-pcen-view-') as t:
        path = Path(t) / 'input.png'
        render_spectrogram_image(pcen, str(path), settings['sr'], settings['hop_length'],
                                 'inferno', 0., 100.)
        return path.read_bytes()


def hz_to_mel(hz):
    return 2595. * np.log10(1. + np.asarray(hz) / 700.)


def draw_window(png, clip, events, duration, boxes=True, ax=None):
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle
    standalone = ax is None
    fig = Figure(figsize=(12, 5.2), facecolor='#10141e') if standalone else ax.figure
    ax = fig.subplots() if standalone else ax
    ax.set_facecolor('#10141e')
    start, end = clip['start_time'], clip['end_time']
    low, high = float(hz_to_mel(50)), float(hz_to_mel(15000))
    image = np.asarray(Image.open(io.BytesIO(png)).convert('RGB'))
    ax.imshow(image, origin='upper', extent=(start, end, low, high), aspect='auto')
    if boxes:
        for event in events:
            if event['engine'] != 'birdbox':
                continue
            left, right = max(start, event['start']), min(end, event['end'])
            if right <= left:
                continue
            bottom, top = map(float, hz_to_mel([event['low_hz'], event['high_hz']]))
            ax.add_patch(Rectangle((left, bottom), right-left, top-bottom,
                                   fill=False, edgecolor='#65ffc1', linewidth=2))
            ax.text(left, min(high, top + 35), f"{ui_zh.event_id(event)}  {event['score']:.3f}",
                    fontsize=9, color='#65ffc1', va='bottom',
                    bbox=dict(facecolor='#10141e', edgecolor='none', alpha=.8, pad=2))
    if duration < end:
        ax.axvspan(duration, end, color='gray', alpha=.5)
    ticks = [50, 500, 1000, 2000, 4000, 8000, 15000]
    ax.set_yticks(hz_to_mel(ticks), [str(x) for x in ticks])
    ax.set_xlim(start, end)
    ax.set_ylim(low, high)
    ax.set_xlabel('时间（秒）', color='white')
    ax.set_ylabel('频率（赫兹，梅尔刻度）', color='white')
    ax.tick_params(colors='white')
    if standalone:
        fig.tight_layout()
    return fig
