import csv
import json
from pathlib import Path
import tempfile
import unittest

from pipeline import align, event, read_box, read_net, sha, verify, save, inspect_audio, prepare_audio


class IntegrationTests(unittest.TestCase):
    def test_mp3_decoded_samples_preserved_and_original_kept(self):
        import numpy as np
        import soundfile as sf
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            source = root / "中文 双声道.MP3"
            samples = np.random.default_rng(42).normal(0, .05, (24000, 2)).astype("float32")
            sf.write(source, samples, 24000, format="MP3")
            original_hash = sha(source)
            dest = root / "run"
            dest.mkdir()
            audio, info, provenance = prepare_audio(source, dest)
            self.assertEqual((audio.name, info.samplerate, info.channels), ("input.wav", 24000, 2))
            expected, _ = sf.read(source, dtype="float32", always_2d=True)
            decoded, _ = sf.read(audio, dtype="float32", always_2d=True)
            # Separate MP3 decoder reads may differ by float32 rounding.
            np.testing.assert_allclose(decoded, expected, rtol=0, atol=np.finfo("float32").eps)
            self.assertEqual(sha(dest / "original.mp3"), original_hash)
            self.assertEqual(provenance["source_sha256"], original_hash)
            self.assertNotEqual(sha(audio), original_hash)
            self.assertEqual(provenance["preprocessing"]["decoded_frames"], len(expected))

    def test_corrupt_or_disguised_mp3_rejected(self):
        import numpy as np
        import soundfile as sf
        with tempfile.TemporaryDirectory() as t:
            source = Path(t) / "fake.mp3"
            source.write_bytes(b"not audio")
            with self.assertRaisesRegex(ValueError, "无法读取音频"):
                inspect_audio(source)
            sf.write(source, np.zeros(2400), 24000, format="WAV")
            with self.assertRaisesRegex(ValueError, "内容不是有效的 MP3"):
                inspect_audio(source)

    def test_wav_bytes_unchanged(self):
        import numpy as np
        import soundfile as sf
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            source = root / "source.wav"
            sf.write(source, np.zeros(2400), 24000)
            dest = root / "run"
            dest.mkdir()
            audio, info, provenance = prepare_audio(source, dest)
            self.assertEqual(sha(audio), sha(source))
            self.assertEqual(provenance["preprocessing"]["operation"], "byte_copy")

    def test_many_to_many_and_unmatched_preserved(self):
        boxes = [event("birdbox", i, a, b, .5, "bird", 10)
                 for i, (a, b) in enumerate([(1, 2), (2, 4), (8, 9)])]
        nets = [event("birdnet", i, a, b, .6, "species", 10)
                for i, (a, b) in enumerate([(0, 3), (3, 6), (6, 7)])]
        result = align(boxes, nets)
        self.assertEqual(len(result["links"]), 3)
        self.assertEqual(len(result["events"]), 6)
        self.assertEqual(sum(e["relation"] == "single_engine" for e in result["events"]), 2)

    def test_boundary_touch_is_not_overlap(self):
        self.assertEqual(align([event("birdbox", 0, 0, 1, .5, "bird", 4)],
                               [event("birdnet", 0, 1, 4, .5, "species", 4)])["links"], [])

    def test_empty_outputs_are_valid(self):
        self.assertEqual(align([], []), dict(events=[], links=[], note=align([], [])["note"]))

    def test_invalid_values_and_padded_tail(self):
        for a, b, c in [(0, 1, float("nan")), (-1, 1, .5), (1, 1, .5), (0, 1, 1.1), (0, float("inf"), .5)]:
            with self.assertRaises(ValueError):
                event("birdnet", 0, a, b, c, "species", 4)
        e = event("birdnet", 0, 3, 6, .5, "species", 4)
        self.assertEqual((e["end"], e["raw_end"]), (4, 6))

    def test_source_conflict_and_precision(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            audio = root / "input.wav"
            box = root / "box.json"
            save(box, dict(audio_file=str(audio), detections=[
                dict(time_start=.123456, time_end=.987654, confidence=.4, species="bird",
                     freq_low_hz=100, freq_high_hz=200)]))
            self.assertEqual(read_box(box, 3, audio)[0]["start"], .123456)
            with self.assertRaises(ValueError):
                read_box(box, 3, root / "other.wav")
            net = root / "net.csv"
            net.write_text("Start (s),End (s),Scientific name,Common name,Confidence,File\n0,3,A,B,0.2,other.wav\n",
                           encoding="utf-8")
            with self.assertRaises(ValueError):
                read_net(net, 3, audio)

    def test_tampered_output_detected(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            output = root / "events.csv"
            output.write_text("original", encoding="utf-8")
            save(root / "manifest.json", dict(output_sha256={"events.csv": sha(output)}))
            verify(root)
            output.write_text("changed", encoding="utf-8")
            with self.assertRaises(ValueError):
                verify(root)


if __name__ == "__main__":
    unittest.main()
