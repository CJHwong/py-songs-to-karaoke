#!/usr/bin/env python3
"""Modern GUI launcher for Songs to Karaoke."""

import os
import sys

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QDragEnterEvent, QDropEvent
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)


class ProcessingThread(QThread):
    """Background thread for processing audio without blocking the UI."""

    progress = pyqtSignal(str)  # Progress message
    error = pyqtSignal(str)  # Error message
    finished = pyqtSignal(str, str, object)  # instrumental_path, vocals_path, transcription

    def __init__(
        self,
        input_file,
        language,
        pitch_shift,
        skip_separation,
        skip_transcription,
        preload_pitches,
        output_dir,
        vocal_remover_path,
        whisper_model,
        whisper_cpp_path,
    ):
        super().__init__()
        self.input_file = input_file
        self.language = language
        self.pitch_shift = pitch_shift
        self.skip_separation = skip_separation
        self.skip_transcription = skip_transcription
        self.preload_pitches = preload_pitches
        self.output_dir = output_dir
        self.vocal_remover_path = vocal_remover_path
        self.whisper_model = whisper_model
        self.whisper_cpp_path = whisper_cpp_path

    def run(self):
        """Execute the audio processing pipeline."""
        try:
            # Import here to avoid blocking the GUI startup
            from src.audio import AudioProcessor
            from src.transcription import Transcription, TranscriptionProcessor
            from src.utils import create_project_dir, create_temp_dir

            self.progress.emit("Creating directories...")
            project_dir, base_name = create_project_dir(self.input_file, self.output_dir)
            temp_dir = create_temp_dir()

            # Set up file paths
            wav_path = os.path.join(temp_dir, f"{base_name}.wav")
            instrumental_path = os.path.join(project_dir, f"{base_name}_Instruments.wav")
            vocals_path = os.path.join(project_dir, f"{base_name}_Vocals.wav")
            transcription_file = os.path.join(project_dir, f"{base_name}_transcription.json")
            whisper_output_dir = os.path.join(project_dir, "whisper_output")

            # Check if files already exist
            if (
                os.path.exists(instrumental_path)
                and os.path.exists(vocals_path)
                and os.path.exists(transcription_file)
                and not self.skip_separation
            ):
                self.progress.emit("Loading existing files...")
                transcription = Transcription().load_from_file(transcription_file)
                if not transcription:
                    self.error.emit(f"Failed to load transcription from {transcription_file}")
                    return
                self.finished.emit(instrumental_path, vocals_path, transcription)
                return

            # Convert to WAV
            self.progress.emit("Converting audio to WAV format...")
            audio_processor = AudioProcessor(self.vocal_remover_path)
            if not audio_processor.convert_to_wav(self.input_file, wav_path):
                self.error.emit("Failed to convert audio to WAV format")
                return

            instrumental_path = wav_path
            vocals_path = None

            # Separate vocals
            if not self.skip_separation:
                if not self.vocal_remover_path:
                    self.progress.emit("Skipping vocal separation (no vocal-remover path)")
                else:
                    self.progress.emit("Separating vocals from instrumental...")
                    instrumental_path, vocals_path = audio_processor.separate_vocals(wav_path, project_dir)
                    if not instrumental_path:
                        self.progress.emit("Vocal separation failed, using original audio")
                        instrumental_path = wav_path

            # Transcribe
            if not self.skip_transcription:
                # Clean up old whisper output if needed
                if os.path.exists(whisper_output_dir) and not os.path.exists(transcription_file):
                    self.progress.emit("Removing old whisper output...")
                    import shutil

                    try:
                        shutil.rmtree(whisper_output_dir)
                    except Exception as e:
                        self.progress.emit(f"Warning: Failed to remove old whisper output: {e}")

                self.progress.emit("Transcribing lyrics (this may take a while)...")
                transcription_processor = TranscriptionProcessor(
                    os.path.join(os.path.dirname(os.path.dirname(__file__)), "scripts", "whisper.sh"),
                    self.whisper_model,
                    whisper_cpp_path=self.whisper_cpp_path,
                )
                transcription_audio = vocals_path if vocals_path else wav_path

                transcription = transcription_processor.transcribe(
                    transcription_audio, self.language, output_dir=whisper_output_dir
                )

                if transcription:
                    transcription.save_to_file(transcription_file)
                else:
                    self.error.emit("Transcription failed")
                    return
            else:
                # Load existing transcription
                if os.path.exists(transcription_file):
                    self.progress.emit("Loading existing transcription...")
                    transcription = Transcription().load_from_file(transcription_file)
                    if not transcription:
                        self.error.emit(f"Failed to load transcription from {transcription_file}")
                        return
                else:
                    self.error.emit(f"No transcription file found at {transcription_file}")
                    return

            self.progress.emit("Processing complete! Launching player...")
            self.finished.emit(instrumental_path, vocals_path, transcription)

        except Exception as e:
            self.error.emit(f"Unexpected error: {str(e)}")


