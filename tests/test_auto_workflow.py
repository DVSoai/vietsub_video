"""Regression checks for optional automatic narration and splitting."""
import sys
import tempfile
import unittest
import subprocess
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QCoreApplication
from app.auto_page import AutoWorker

APP = QCoreApplication.instance() or QCoreApplication([])


class WorkflowTests(unittest.TestCase):
    def test_real_render_and_split(self):
        import imageio_ffmpeg
        from app.render import SubStyle, Cover, ExportOpts, Look
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "clip.mp4"
            subtitles = Path(folder) / "clip.vi.srt"
            subtitles.write_text("1\n00:00:00,000 --> 00:00:02,000\nXin chào\n", encoding="utf-8")
            subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi",
                            "-i", "color=c=blue:s=320x180:r=25", "-t", "2", "-c:v", "libx264",
                            str(video)], check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            worker = AutoWorker(str(video), None, folder, "", [], None, "",
                                {"style": SubStyle(), "cover": Cover(), "opts": ExportOpts(), "look": Look()},
                                {"parts": 2})
            worker._subs = Mock()
            worker._translate = Mock(return_value=str(subtitles))
            results = []
            worker.done.connect(lambda data, error: results.append((data, error)))
            worker.run()
            self.assertEqual(results[0][1], "")
            self.assertTrue(Path(results[0][0]["out"]).is_file())
            self.assertEqual(len(list(Path(results[0][0]["parts"]).glob("part_*.mp4"))), 2)

    def worker(self, export, options):
        worker = AutoWorker("input", None, ".", "", [], None, "", export, options)
        worker._download = Mock(return_value="video.mp4")
        worker._subs = Mock()
        worker._translate = Mock(return_value="video.vi.srt")
        worker._dub = Mock()
        worker._export = Mock()
        worker._split_video = Mock()
        return worker

    def test_full_pipeline_order(self):
        worker = self.worker({}, {"dub": True, "parts": 4})
        order = Mock()
        for name in ("_download", "_subs", "_translate", "_dub", "_export", "_split_video"):
            order.attach_mock(getattr(worker, name), name)
        worker.run()
        self.assertEqual([c[0] for c in order.mock_calls],
                         ["_download", "_subs", "_translate", "_dub", "_export", "_split_video"])

    def test_subtitles_only_skips_video_operations(self):
        worker = self.worker(None, {"dub": True, "parts": 4})
        worker.run()
        worker._dub.assert_not_called()
        worker._export.assert_not_called()
        worker._split_video.assert_not_called()

    def test_voice_failure_stops_export(self):
        worker = self.worker({}, {"dub": True, "parts": 4})
        worker._dub.side_effect = RuntimeError("missing voice engine")
        result = []
        worker.done.connect(lambda data, error: result.append(error))
        worker.run()
        self.assertEqual(result, ["missing voice engine"])
        worker._export.assert_not_called()

    def test_local_input_bypasses_downloader(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "input.mp4"
            video.write_bytes(b"fixture")
            worker = AutoWorker(str(video), None, folder, "", [], None, "", None)
            result = {}
            self.assertEqual(worker._download(result), str(video.resolve()))
            self.assertEqual(result["video"], str(video.resolve()))


if __name__ == "__main__":
    unittest.main()
