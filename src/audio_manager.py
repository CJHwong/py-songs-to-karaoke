#!/usr/bin/env python3
"""Audio manager for handling playback with pitch shifting and seeking support."""

import os
import threading
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Optional

import numpy as np
import pyrubberband as pyrb
import sounddevice as sd
import soundfile as sf


def _pitch_shift_worker(args: tuple) -> tuple:
    """Worker function for parallel pitch shifting.

    Args:
        args: Tuple of (audio_path, pitch_semitones, output_path)

    Returns:
        Tuple of (pitch_semitones, output_path, success)
    """
    audio_path, pitch_semitones, output_path = args

    try:
        # Load audio
        y, sr = sf.read(audio_path, dtype="float32")

        # Apply pitch shift
        y_shifted = pyrb.pitch_shift(y, sr, pitch_semitones)

        # Save to output file
        sf.write(output_path, y_shifted, sr)

        return (pitch_semitones, output_path, True)
    except Exception:
        return (pitch_semitones, None, False)


class AudioManager:
    """Manages audio playback with pitch shifting, seeking, and volume control."""

    def __init__(self, pitch_shift: int = 0, preload_pitches: bool = True):
        """Initialize the audio manager.

        Args:
            pitch_shift: Initial pitch shift in semitones
            preload_pitches: Whether to pre-generate common pitch shifts
        """
        # Audio data
        self.instrumental_data: Optional[np.ndarray] = None
        self.vocals_data: Optional[np.ndarray] = None
        self.sample_rate: int = 44100
        self.instrumental_path: Optional[str] = None
        self.vocals_path: Optional[str] = None

        # Playback state
        self.playing = False
        self.vocals_enabled = False
        self.current_frame = 0
        self.total_frames = 0
        self.stream: Optional[sd.OutputStream] = None
        self.stream_lock = threading.Lock()

        # Volume control
        self.instrumental_volume = 1.0
        self.vocals_volume = 1.0

        # Pitch control
        self.pitch_shift = pitch_shift
        self.preload_pitches = preload_pitches
        self.cache_dir: Optional[str] = None
        self.pitch_shifted_files: dict = {}
        self.preload_range = range(-3, 4)  # -3 to +3 semitones

    def _setup_cache_directory(self, audio_path: str) -> None:
        """Set up persistent cache directory for pitch-shifted files."""
        if not self.cache_dir:
            audio_dir = os.path.dirname(audio_path)
            base_name = os.path.splitext(os.path.basename(audio_path))[0]
            if base_name.endswith("_Instruments"):
                base_name = base_name[:-12]
            self.cache_dir = os.path.join(audio_dir, f"{base_name}_pitch_cache")
            os.makedirs(self.cache_dir, exist_ok=True)
            print(f"Using pitch cache directory: {self.cache_dir}")

    def _preload_pitch_shifts(self, audio_paths: list, pitch_range: range) -> None:
        """Pre-generate pitch-shifted versions of audio using parallel processing."""
        tasks = []
        existing_count = 0

        for audio_path in audio_paths:
            for pitch in pitch_range:
                if pitch == 0:
                    continue
                cache_key = f"{audio_path}_{pitch}"
                output_path = os.path.join(
                    self.cache_dir, f"{os.path.splitext(os.path.basename(audio_path))[0]}_pitch{pitch:+d}.wav"
                )

                if os.path.exists(output_path):
                    self.pitch_shifted_files[cache_key] = output_path
                    existing_count += 1
                elif cache_key not in self.pitch_shifted_files:
                    tasks.append((audio_path, pitch, output_path))

        if existing_count > 0:
            print(f"✓ Found {existing_count} cached pitch shifts")

        if not tasks:
            print("✓ All pitch shifts already cached!")
            return

        num_tracks = len(audio_paths)
        num_pitches = len([p for p in pitch_range if p != 0])
        print(f"\nGenerating {len(tasks)} new pitch shifts ({num_pitches} pitches × {num_tracks} track(s))...")

        completed = 0
        max_workers = min(os.cpu_count() or 4, len(tasks))

        with ProcessPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(_pitch_shift_worker, task): task for task in tasks}

            for future in as_completed(futures):
                pitch_semitones, output_path, success = future.result()

                if success:
                    task = futures[future]
                    cache_key = f"{task[0]}_{pitch_semitones}"
                    self.pitch_shifted_files[cache_key] = output_path

                completed += 1
                print(f"  Progress: {completed}/{len(tasks)} pitch shifts completed", end="\r")

        print(f"\n✓ Generated {len(tasks)} new pitch shifts using {max_workers} CPU cores!")
        print(f"✓ Total cached: {len(self.pitch_shifted_files)} pitch shifts ready for instant switching")

    def _apply_pitch_shift(self, audio_path: str, pitch_semitones: int) -> Optional[str]:
        """Apply pitch shift to an audio file."""
        if pitch_semitones == 0:
            return audio_path

        cache_key = f"{audio_path}_{pitch_semitones}"
        if cache_key in self.pitch_shifted_files:
            return self.pitch_shifted_files[cache_key]

        try:
            print(f"Applying pitch shift of {pitch_semitones:+d} semitones to {os.path.basename(audio_path)}...")

            y, sr = sf.read(audio_path, dtype="float32")
            y_shifted = pyrb.pitch_shift(y, sr, pitch_semitones)

            output_path = os.path.join(
                self.cache_dir, f"{os.path.splitext(os.path.basename(audio_path))[0]}_pitch{pitch_semitones:+d}.wav"
            )
            sf.write(output_path, y_shifted, sr)

            self.pitch_shifted_files[cache_key] = output_path
            print(f"Pitch shifted to {self.pitch_shift:+d} semitones")
            return output_path

        except Exception as e:
            print(f"Error applying pitch shift: {e}")
            return None

    def _audio_callback(self, outdata, frames, time_info, status):
        """Callback function for audio streaming."""
        if status:
            print(f"Audio callback status: {status}")

        with self.stream_lock:
            if not self.playing or self.instrumental_data is None:
                outdata[:] = 0
                return

            # Calculate how many frames to read
            start_frame = self.current_frame
            end_frame = min(start_frame + frames, self.total_frames)
            frames_to_read = end_frame - start_frame

            if frames_to_read <= 0:
                # End of audio
                outdata[:] = 0
                self.playing = False
                return

            # Mix instrumental and vocals
            mix = self.instrumental_data[start_frame:end_frame] * self.instrumental_volume

            if self.vocals_enabled and self.vocals_data is not None:
                mix += self.vocals_data[start_frame:end_frame] * self.vocals_volume

            # Clip to prevent distortion
            mix = np.clip(mix, -1.0, 1.0)

            # Write to output
            outdata[:frames_to_read] = mix
            if frames_to_read < frames:
                outdata[frames_to_read:] = 0

            # Update position
            self.current_frame = end_frame

    def load_audio(self, instrumental_path: str, vocals_path: Optional[str] = None) -> bool:
        """Load audio files for playback."""
        try:
            self.instrumental_path = instrumental_path
            self.vocals_path = vocals_path

            self._setup_cache_directory(instrumental_path)

            instrumental_to_load = self._apply_pitch_shift(instrumental_path, self.pitch_shift)
            if not instrumental_to_load:
                return False

            print(f"Loading instrumental audio: {instrumental_path}")
            self.instrumental_data, self.sample_rate = sf.read(instrumental_to_load, dtype="float32")

            # Ensure stereo
            if self.instrumental_data.ndim == 1:
                self.instrumental_data = np.column_stack([self.instrumental_data, self.instrumental_data])

            if vocals_path and os.path.exists(vocals_path):
                vocals_to_load = self._apply_pitch_shift(vocals_path, self.pitch_shift)
                if vocals_to_load:
                    print(f"Loading vocals audio: {vocals_path}")
                    self.vocals_data, _ = sf.read(vocals_to_load, dtype="float32")

                    # Ensure stereo and same length
                    if self.vocals_data.ndim == 1:
                        self.vocals_data = np.column_stack([self.vocals_data, self.vocals_data])

                    # Pad or trim to match instrumental length
                    if len(self.vocals_data) < len(self.instrumental_data):
                        padding = len(self.instrumental_data) - len(self.vocals_data)
                        self.vocals_data = np.vstack([self.vocals_data, np.zeros((padding, 2), dtype=np.float32)])
                    elif len(self.vocals_data) > len(self.instrumental_data):
                        self.vocals_data = self.vocals_data[: len(self.instrumental_data)]
                else:
                    self.vocals_data = None
            else:
                self.vocals_data = None

            self.total_frames = len(self.instrumental_data)
            duration = self.total_frames / self.sample_rate
            print(f"Total song duration: {int(duration // 60):02d}:{int(duration % 60):02d}")

            if self.preload_pitches:
                print("\n" + "=" * 60)
                tracks_to_preload = [instrumental_path]
                if vocals_path and os.path.exists(vocals_path):
                    tracks_to_preload.append(vocals_path)
                self._preload_pitch_shifts(tracks_to_preload, self.preload_range)
                print("=" * 60 + "\n")

            return True

        except Exception as e:
            print(f"Error loading audio: {e}")
            return False

    def play(self) -> None:
        """Start playback."""
        if self.instrumental_data is None:
            return

        with self.stream_lock:
            self.playing = True

            if self.stream is None:
                self.stream = sd.OutputStream(
                    samplerate=self.sample_rate,
                    channels=2,
                    callback=self._audio_callback,
                    blocksize=2048,
                )
                self.stream.start()

    def pause(self) -> None:
        """Pause playback."""
        with self.stream_lock:
            self.playing = False

    def resume(self) -> None:
        """Resume playback."""
        with self.stream_lock:
            self.playing = True

    def stop(self) -> None:
        """Stop playback and reset position."""
        with self.stream_lock:
            self.playing = False
            self.current_frame = 0

    def seek(self, position_seconds: float) -> None:
        """Seek to a specific position in seconds."""
        if self.total_frames == 0:
            return

        with self.stream_lock:
            target_frame = int(position_seconds * self.sample_rate)
            self.current_frame = max(0, min(target_frame, self.total_frames))

    def toggle_vocals(self) -> None:
        """Toggle vocals on/off."""
        self.vocals_enabled = not self.vocals_enabled

    def set_instrumental_volume(self, volume: float) -> None:
        """Set instrumental volume (0.0 to 1.0)."""
        self.instrumental_volume = max(0.0, min(1.0, volume))

    def set_vocals_volume(self, volume: float) -> None:
        """Set vocals volume (0.0 to 1.0)."""
        self.vocals_volume = max(0.0, min(1.0, volume))

    def change_pitch(self, delta: int) -> bool:
        """Change pitch by delta semitones."""
        new_pitch = self.pitch_shift + delta

        if new_pitch < -12 or new_pitch > 12:
            print(f"Pitch shift limited to ±12 semitones (current: {self.pitch_shift:+d})")
            return False

        was_playing = self.playing
        current_position = self.get_position()

        # Stop current playback
        self.stop()
        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None

        self.pitch_shift = new_pitch

        instrumental_cache_key = f"{self.instrumental_path}_{new_pitch}"
        is_preloaded = instrumental_cache_key in self.pitch_shifted_files

        if is_preloaded:
            print(f"Switching to pitch {self.pitch_shift:+d} semitones (pre-loaded, instant)...")
        else:
            print(f"Processing pitch shift to {self.pitch_shift:+d} semitones (this may take a moment)...")

        if not self.instrumental_path or not self.load_audio(self.instrumental_path, self.vocals_path):
            print("Failed to reload audio with new pitch")
            return False

        # Restore position and playback state
        self.seek(current_position)

        if was_playing:
            self.play()
            print(f"Pitch changed to {self.pitch_shift:+d}. Playback continued from {current_position:.1f}s")
        else:
            print(f"Pitch changed to {self.pitch_shift:+d}.")

        return True

    def set_pitch(self, pitch: int) -> bool:
        """Set pitch to absolute value."""
        delta = pitch - self.pitch_shift
        return self.change_pitch(delta)

    def get_position(self) -> float:
        """Get current playback position in seconds."""
        with self.stream_lock:
            if self.sample_rate == 0:
                return 0.0
            return self.current_frame / self.sample_rate

    def get_duration(self) -> float:
        """Get total duration in seconds."""
        if self.sample_rate == 0:
            return 0.0
        return self.total_frames / self.sample_rate

    def is_playing(self) -> bool:
        """Check if audio is currently playing."""
        return self.playing

    def is_finished(self) -> bool:
        """Check if playback has finished."""
        return self.current_frame >= self.total_frames

    def quit(self) -> None:
        """Clean up resources."""
        with self.stream_lock:
            self.playing = False

        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None