class DropZone(QWidget):
    """Drag-and-drop zone for audio files."""

    file_dropped = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setMinimumHeight(150)
        self.setStyleSheet(
            """
            DropZone {
                border: 2px dashed #999;
                border-radius: 10px;
                background-color: #f5f5f5;
            }
            DropZone:hover {
                border-color: #666;
                background-color: #eaeaea;
            }
        """
        )

        layout = QVBoxLayout()
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.label = QLabel("🎵 Drag & Drop Audio File Here 🎵")
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setStyleSheet("font-size: 18px; color: #666; border: none;")
        layout.addWidget(self.label)

        self.sublabel = QLabel("Supported: MP3, WAV, FLAC, M4A, OGG")
        self.sublabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sublabel.setStyleSheet("font-size: 12px; color: #999; border: none;")
        layout.addWidget(self.sublabel)

        self.setLayout(layout)

    def dragEnterEvent(self, event: QDragEnterEvent):  # noqa: N802
        """Handle drag enter event."""
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.setStyleSheet(
                """
                DropZone {
                    border: 2px solid #4CAF50;
                    border-radius: 10px;
                    background-color: #e8f5e9;
                }
            """
            )

    def dragLeaveEvent(self, event):  # noqa: N802
        """Handle drag leave event."""
        self.setStyleSheet(
            """
            DropZone {
                border: 2px dashed #999;
                border-radius: 10px;
                background-color: #f5f5f5;
            }
            DropZone:hover {
                border-color: #666;
                background-color: #eaeaea;
            }
        """
        )

    def dropEvent(self, event: QDropEvent):  # noqa: N802
        """Handle drop event."""
        urls = event.mimeData().urls()
        if urls:
            file_path = urls[0].toLocalFile()
            # Validate file extension
            valid_extensions = [".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac", ".opus"]
            if any(file_path.lower().endswith(ext) for ext in valid_extensions):
                self.file_dropped.emit(file_path)
                self.label.setText(f"✓ {os.path.basename(file_path)}")
                self.label.setStyleSheet("font-size: 16px; color: #4CAF50; font-weight: bold; border: none;")
            else:
                self.label.setText("❌ Unsupported file format")
                self.label.setStyleSheet("font-size: 16px; color: #f44336; font-weight: bold; border: none;")

        self.setStyleSheet(
            """
            DropZone {
                border: 2px dashed #999;
                border-radius: 10px;
                background-color: #f5f5f5;
            }
            DropZone:hover {
                border-color: #666;
                background-color: #eaeaea;
            }
        """
        )


