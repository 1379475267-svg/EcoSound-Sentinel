"""Recompute actual V2.4 intermediate tensors with the bundled native interpreter."""
import importlib.util
import os
from pathlib import Path
import threading

import numpy as np

from pipeline import NET, sha

SAMPLE_RATE = 48000
WINDOW_SAMPLES = 3 * SAMPLE_RATE


def model_path():
    return NET.parent / "_internal/birdnet_analyzer/checkpoints/V2.4/BirdNET_GLOBAL_6K_V2.4_Model_FP32.tflite"


def load_signal(path):
    import librosa
    # Audited against the bundled Analyzer EXE, rather than current upstream defaults.
    return librosa.load(path, sr=SAMPLE_RATE, mono=True, res_type="kaiser_fast")[0]


def window_starts(sample_count):
    if sample_count <= 0:
        return []
    last = int((sample_count - 1) / WINDOW_SAMPLES) * WINDOW_SAMPLES
    if last > 0 and sample_count - last < SAMPLE_RATE:
        last -= WINDOW_SAMPLES
    return list(range(0, last + 1, WINDOW_SAMPLES))


def windows_for_view(signal, start, end):
    result = []
    for offset in window_starts(len(signal)):
        seconds = offset / SAMPLE_RATE
        if seconds < end and seconds + 3 > start:
            chunk = signal[offset:offset + WINDOW_SAMPLES]
            padded = len(chunk) < WINDOW_SAMPLES
            chunk = np.pad(chunk, (0, WINDOW_SAMPLES - len(chunk)))
            result.append((seconds, np.ascontiguousarray(chunk, dtype=np.float32), padded))
    return result


class ModelSpectrogramReader:
    """Read named frontend outputs; the original TFLite model is never modified."""
    def __init__(self):
        self.model = model_path()
        self.model_sha256 = sha(self.model)
        internal = NET.parent / "_internal"
        self._dll_dirs = [os.add_dll_directory(str(p)) for p in
                          (internal, internal / "tensorflow", internal / "tensorflow/lite/python",
                           internal / "tensorflow/python")]
        wrapper = internal / "tensorflow/lite/python/_pywrap_tensorflow_interpreter_wrapper.pyd"
        spec = importlib.util.spec_from_file_location("_pywrap_tensorflow_interpreter_wrapper", wrapper)
        self._module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self._module)
        self.wrapper_sha256 = sha(wrapper)
        # Disable delegates and preserve intermediate tensors, only for visualization.
        self._interpreter = self._module.CreateWrapperFromFile(
            str(self.model), 3, [], [], True, True, 2, False)
        it = self._interpreter
        self._input = int(it.InputIndices()[0])
        it.ResizeInputTensor(self._input, np.array([1, WINDOW_SAMPLES], dtype=np.int32), False)
        it.AllocateTensors()
        self._names = {it.TensorName(i, 0): i for i in range(it.NumTensors(0))}
        self._branches = []
        for branch in ("MEL_SPEC1", "MEL_SPEC2"):
            ids = {key: self._find(f"/{branch}/{suffix}") for key, suffix in
                   (("values", "ExpandDims"), ("frame_starts", "stft/frame/Reshape_2"),
                    ("groups", "stft/frame/Reshape_1"), ("frames", "stft/mul"))}
            node = next(n for n in range(it.NumNodes())
                        if it.NodeName(n) == "FULLY_CONNECTED" and
                        f"/{branch}/Tensordot/MatMul" in it.TensorName(int(it.NodeOutputs(n)[0]), 0))
            weights = it.GetTensor(int(it.NodeInputs(node)[1]), 0)
            bins = np.linspace(0, SAMPLE_RATE / 2, weights.shape[1])
            centers = (weights * bins).sum(axis=1) / weights.sum(axis=1)
            self._branches.append((branch, ids, centers))
        self._lock = threading.Lock()

    def _find(self, suffix):
        matches = [i for name, i in self._names.items() if name.endswith(suffix)]
        if len(matches) != 1:
            raise ValueError("当前模型不包含可核对的 BirdNET V2.4 频谱节点。")
        return matches[0]

    def extract(self, signal):
        signal = np.asarray(signal, dtype=np.float32)
        if signal.shape != (WINDOW_SAMPLES,) or not np.isfinite(signal).all():
            raise ValueError("BirdNET 频谱输入必须是有效的 3 秒单声道音频。")
        with self._lock:
            it = self._interpreter
            it.SetTensor(self._input, signal[None, :])
            it.Invoke()
            branches = []
            for branch, ids, centers in self._branches:
                values = it.GetTensor(ids["values"], 0)[0, :, :, 0].copy()
                if values.shape != (96, 511) or not np.isfinite(values).all():
                    raise ValueError("BirdNET 频谱输出形状或数值异常。")
                groups = int(it.TensorSize(ids["groups"], 0)[-1])
                starts = it.GetTensor(ids["frame_starts"], 0).ravel() * groups
                frame_length = int(it.TensorSize(ids["frames"], 0)[-1])
                times = (starts + frame_length / 2) / SAMPLE_RATE
                branches.append(dict(name=branch, values=values, centers_hz=centers.copy(),
                                     times=times, frame_length=frame_length,
                                     hop_samples=int(starts[1] - starts[0]),
                                     tensor_name=it.TensorName(ids["values"], 0)))
            return dict(branches=branches, raw_output=it.GetTensor(int(it.OutputIndices()[0]), 0).copy(),
                        model_sha256=self.model_sha256, wrapper_sha256=self.wrapper_sha256,
                        source="native_v2_4_intermediate_tensors_recomputed",
                        frontend=dict(sample_rate=SAMPLE_RATE, mono=True, resample_type="kaiser_fast",
                                      window_seconds=3, minimum_tail_seconds=1, padding="zeros"))


def features_for_view(reader, signal, start, end):
    windows = []
    for seconds, chunk, padded in windows_for_view(signal, start, end):
        result = reader.extract(chunk)
        result.update(start=seconds, end=seconds + 3, padded=padded)
        windows.append(result)
    return windows
