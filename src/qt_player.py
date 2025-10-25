#!/usr/bin/env python3
"""Modern PyQt6-based karaoke player with synchronized lyrics."""

import sys
import time
from typing import Optional

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from src.audio_manager import AudioManager
from src.transcription import Transcription


class QtKaraokePlayer(QMainWindow):
    """Modern karaoke player with PyQt6 UI and pygame audio backend."""

    def __init__(self, pitch_shift: int = 0, preload_pitches: bool = True):
        """Initialize the karaoke player.

        Args:
            pitch_shift: Initial pitch shift in semitones
            preload_pitches: Whether to pre-generate common pitch shifts
        """
        super().__init__()

        # Initialize audio manager
        self.audio_manager = AudioManager(pitch_shift, preload_pitches)
        self.transcription: Optional[Transcription] = None

        # UI state
        self.update_timer = QTimer()
        self.update_timer.timeout.connect(self.update_ui)
        self.update_timer.start(50)  # Update at ~20 FPS

        self.init_ui()
        self.setup_shortcuts()

    def init_ui(self):
        """Initialize the user interface."""
        self.setWindowTitle("Songs to Karaoke")
        self.setMinimumSize(900, 700)
        self.resize(1000, 750)

        # Central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout()
        main_layout.setSpacing(15)
        main_layout.setContentsMargins(20, 20, 20, 20)

        # ===== Control Panel =====
        control_layout = QHBoxLayout()

        # Play/Pause button
        self.play_button = QPushButton("▶ Play")
        self.play_button.setFixedSize(100, 40)
        self.play_button.clicked.connect(self.toggle_play_pause)
        self.play_button.setStyleSheet(
            """
            QPushButton {
                font-size: 16px;
                font-weight: bold;
                background-color: #4CAF50;
                color: white;
                border: none;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
            QPushButton:pressed {
                background-color: #3d8b40;
            }
        """
        )
        control_layout.addWidget(self.play_button)

        # Vocals toggle button
        self.vocals_button = QPushButton("🎤 Vocals: OFF")
        self.vocals_button.setFixedSize(140, 40)
        self.vocals_button.clicked.connect(self.toggle_vocals)
        self.vocals_button.setStyleSheet(
            """
            QPushButton {
                font-size: 14px;
                background-color: #757575;
                color: white;
                border: none;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #616161;
            }
        """
        )
        control_layout.addWidget(self.vocals_button)

        control_layout.addStretch()

        # Time display
        self.time_label = QLabel("00:00 / 00:00")
        self.time_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #333;")
        control_layout.addWidget(self.time_label)

        main_layout.addLayout(control_layout)

        # ===== Timeline Scrubber =====
        timeline_layout = QVBoxLayout()
        timeline_label = QLabel("Timeline")
        timeline_label.setStyleSheet("font-size: 12px; color: #666;")
        timeline_layout.addWidget(timeline_label)

        self.timeline_slider = QSlider(Qt.Orientation.Horizontal)
        self.timeline_slider.setRange(0, 1000)
        self.timeline_slider.setValue(0)
        self.timeline_slider.setEnabled(False)  # Will enable after audio loads
        self.timeline_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # Don't capture arrow keys
        self.timeline_slider.sliderPressed.connect(self.on_timeline_pressed)
        self.timeline_slider.sliderReleased.connect(self.on_timeline_released)
        self.timeline_dragging = False
        self.timeline_slider.setStyleSheet(
            """
            QSlider::groove:horizontal {
                border: 1px solid #bbb;
                background: white;
                height: 10px;
                border-radius: 5px;
            }
            QSlider::handle:horizontal {
                background: #2196F3;
                border: 1px solid #1976D2;
                width: 18px;
                margin: -5px 0;
                border-radius: 9px;
            }
            QSlider::sub-page:horizontal {
                background: #2196F3;
                border: 1px solid #1976D2;
                height: 10px;
                border-radius: 5px;
            }
        """
        )
        timeline_layout.addWidget(self.timeline_slider)
        main_layout.addLayout(timeline_layout)

        # ===== Pitch Control =====
        pitch_layout = QHBoxLayout()

        pitch_label = QLabel("Pitch:")
        pitch_label.setStyleSheet("font-size: 14px; font-weight: bold;")
        pitch_layout.addWidget(pitch_label)

        self.pitch_value_label = QLabel("0")
        self.pitch_value_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #2196F3; min-width: 30px;")
        pitch_layout.addWidget(self.pitch_value_label)

        pitch_layout.addWidget(QLabel("semitones"))

        self.pitch_slider = QSlider(Qt.Orientation.Horizontal)
        self.pitch_slider.setRange(-12, 12)
        self.pitch_slider.setValue(self.audio_manager.pitch_shift)
        self.pitch_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.pitch_slider.setTickInterval(1)
        self.pitch_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # Don't capture arrow keys
        self.pitch_slider.valueChanged.connect(self.on_pitch_changed)
        self.pitch_slider.setStyleSheet(
            """
            QSlider::groove:horizontal {
                border: 1px solid #bbb;
                background: white;
                height: 8px;
                border-radius: 4px;
            }
            QSlider::handle:horizontal {
                background: #FF9800;
                border: 1px solid #F57C00;
                width: 16px;
                margin: -4px 0;
                border-radius: 8px;
            }
        """
        )
        pitch_layout.addWidget(self.pitch_slider)

        main_layout.addLayout(pitch_layout)

        # ===== Lyrics Display =====
        lyrics_label = QLabel("Lyrics")
        lyrics_label.setStyleSheet("font-size: 12px; color: #666; margin-top: 10px;")
        main_layout.addWidget(lyrics_label)

        self.lyrics_display = QLabel("No lyrics loaded")
        self.lyrics_display.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lyrics_display.setWordWrap(True)
        self.lyrics_display.setStyleSheet(
            """
            QLabel {
                background-color: #f5f5f5;
                border: 1px solid #ddd;
                border-radius: 10px;
                padding: 30px;
                font-size: 18px;
                line-height: 1.8;
                min-height: 300px;
            }
        """
        )
        main_layout.addWidget(self.lyrics_display, 1)  # Give it stretch factor

        # ===== Controls Help =====
        help_label = QLabel(
            "Keyboard: [SPACE] Pause/Play  •  [V] Toggle Vocals  •  [↑/↓] Pitch  •  [←/→] Seek ±5s  •  [ESC] Quit"
        )
        help_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        help_label.setStyleSheet("font-size: 11px; color: #999; margin-top: 10px;")
        main_layout.addWidget(help_label)

        central_widget.setLayout(main_layout)

        # Apply global stylesheet
        self.setStyleSheet(
            """
            QMainWindow {
                background-color: white;
            }
        """
        )

    def setup_shortcuts(self):
        """Set up keyboard shortcuts that work regardless of widget focus."""
        # Space: Play/Pause
        QShortcut(QKeySequence(Qt.Key.Key_Space), self).activated.connect(self.toggle_play_pause)

        # V: Toggle vocals
        QShortcut(QKeySequence(Qt.Key.Key_V), self).activated.connect(self.toggle_vocals)

        # Up arrow: Increase pitch
        QShortcut(QKeySequence(Qt.Key.Key_Up), self).activated.connect(self.pitch_up)

        # Down arrow: Decrease pitch
        QShortcut(QKeySequence(Qt.Key.Key_Down), self).activated.connect(self.pitch_down)

        # Left arrow: Seek backward 5 seconds
        QShortcut(QKeySequence(Qt.Key.Key_Left), self).activated.connect(self.seek_backward)

        # Right arrow: Seek forward 5 seconds
        QShortcut(QKeySequence(Qt.Key.Key_Right), self).activated.connect(self.seek_forward)

        # Escape: Quit
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self).activated.connect(self.close)

    def pitch_up(self):
        """Increase pitch by 1 semitone."""
        new_pitch = min(12, self.audio_manager.pitch_shift + 1)
        self.pitch_slider.setValue(new_pitch)

    def pitch_down(self):
        """Decrease pitch by 1 semitone."""
        new_pitch = max(-12, self.audio_manager.pitch_shift - 1)
        self.pitch_slider.setValue(new_pitch)

    def seek_backward(self):
        """Seek backward 5 seconds."""
        current_position = self.audio_manager.get_position()
        new_position = max(0, current_position - 5.0)
        self.audio_manager.seek(new_position)

    def seek_forward(self):
        """Seek forward 5 seconds."""
        current_position = self.audio_manager.get_position()
        total_duration = self.audio_manager.get_duration()
        new_position = min(total_duration, current_position + 5.0)
        self.audio_manager.seek(new_position)

    def load_audio(self, instrumental_path: str, vocals_path: Optional[str] = None) -> bool:
        """Load audio files."""
        success = self.audio_manager.load_audio(instrumental_path, vocals_path)
        if success:
            self.timeline_slider.setEnabled(True)
            self.update_ui()
        return success

    def load_transcription(self, transcription: Transcription) -> None:
        """Load transcription for lyrics display."""
        self.transcription = transcription
        self.update_lyrics_display()

    def toggle_play_pause(self) -> None:
        """Toggle between play and pause."""
        if self.audio_manager.is_playing():
            self.audio_manager.pause()
            self.play_button.setText("▶ Play")
            self.play_button.setStyleSheet(
                """
                QPushButton {
                    font-size: 16px;
                    font-weight: bold;
                    background-color: #4CAF50;
                    color: white;
                    border: none;
                    border-radius: 5px;
                }
                QPushButton:hover {
                    background-color: #45a049;
                }
            """
            )
        else:
            if self.audio_manager.get_position() == 0:
                self.audio_manager.play()
            else:
                self.audio_manager.resume()
            self.play_button.setText("⏸ Pause")
            self.play_button.setStyleSheet(
                """
                QPushButton {
                    font-size: 16px;
                    font-weight: bold;
                    background-color: #FF9800;
                    color: white;
                    border: none;
                    border-radius: 5px;
                }
                QPushButton:hover {
                    background-color: #F57C00;
                }
            """
            )

    def toggle_vocals(self) -> None:
        """Toggle vocals on/off."""
        self.audio_manager.toggle_vocals()
        if self.audio_manager.vocals_enabled:
            self.vocals_button.setText("🎤 Vocals: ON")
            self.vocals_button.setStyleSheet(
                """
                QPushButton {
                    font-size: 14px;
                    background-color: #4CAF50;
                    color: white;
                    border: none;
                    border-radius: 5px;
                }
                QPushButton:hover {
                    background-color: #45a049;
                }
            """
            )
        else:
            self.vocals_button.setText("🎤 Vocals: OFF")
            self.vocals_button.setStyleSheet(
                """
                QPushButton {
                    font-size: 14px;
                    background-color: #757575;
                    color: white;
                    border: none;
                    border-radius: 5px;
                }
                QPushButton:hover {
                    background-color: #616161;
                }
            """
            )

    def on_pitch_changed(self, value: int) -> None:
        """Handle pitch slider changes."""
        self.pitch_value_label.setText(f"{value:+d}" if value != 0 else "0")

        # Update color based on pitch direction
        if value > 0:
            self.pitch_value_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #4CAF50; min-width: 30px;")
        elif value < 0:
            self.pitch_value_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #FF9800; min-width: 30px;")
        else:
            self.pitch_value_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #2196F3; min-width: 30px;")

        # Only apply pitch change when slider is released or use a debounce
        if value != self.audio_manager.pitch_shift:
            self.audio_manager.set_pitch(value)

    def on_timeline_pressed(self) -> None:
        """Handle timeline slider press - pause updates during drag."""
        self.timeline_dragging = True

    def on_timeline_released(self) -> None:
        """Handle timeline slider release - seek to new position."""
        self.timeline_dragging = False
        if self.audio_manager.get_duration() > 0:
            position = (self.timeline_slider.value() / 1000.0) * self.audio_manager.get_duration()
            self.audio_manager.seek(position)

    def update_ui(self) -> None:
        """Update UI elements based on current playback state."""
        # Update time display (position is automatically tracked by audio callback)
        current_time = self.audio_manager.get_position()
        total_time = self.audio_manager.get_duration()

        current_min = int(current_time // 60)
        current_sec = int(current_time % 60)
        total_min = int(total_time // 60)
        total_sec = int(total_time % 60)

        time_text = f"{current_min:02d}:{current_sec:02d} / {total_min:02d}:{total_sec:02d}"
        self.time_label.setText(time_text)

        # Update timeline slider (only if not being dragged)
        if total_time > 0 and not self.timeline_dragging:
            position_percent = (current_time / total_time) * 1000
            self.timeline_slider.setValue(int(position_percent))

        # Update lyrics
        self.update_lyrics_display()

        # Check if playback finished
        if self.audio_manager.is_playing() and self.audio_manager.is_finished():
            self.audio_manager.stop()
            self.play_button.setText("▶ Play")

    def update_lyrics_display(self) -> None:
        """Update the lyrics display with current and surrounding lines."""
        if not self.transcription:
            return

        current_time = self.audio_manager.get_position()
        segments = self.transcription.get_segments_around_time(current_time, before=4, after=4)

        if not segments:
            self.lyrics_display.setText("No lyrics at this time")
            return

        lines = []
        for segment in segments:
            text = segment["text"]
            if segment["active"]:
                # Highlight current line with HTML
                lines.append(f'<span style="font-size: 24px; font-weight: bold; color: #2196F3;">{text}</span>')
            else:
                # Dim other lines
                lines.append(f'<span style="color: #999;">{text}</span>')

        html_content = "<br><br>".join(lines)
        self.lyrics_display.setText(html_content)

    def closeEvent(self, event) -> None:  # noqa: N802
        """Handle window close event."""
        # Stop the update timer first
        self.update_timer.stop()
        # Then quit audio manager
        self.audio_manager.quit()
        event.accept()


def run_qt_player(
    instrumental_path: str,
    vocals_path: Optional[str],
    transcription: Transcription,
    pitch_shift: int = 0,
    preload_pitches: bool = True,
) -> None:
    """Run the Qt karaoke player.

    Args:
        instrumental_path: Path to instrumental track
        vocals_path: Path to vocals track (optional)
        transcription: Transcription object with lyrics
        pitch_shift: Initial pitch shift
        preload_pitches: Whether to preload pitch variations
    """
    # Check if QApplication already exists (e.g., called from launcher)
    app = QApplication.instance()
    if app is None:
        # Create new application (standalone mode)
        app = QApplication(sys.argv)
        app.setStyle("Fusion")
        owns_app = True
    else:
        # Use existing application (called from launcher)
        owns_app = False

    player = QtKaraokePlayer(pitch_shift, preload_pitches)
    player.load_audio(instrumental_path, vocals_path)
    player.load_transcription(transcription)
    player.show()

    # Auto-start playback
    player.audio_manager.play()
    player.play_button.setText("⏸ Pause")
    player.play_button.setStyleSheet(
        """
        QPushButton {
            font-size: 16px;
            font-weight: bold;
            background-color: #FF9800;
            color: white;
            border: none;
            border-radius: 5px;
        }
        QPushButton:hover {
            background-color: #F57C00;
        }
    """
    )

    # Only start event loop if we own the application
    if owns_app:
        sys.exit(app.exec())
    else:
        # Run player synchronously (block until window closes)
        # Use a simple event loop that processes events until window is closed
        while player.isVisible():
            app.processEvents()
            time.sleep(0.01)  # Small sleep to avoid busy-waiting