class LauncherWindow(QMainWindow):
    """Main launcher window for Songs to Karaoke."""

    def __init__(self, vocal_remover_path=None, whisper_cpp_path=None, whisper_model=None):
        super().__init__()
        self.vocal_remover_path = vocal_remover_path
        self.whisper_cpp_path = whisper_cpp_path
        self.whisper_model = whisper_model or "models/ggml-large-v2.bin"
        self.selected_file = None
        self.processing_thread = None

        self.init_ui()

    def init_ui(self):
        """Initialize the user interface."""
        self.setWindowTitle("Songs to Karaoke")
        self.setMinimumSize(600, 700)

        # Central widget and main layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout()
        main_layout.setSpacing(20)
        main_layout.setContentsMargins(30, 30, 30, 30)

        # Title
        title = QLabel("Songs to Karaoke")
        title.setStyleSheet("font-size: 24px; font-weight: bold; color: #333;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(title)

        subtitle = QLabel("Create karaoke versions with time-synced lyrics")
        subtitle.setStyleSheet("font-size: 14px; color: #666;")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(subtitle)

        # Drop zone
        self.drop_zone = DropZone()
        self.drop_zone.file_dropped.connect(self.on_file_selected)
        main_layout.addWidget(self.drop_zone)

        # File picker button
        file_button = QPushButton("📁 Choose File...")
        file_button.setStyleSheet(
            """
            QPushButton {
                font-size: 14px;
                padding: 10px;
                background-color: #2196F3;
                color: white;
                border: none;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #1976D2;
            }
            QPushButton:pressed {
                background-color: #0D47A1;
            }
        """
        )
        file_button.clicked.connect(self.choose_file)
        main_layout.addWidget(file_button)

        # Options section
        options_label = QLabel("Options")
        options_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #333; margin-top: 10px;")
        main_layout.addWidget(options_label)

        # Language selection
        lang_layout = QHBoxLayout()
        lang_label = QLabel("Language:")
        lang_label.setStyleSheet("font-size: 14px;")
        self.language_combo = QComboBox()
        self.language_combo.addItems(["English", "Chinese"])
        self.language_combo.setCurrentText("English")
        lang_layout.addWidget(lang_label)
        lang_layout.addWidget(self.language_combo)
        lang_layout.addStretch()
        main_layout.addLayout(lang_layout)

        # Pitch shift
        pitch_layout = QHBoxLayout()
        pitch_label = QLabel("Initial Pitch Shift (semitones):")
        pitch_label.setStyleSheet("font-size: 14px;")
        self.pitch_spin = QSpinBox()
        self.pitch_spin.setRange(-12, 12)
        self.pitch_spin.setValue(0)
        self.pitch_spin.setSuffix(" semitones")
        pitch_layout.addWidget(pitch_label)
        pitch_layout.addWidget(self.pitch_spin)
        pitch_layout.addStretch()
        main_layout.addLayout(pitch_layout)

        # Checkboxes
        self.skip_separation_check = QCheckBox("Skip vocal separation (use original audio)")
        self.skip_separation_check.setStyleSheet("font-size: 14px;")
        main_layout.addWidget(self.skip_separation_check)

        self.skip_transcription_check = QCheckBox("Skip transcription (load existing file)")
        self.skip_transcription_check.setStyleSheet("font-size: 14px;")
        main_layout.addWidget(self.skip_transcription_check)

        self.preload_pitches_check = QCheckBox("Pre-load pitch variations (-3 to +3)")
        self.preload_pitches_check.setStyleSheet("font-size: 14px;")
        self.preload_pitches_check.setChecked(True)
        main_layout.addWidget(self.preload_pitches_check)

        # Output directory
        output_layout = QHBoxLayout()
        output_label = QLabel("Output Directory:")
        output_label.setStyleSheet("font-size: 14px;")
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("Default: same as input file")
        self.output_edit.setStyleSheet("padding: 5px; border: 1px solid #ccc; border-radius: 3px;")
        output_button = QPushButton("📁")
        output_button.clicked.connect(self.choose_output_dir)
        output_layout.addWidget(output_label)
        output_layout.addWidget(self.output_edit)
        output_layout.addWidget(output_button)
        main_layout.addLayout(output_layout)

        # Progress bar (hidden initially)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)  # Indeterminate progress
        self.progress_bar.setVisible(False)
        main_layout.addWidget(self.progress_bar)

        # Progress label
        self.progress_label = QLabel("")
        self.progress_label.setStyleSheet("font-size: 12px; color: #666;")
        self.progress_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.progress_label.setVisible(False)
        main_layout.addWidget(self.progress_label)

        # Start button
        self.start_button = QPushButton("▶ Start Karaoke Session")
        self.start_button.setStyleSheet(
            """
            QPushButton {
                font-size: 16px;
                padding: 15px;
                background-color: #4CAF50;
                color: white;
                border: none;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
            QPushButton:pressed {
                background-color: #3d8b40;
            }
            QPushButton:disabled {
                background-color: #cccccc;
                color: #666666;
            }
        """
        )
        self.start_button.clicked.connect(self.start_processing)
        self.start_button.setEnabled(False)
        main_layout.addWidget(self.start_button)

        main_layout.addStretch()
        central_widget.setLayout(main_layout)

    def choose_file(self):
        """Open file dialog to choose an audio file."""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Audio File",
            "",
            "Audio Files (*.mp3 *.wav *.flac *.m4a *.ogg *.aac *.opus *.webm);;All Files (*)",
        )
        if file_path:
            self.on_file_selected(file_path)

    def choose_output_dir(self):
        """Open directory dialog to choose output directory."""
        dir_path = QFileDialog.getExistingDirectory(self, "Select Output Directory")
        if dir_path:
            self.output_edit.setText(dir_path)

    def on_file_selected(self, file_path: str):
        """Handle file selection."""
        if os.path.exists(file_path):
            self.selected_file = file_path
            self.start_button.setEnabled(True)
            # Update drop zone label to show selected file
            self.drop_zone.label.setText(f"✓ {os.path.basename(file_path)}")
            self.drop_zone.label.setStyleSheet("font-size: 16px; color: #4CAF50; font-weight: bold; border: none;")
        else:
            self.selected_file = None
            self.start_button.setEnabled(False)

    def start_processing(self):
        """Start the audio processing pipeline."""
        if not self.selected_file:
            return

        # Disable UI during processing
        self.start_button.setEnabled(False)
        self.drop_zone.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_label.setVisible(True)
        self.progress_label.setText("Starting processing...")

        # Get options
        language = "zh" if self.language_combo.currentText() == "Chinese" else "en"
        pitch_shift = self.pitch_spin.value()
        skip_separation = self.skip_separation_check.isChecked()
        skip_transcription = self.skip_transcription_check.isChecked()
        preload_pitches = self.preload_pitches_check.isChecked()
        output_dir = self.output_edit.text() or None

        # Create and start processing thread
        self.processing_thread = ProcessingThread(
            self.selected_file,
            language,
            pitch_shift,
            skip_separation,
            skip_transcription,
            preload_pitches,
            output_dir,
            self.vocal_remover_path,
            self.whisper_model,
            self.whisper_cpp_path,
        )
        self.processing_thread.progress.connect(self.on_progress)
        self.processing_thread.error.connect(self.on_error)
        self.processing_thread.finished.connect(self.on_finished)
        self.processing_thread.start()

    def on_progress(self, message: str):
        """Handle progress updates."""
        self.progress_label.setText(message)

    def on_error(self, message: str):
        """Handle error messages."""
        self.progress_bar.setVisible(False)
        self.progress_label.setText(f"❌ Error: {message}")
        self.progress_label.setStyleSheet("font-size: 12px; color: #f44336;")
        self.start_button.setEnabled(True)
        self.drop_zone.setEnabled(True)

    def reset_ui(self):
        """Reset the UI to initial state for processing another file."""
        self.progress_bar.setVisible(False)
        self.progress_label.setText("")
        self.progress_label.setStyleSheet("font-size: 12px; color: #666;")
        self.progress_label.setVisible(False)
        self.start_button.setEnabled(bool(self.selected_file))
        self.drop_zone.setEnabled(True)

        # Reset drop zone label
        if self.selected_file:
            self.drop_zone.label.setText(f"✓ {os.path.basename(self.selected_file)}")
            self.drop_zone.label.setStyleSheet("font-size: 16px; color: #4CAF50; font-weight: bold; border: none;")
        else:
            self.drop_zone.label.setText("🎵 Drag & Drop Audio File Here 🎵")
            self.drop_zone.label.setStyleSheet("font-size: 18px; color: #666; border: none;")

    def on_finished(self, instrumental_path: str, vocals_path: str, transcription):
        """Handle processing completion and launch player."""
        self.progress_bar.setVisible(False)
        self.progress_label.setText("✓ Launching player...")
        self.progress_label.setStyleSheet("font-size: 12px; color: #4CAF50;")

        # Hide the launcher window
        self.hide()

        try:
            # Launch the Qt player
            from src.qt_player import run_qt_player

            pitch_shift = self.pitch_spin.value()
            preload_pitches = self.preload_pitches_check.isChecked()

            # Launch Qt player (this will block until player closes)
            run_qt_player(
                instrumental_path,
                vocals_path,
                transcription,
                pitch_shift=pitch_shift,
                preload_pitches=preload_pitches,
            )

            # Clean up temp directory
            from src.utils import cleanup_temp_dir

            # Find temp directory (assume it's in /tmp)
            temp_dir = os.path.join(os.path.dirname(instrumental_path), "..", "temp")
            if os.path.exists(temp_dir):
                cleanup_temp_dir(temp_dir)

        except Exception as e:
            self.progress_label.setText(f"❌ Player error: {str(e)}")
            self.progress_label.setStyleSheet("font-size: 12px; color: #f44336;")
            self.show()
            self.start_button.setEnabled(True)
            self.drop_zone.setEnabled(True)
            return

        # Reset UI and show the launcher again for another session
        self.reset_ui()
        self.show()

    def closeEvent(self, event):  # noqa: N802
        """Handle launcher window close event."""
        # When launcher is closed, quit the entire application
        QApplication.instance().quit()
        event.accept()


def run_launcher(vocal_remover_path=None, whisper_cpp_path=None, whisper_model=None):
    """Run the GUI launcher."""
    app = QApplication(sys.argv)

    # Set application style
    app.setStyle("Fusion")

    # Don't quit when last window closes (allows returning to launcher after player closes)
    app.setQuitOnLastWindowClosed(False)

    window = LauncherWindow(vocal_remover_path, whisper_cpp_path, whisper_model)
    window.show()

    sys.exit(app.exec())
