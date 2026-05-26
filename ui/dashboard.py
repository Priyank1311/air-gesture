"""Main dashboard window for AirCursor Pro."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QAction, QCloseEvent, QIcon
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStatusBar,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from config.settings import Settings
from engine.utils import list_cameras
from engine.worker import VisionWorker
from ui.styles import APP_STYLESHEET
from ui.widgets import LabeledSlider, StatusIndicator, WebcamPreview

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

RESOLUTIONS = [
    ("640 x 480", 640, 480),
    ("800 x 600", 800, 600),
    ("1280 x 720", 1280, 720),
]


class Dashboard(QMainWindow):
    """Primary application window with controls, preview, and system tray."""

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings
        self.worker: VisionWorker | None = None
        self._tracking = False
        self._paused = False
        self._in_tray = False
        self._force_quit = False

        self.setWindowTitle("AirCursor Pro")
        self.setMinimumSize(1100, 720)
        self.setStyleSheet(APP_STYLESHEET)

        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        icon_file = root / "assets" / "icon.png"
        if icon_file.exists():
            self.setWindowIcon(QIcon(str(icon_file)))

        self._build_ui()
        self._setup_tray(icon_file if icon_file.exists() else None)
        self._connect_settings_sliders()
        self._load_settings_to_ui()
        self._refresh_calib_status()
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)

        self.statusBar().showMessage(
            "Ready — Press Ctrl+Shift+X for emergency stop | PyAutoGUI failsafe: top-left corner"
        )

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QHBoxLayout(central)
        root_layout.setSpacing(20)
        root_layout.setContentsMargins(20, 20, 20, 20)

        # Left: preview
        left = QVBoxLayout()
        title = QLabel("AirCursor Pro")
        title.setObjectName("titleLabel")
        subtitle = QLabel("Global hand-gesture mouse control")
        subtitle.setObjectName("subtitleLabel")
        left.addWidget(title)
        left.addWidget(subtitle)
        self.preview = WebcamPreview()
        left.addWidget(self.preview, stretch=1)
        self.gesture_label = QLabel("Gesture: —")
        self.fps_label = QLabel("FPS: —")
        left.addWidget(self.gesture_label)
        left.addWidget(self.fps_label)
        root_layout.addLayout(left, stretch=3)

        # Right: controls (scrollable)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        panel = QWidget()
        panel_layout = QVBoxLayout(panel)
        panel_layout.setSpacing(12)

        # Control buttons
        btn_group = QGroupBox("Controls")
        btn_layout = QGridLayout(btn_group)
        self.btn_start = QPushButton("Start Tracking")
        self.btn_start.setObjectName("primaryBtn")
        self.btn_stop = QPushButton("Stop Tracking")
        self.btn_pause = QPushButton("Pause Tracking")
        self.btn_emergency = QPushButton("Emergency Stop")
        self.btn_emergency.setObjectName("dangerBtn")
        self.btn_tray = QPushButton("Minimize to Tray")
        btn_layout.addWidget(self.btn_start, 0, 0)
        btn_layout.addWidget(self.btn_stop, 0, 1)
        btn_layout.addWidget(self.btn_pause, 1, 0)
        btn_layout.addWidget(self.btn_emergency, 1, 1)
        btn_layout.addWidget(self.btn_tray, 2, 0, 1, 2)
        panel_layout.addWidget(btn_group)

        self.btn_start.clicked.connect(self._on_start)
        self.btn_stop.clicked.connect(self._on_stop)
        self.btn_pause.clicked.connect(self._on_pause)
        self.btn_emergency.clicked.connect(self._on_emergency)
        self.btn_tray.clicked.connect(self._minimize_to_tray)

        # Status indicators
        status_group = QGroupBox("Status")
        status_layout = QVBoxLayout(status_group)
        self.status_camera = StatusIndicator("Camera")
        self.status_tracking = StatusIndicator("Tracking")
        self.status_gesture = StatusIndicator("Gesture")
        self.status_cpu = StatusIndicator("CPU Saver")
        status_layout.addWidget(self.status_camera)
        status_layout.addWidget(self.status_tracking)
        status_layout.addWidget(self.status_gesture)
        status_layout.addWidget(self.status_cpu)
        panel_layout.addWidget(status_group)

        # Camera
        cam_group = QGroupBox("Camera")
        cam_layout = QVBoxLayout(cam_group)
        cam_row = QHBoxLayout()
        cam_row.addWidget(QLabel("Device"))
        self.camera_combo = QComboBox()
        cam_row.addWidget(self.camera_combo)
        cam_layout.addLayout(cam_row)
        res_row = QHBoxLayout()
        res_row.addWidget(QLabel("Resolution"))
        self.resolution_combo = QComboBox()
        for label, _, _ in RESOLUTIONS:
            self.resolution_combo.addItem(label)
        res_row.addWidget(self.resolution_combo)
        cam_layout.addLayout(res_row)
        self._populate_cameras()
        panel_layout.addWidget(cam_group)

        # Sliders
        sliders_group = QGroupBox("Tuning")
        sliders_layout = QVBoxLayout(sliders_group)
        d = self.settings.data
        self.slider_sensitivity = LabeledSlider(
            "Sensitivity", 0.3, 3.0, float(d["sensitivity"])
        )
        self.slider_smoothing = LabeledSlider(
            "Smoothing", 0.05, 0.9, float(d["smoothing"])
        )
        self.slider_click = LabeledSlider(
            "Click Threshold", 0.02, 0.12, float(d["click_threshold"])
        )
        self.slider_scroll = LabeledSlider(
            "Scroll Speed", 0.5, 8.0, float(d["scroll_speed"])
        )
        self.slider_deadzone = LabeledSlider(
            "Deadzone Margin", 0.0, 0.3, float(d["deadzone_margin"])
        )
        for s in (
            self.slider_sensitivity,
            self.slider_smoothing,
            self.slider_click,
            self.slider_scroll,
            self.slider_deadzone,
        ):
            sliders_layout.addWidget(s)
        panel_layout.addWidget(sliders_group)

        # Options
        opt_group = QGroupBox("Options")
        opt_layout = QVBoxLayout(opt_group)
        self.chk_cpu_saver = QCheckBox("CPU Saver Mode")
        self.chk_cpu_saver.setChecked(bool(d.get("cpu_saver_mode", False)))
        self.chk_sound = QCheckBox("Sound Feedback")
        self.chk_sound.setChecked(bool(d.get("sound_feedback", False)))
        opt_layout.addWidget(self.chk_cpu_saver)
        opt_layout.addWidget(self.chk_sound)
        panel_layout.addWidget(opt_group)

        self.calib_btn = QPushButton("Calibrate Gestures (guided)")
        self.calib_btn.clicked.connect(self._on_calibrate)
        panel_layout.addWidget(self.calib_btn)
        self.calib_status = QLabel("Calibration: not run — using defaults")
        self.calib_status.setObjectName("subtitleLabel")
        panel_layout.addWidget(self.calib_status)
        self._calib_timer = QTimer(self)
        self._calib_timer.timeout.connect(self._calib_advance_step)
        self._calib_seconds_left = 0

        panel_layout.addStretch()
        scroll.setWidget(panel)
        root_layout.addWidget(scroll, stretch=2)

        self.setStatusBar(QStatusBar())

    def _setup_tray(self, icon_path) -> None:
        from PyQt6.QtWidgets import QMenu

        self.tray = QSystemTrayIcon(self)
        if icon_path:
            self.tray.setIcon(QIcon(str(icon_path)))
        self._update_tray_tooltip()
        menu = QMenu()
        self._tray_show = QAction("Show Window", self)
        self._tray_show.triggered.connect(self._restore_from_tray)
        self._tray_start = QAction("Start Tracking", self)
        self._tray_start.triggered.connect(self._on_start)
        self._tray_stop = QAction("Stop Tracking", self)
        self._tray_stop.triggered.connect(self._on_stop)
        self._tray_pause = QAction("Pause / Resume", self)
        self._tray_pause.triggered.connect(self._on_pause)
        self._tray_emergency = QAction("Emergency Stop", self)
        self._tray_emergency.triggered.connect(
            lambda: self._on_emergency(silent=False)
        )
        self._tray_quit = QAction("Quit AirCursor Pro", self)
        self._tray_quit.triggered.connect(self._quit_application)
        menu.addAction(self._tray_show)
        menu.addSeparator()
        menu.addAction(self._tray_start)
        menu.addAction(self._tray_stop)
        menu.addAction(self._tray_pause)
        menu.addAction(self._tray_emergency)
        menu.addSeparator()
        menu.addAction(self._tray_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_activated)
        self.tray.show()

    def _update_tray_tooltip(self) -> None:
        if self._tracking and not self._paused:
            state = "Tracking ON (works in tray)"
        elif self._tracking and self._paused:
            state = "Paused"
        else:
            state = "Stopped — click Start"
        self.tray.setToolTip(f"AirCursor Pro — {state}")

    def _restore_from_tray(self) -> None:
        self._in_tray = False
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit_application(self) -> None:
        self._force_quit = True
        self.close()

    def _tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._restore_from_tray()

    def _populate_cameras(self) -> None:
        self.camera_combo.clear()
        cameras = list_cameras()
        if not cameras:
            self.camera_combo.addItem("Camera 0", 0)
        else:
            for idx in cameras:
                self.camera_combo.addItem(f"Camera {idx}", idx)

    def _load_settings_to_ui(self) -> None:
        d = self.settings.data
        cam_idx = int(d["camera_index"])
        for i in range(self.camera_combo.count()):
            if self.camera_combo.itemData(i) == cam_idx:
                self.camera_combo.setCurrentIndex(i)
                break
        w, h = int(d["resolution"]["width"]), int(d["resolution"]["height"])
        for i, (_, rw, rh) in enumerate(RESOLUTIONS):
            if rw == w and rh == h:
                self.resolution_combo.setCurrentIndex(i)
                break

    def _connect_settings_sliders(self) -> None:
        self.slider_sensitivity.valueChanged.connect(self._persist_settings)
        self.slider_smoothing.valueChanged.connect(self._persist_settings)
        self.slider_click.valueChanged.connect(self._persist_settings)
        self.slider_scroll.valueChanged.connect(self._persist_settings)
        self.slider_deadzone.valueChanged.connect(self._persist_settings)
        self.chk_cpu_saver.stateChanged.connect(self._persist_settings)
        self.camera_combo.currentIndexChanged.connect(self._persist_settings)
        self.resolution_combo.currentIndexChanged.connect(self._persist_settings)

    def _persist_settings(self, *_args) -> None:
        idx = self.resolution_combo.currentIndex()
        _, rw, rh = RESOLUTIONS[max(0, idx)]
        self.settings.update(
            {
                "sensitivity": self.slider_sensitivity.value(),
                "smoothing": self.slider_smoothing.value(),
                "click_threshold": self.slider_click.value(),
                "scroll_speed": self.slider_scroll.value(),
                "deadzone_margin": self.slider_deadzone.value(),
                "cpu_saver_mode": self.chk_cpu_saver.isChecked(),
                "sound_feedback": self.chk_sound.isChecked(),
                "camera_index": self.camera_combo.currentData() or 0,
                "resolution": {"width": rw, "height": rh},
            }
        )
        self.settings.save()
        if self.worker and self.worker.isRunning():
            self.worker.refresh_settings()
        self.status_cpu.set_active(
            self.chk_cpu_saver.isChecked(),
            "CPU Saver: ON" if self.chk_cpu_saver.isChecked() else "CPU Saver: OFF",
        )

    def _ensure_worker(self) -> VisionWorker:
        if self.worker is None or not self.worker.isRunning():
            self.worker = VisionWorker(self.settings)
            self.worker.frame_ready.connect(self._on_frame)
            self.worker.status_changed.connect(self._on_status)
            self.worker.gesture_detected.connect(self._on_gesture)
            self.worker.fps_updated.connect(self._on_fps)
            self.worker.error_occurred.connect(self._on_error)
            self.worker.tracking_stopped.connect(self._on_tracking_stopped)
            self.worker.click_indicator.connect(self._on_click_indicator)
            self.worker.calibration_phase.connect(self._on_calibration_phase)
        return self.worker

    def _refresh_calib_status(self) -> None:
        from pathlib import Path
        import json

        cal_path = Path(__file__).resolve().parent.parent / "config" / "calibration.json"
        if cal_path.exists():
            try:
                data = json.loads(cal_path.read_text(encoding="utf-8"))
                g = data.get("gesture", {})
                if g.get("calibrated"):
                    self.calib_status.setText(
                        f"Calibrated — index pinch {g.get('index_pinch_ratio', 0):.2f} "
                        f"/ open {g.get('index_open_ratio', 0):.2f}"
                    )
                    return
            except (json.JSONDecodeError, OSError):
                pass
        self.calib_status.setText("Calibration: defaults (run guided calibrate for best results)")

    def _on_start(self) -> None:
        self._persist_settings()
        worker = self._ensure_worker()
        if not worker.isRunning():
            worker.start()
        worker.start_tracking()
        self._tracking = True
        self._paused = False
        self.btn_pause.setText("Pause Tracking")
        self.status_tracking.set_active(True, "Tracking: Active")
        self.status_camera.set_active(True, "Camera: Connected")
        self._update_tray_tooltip()
        msg = "Tracking started — gestures work even when minimized to tray"
        self.statusBar().showMessage(msg)
        if self._in_tray:
            self.tray.showMessage("AirCursor Pro", msg, QSystemTrayIcon.MessageIcon.Information, 2500)
        logger.info("Tracking started from UI")

    def _on_stop(self) -> None:
        if self.worker:
            self.worker.stop_tracking()
        self._tracking = False
        self._paused = False
        self.btn_pause.setText("Pause Tracking")
        self.status_tracking.set_active(False, "Tracking: Stopped")
        self._update_tray_tooltip()
        self.statusBar().showMessage("Tracking stopped")
        if self._in_tray:
            self.tray.showMessage(
                "AirCursor Pro",
                "Tracking stopped",
                QSystemTrayIcon.MessageIcon.Information,
                2000,
            )

    def _on_pause(self) -> None:
        if not self.worker or not self._tracking:
            if self._in_tray:
                self.tray.showMessage(
                    "AirCursor Pro",
                    "Start tracking first, then you can pause.",
                    QSystemTrayIcon.MessageIcon.Warning,
                    2500,
                )
            return
        self._paused = not self._paused
        self.worker.pause_tracking(self._paused)
        label = "Paused" if self._paused else "Active"
        self.status_tracking.set_active(not self._paused, f"Tracking: {label}")
        self.btn_pause.setText("Resume" if self._paused else "Pause Tracking")
        self._update_tray_tooltip()

    def _on_emergency(self, silent: bool = False) -> None:
        if self.worker:
            self.worker.emergency_stop()
        self._tracking = False
        self._paused = True
        self.btn_pause.setText("Pause Tracking")
        self.status_tracking.set_active(False, "Tracking: EMERGENCY STOP")
        self._update_tray_tooltip()
        self.statusBar().showMessage("EMERGENCY STOP — tracking disabled")
        msg = "Emergency stop — tracking disabled. Click Start to resume."
        if self._in_tray or silent:
            self.tray.showMessage(
                "AirCursor Pro",
                msg,
                QSystemTrayIcon.MessageIcon.Critical,
                4000,
            )
        else:
            QMessageBox.warning(self, "Emergency Stop", msg + "\nMouse control released.")
        logger.warning("Emergency stop activated")

    def _minimize_to_tray(self) -> None:
        self._in_tray = True
        self.hide()
        tracking_note = (
            " Tracking is still ACTIVE — use your gestures."
            if self._tracking and not self._paused
            else " Click Start in tray menu to begin."
        )
        self.tray.showMessage(
            "AirCursor Pro — minimized",
            "App runs in the system tray." + tracking_note,
            QSystemTrayIcon.MessageIcon.Information,
            4000,
        )
        self._update_tray_tooltip()

    def _on_calibrate(self) -> None:
        if self._calib_timer.isActive():
            self._calib_timer.stop()
            self.calib_btn.setText("Calibrate Gestures (guided)")
            self.statusBar().showMessage("Calibration cancelled")
            return

        if not self._tracking:
            self._on_start()

        worker = self._ensure_worker()
        worker.start_gesture_calibration()
        self._calib_seconds_left = 4
        self.calib_btn.setText("Cancel Calibration")
        self._calib_timer.start(1000)
        self.statusBar().showMessage("Gesture calibration started — follow on-screen prompts")

    def _calib_advance_step(self) -> None:
        self._calib_seconds_left -= 1
        if self._calib_seconds_left > 0:
            phase = ""
            if self.worker:
                phase = self.worker._calibration.phase_label
            self.statusBar().showMessage(f"Calibrating… {self._calib_seconds_left}s — {phase}")
            return

        if not self.worker:
            return
        label = self.worker.advance_gesture_calibration()
        self._on_calibration_phase(label)
        self._refresh_calib_status()

        if label == "Calibration complete":
            self._calib_timer.stop()
            self.calib_btn.setText("Calibrate Gestures (guided)")
            QMessageBox.information(
                self,
                "Calibration Complete",
                "Your personal pinch and finger thresholds are saved.\n"
                "Gestures should feel more accurate now.",
            )
            return

        self._calib_seconds_left = 4
        self.statusBar().showMessage(f"Next: {label}")

    def _on_calibration_phase(self, label: str) -> None:
        self.calib_status.setText(f"Calibrating: {label}")
        self.gesture_label.setText(f"Calibrate: {label}")

    def _on_frame(self, frame) -> None:
        if frame.frame_bgr is not None:
            self.preview.update_frame(frame.frame_bgr)
        if frame.gesture_label:
            self.gesture_label.setText(f"Gesture: {frame.gesture_label}")

    def _on_status(self, status: str) -> None:
        self.statusBar().showMessage(status)

    def _on_gesture(self, label: str) -> None:
        self.status_gesture.set_active(True, f"Gesture: {label}")
        self.gesture_label.setText(f"Gesture: {label}")
        if self._in_tray and label in (
            "Left Click",
            "Right Click",
            "Double Click",
            "Drag Start",
            "Drag End",
        ):
            self.tray.showMessage(
                "Gesture",
                label,
                QSystemTrayIcon.MessageIcon.Information,
                1200,
            )

    def _on_fps(self, fps: float) -> None:
        self.fps_label.setText(f"FPS: {fps:.1f}")

    def _on_error(self, message: str) -> None:
        logger.error("Worker error: %s", message)
        self.statusBar().showMessage(f"Error: {message}")
        self.status_camera.set_active(False, "Camera: Error")

    def _on_tracking_stopped(self) -> None:
        self._tracking = False
        self._paused = False
        self.btn_pause.setText("Pause Tracking")
        self.status_tracking.set_active(False, "Tracking: Stopped")
        self._update_tray_tooltip()

    def _on_click_indicator(self, kind: str) -> None:
        self.status_gesture.set_active(True, f"Click: {kind}")
        if self.chk_sound.isChecked():
            try:
                import winsound

                winsound.Beep(800 if kind == "left" else 600, 40)
            except Exception:
                pass

    def closeEvent(self, event: QCloseEvent) -> None:
        if not getattr(self, "_force_quit", False):
            self._minimize_to_tray()
            event.ignore()
            return
        if self.worker:
            self.worker.emergency_stop()
            self.worker.wait(3000)
        self.settings.save()
        self.tray.hide()
        logger.info("Application shutdown")
        event.accept()
