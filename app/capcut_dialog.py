"""Hộp thoại “Gói CapCut” ở tab Xuất video: chọn tốc độ, có xuất video đã che / nhạc nền / giọng đọc hay không."""
from __future__ import annotations

import threading

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLabel, QSpinBox, QVBoxLayout,
)


class PackThread(QThread):
    progress = Signal(float, str)
    log = Signal(str)
    done = Signal(dict, str)          # kết quả, lỗi ("" | "stopped" | thông báo)

    def __init__(self, video: str, sub: str, out_dir: str, ex_cfg: dict, opts: dict):
        super().__init__()
        self.video, self.sub, self.out_dir, self.ex_cfg, self.opts = video, sub, out_dir, ex_cfg, opts
        self.stop_event = threading.Event()

    def stop(self):
        self.stop_event.set()

    def run(self):
        from .capcut_pack import MissingDeps, PackStopped, build_pack
        try:
            r = build_pack(self.video, self.sub, self.out_dir, ex_cfg=self.ex_cfg, log=self.log.emit,
                           progress=lambda p, info="": self.progress.emit(float(p), info), stop=self.stop_event,
                           **self.opts)
            self.done.emit(r, "")
        except PackStopped:
            self.done.emit({}, "stopped")
        except (MissingDeps, ValueError) as e:
            self.done.emit({}, str(e))
        except Exception as e:  # noqa: BLE001
            self.done.emit({}, f"{type(e).__name__}: {e}")


class PackDialog(QDialog):
    """Trả về các tuỳ chọn cho build_pack qua .options() sau khi bấm Tạo gói."""

    def __init__(self, parent=None, saved: dict | None = None):
        super().__init__(parent)
        s = saved or {}
        self.setWindowTitle("Gói CapCut")
        self.setMinimumWidth(460)
        v = QVBoxLayout(self)
        intro = QLabel("Tạo thư mục để kéo vào CapCut rồi xuất ở đó: phụ đề Việt, video đã che chữ gốc + logo "
                       "(chưa in phụ đề), nhạc nền, giọng đọc. Mọi file bắt đầu từ giây 0.")
        intro.setWordWrap(True); intro.setObjectName("hint")
        v.addWidget(intro)
        f = QFormLayout(); f.setSpacing(10)
        self.sp_speed = QDoubleSpinBox(); self.sp_speed.setRange(0.5, 2.0); self.sp_speed.setSingleStep(0.05)
        self.sp_speed.setDecimals(2); self.sp_speed.setValue(float(s.get("speed", 1.0)))
        self.sp_speed.setToolTip("Như chỉnh Tốc độ trong CapCut (vd 0.8). Phụ đề, giọng đọc, nhạc nền tự giãn theo.")
        f.addRow("Tốc độ video", self.sp_speed)
        self.chk_video = QCheckBox("Xuất video đã che phụ đề gốc + logo (theo tab này)")
        self.chk_video.setChecked(bool(s.get("make_video", True)))
        f.addRow("", self.chk_video)
        self.chk_bgm = QCheckBox("Nhạc nền bỏ giọng gốc (nhac_nen.wav)")
        self.chk_bgm.setChecked(bool(s.get("bgm", False)))
        self.chk_bgm.setToolTip("Cần phần tách giọng (cai_long_tieng_*.bat). Đã tách ở tab Lồng tiếng thì dùng lại.")
        f.addRow("", self.chk_bgm)
        self.cb_voice = QComboBox()
        self.cb_voice.addItem("Dùng giọng CapCut Pro (Text to speech trong CapCut)", None)
        self.cb_voice.addItem("Tạo sẵn giọng VieNeu (giong_viet.wav)", "")
        self.cb_voice.setCurrentIndex(1 if s.get("voice") == "" else 0)
        f.addRow("Giọng đọc", self.cb_voice)
        self.sp_vspeed = QSpinBox(); self.sp_vspeed.setRange(50, 200); self.sp_vspeed.setSuffix(" %")
        self.sp_vspeed.setValue(int(round(float(s.get("voice_speed", 1.0)) * 100)))
        self.sp_vspeed.setToolTip("Như Tốc độ của tool trong video hướng dẫn (vd 120% khi video giảm còn 0.8)")
        f.addRow("Tốc độ giọng VieNeu", self.sp_vspeed)
        v.addLayout(f)
        self.cb_voice.currentIndexChanged.connect(lambda _: self.sp_vspeed.setEnabled(self.cb_voice.currentData() is not None))
        self.sp_vspeed.setEnabled(self.cb_voice.currentData() is not None)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Tạo gói")
        bb.button(QDialogButtonBox.Cancel).setText("Huỷ")
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def options(self) -> dict:
        return {"speed": round(self.sp_speed.value(), 2), "make_video": self.chk_video.isChecked(),
                "bgm": self.chk_bgm.isChecked(), "voice": self.cb_voice.currentData(),
                "voice_speed": self.sp_vspeed.value() / 100}
