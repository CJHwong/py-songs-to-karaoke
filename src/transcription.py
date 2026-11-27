#!/usr/bin/env python3
"""Transcription module for handling transcription results with timestamps."""

import json
import os
import re
from typing import Any, Dict, List, Optional, Self

try:
    from pywhispercpp.model import Model
except ImportError:  # pragma: no cover - only when the optional import is missing
    Model = None


class Transcription:
    """Class to handle transcription results with timestamps."""

    def __init__(self) -> None:
        """Initialize an empty transcription object."""
        self.segments: List[Dict[str, Any]] = []  # List of segments with start_time, end_time, text

    def load_from_srt(self, srt_file_path: str) -> Optional[Self]:
        """Load transcription from a SRT subtitle file created by whisper-cli.

        Args:
            srt_file_path: Path to the SRT file

        Returns:
            Self if loaded successfully, None otherwise
        """
        self.segments = []

        try:
            with open(srt_file_path, encoding="utf-8") as f:
                content = f.read()

            # Split the content by subtitle entries
            subtitle_blocks = re.split(r"\n\s*\n", content.strip())

            for block in subtitle_blocks:
                lines = block.strip().split("\n")
                if len(lines) >= 3:  # Each block should have at least 3 lines
                    # Parse the timestamp line (format: 00:00:00,000 --> 00:00:00,000)
                    timestamps = lines[1]
                    time_parts = timestamps.split(" --> ")
                    if len(time_parts) == 2:
                        start_time = self._parse_timestamp(time_parts[0])
                        end_time = self._parse_timestamp(time_parts[1])

                        # Join the remaining lines as the subtitle text
                        text = " ".join(lines[2:])

                        self.segments.append({"start": start_time, "end": end_time, "text": text})

            print(f"Loaded {len(self.segments)} transcript segments from {srt_file_path}")
            return self
        except Exception as e:
            print(f"Error loading transcription from SRT file {srt_file_path}: {e}")
            return None

    def _parse_timestamp(self, timestamp: str) -> float:
        """Convert SRT timestamp format (00:00:00,000) to seconds.

        Args:
            timestamp: SRT format timestamp string

        Returns:
            Timestamp in seconds as a float
        """
        timestamp = timestamp.replace(",", ".")  # Replace comma with dot for float parsing
        parts = timestamp.split(":")
        if len(parts) == 3:
            hours = float(parts[0])
            minutes = float(parts[1])
            seconds = float(parts[2])
            return hours * 3600 + minutes * 60 + seconds
        return 0.0

    def load_from_file(self, file_path: str) -> Optional[Self]:
        """Load transcription from a JSON file.

        Args:
            file_path: Path to the JSON file

        Returns:
            Self if loaded successfully, None otherwise
        """
        try:
            with open(file_path) as f:
                data = json.load(f)
                if "segments" in data:
                    self.segments = data["segments"]
                else:
                    self.segments = data
            return self
        except Exception as e:
            print(f"Error loading transcription from {file_path}: {e}")
            return None

    def save_to_file(self, file_path: str) -> bool:
        """Save transcription to a JSON file.

        Args:
            file_path: Path where the JSON file should be saved

        Returns:
            True if saved successfully, False otherwise
        """
        try:
            with open(file_path, "w") as f:
                json.dump({"segments": self.segments}, f, indent=2)
            return True
        except Exception as e:
            print(f"Error saving transcription to {file_path}: {e}")
            return False

    def get_text_at_time(self, current_time: float) -> str:
        """Get the text at the given time.

        Args:
            current_time: Timestamp in seconds

        Returns:
            Text of the segment active at the given time, or empty string if none
        """
        for segment in self.segments:
            if segment["start"] <= current_time <= segment["end"]:
                return segment["text"]
        return ""

    def get_segments_around_time(self, current_time: float, before: int = 2, after: int = 2) -> List[Dict[str, Any]]:
        """Get segments around the current time including past and future segments.

        Args:
            current_time: Timestamp in seconds
            before: Number of segments before the current one to include
            after: Number of segments after the current one to include

        Returns:
            List of segments with additional metadata (active status, index)
        """
        current_segment_idx = None

        # Find the current segment first
        for i, segment in enumerate(self.segments):
            if segment["start"] <= current_time <= segment["end"]:
                current_segment_idx = i
                break

        if current_segment_idx is None:
            # If no current segment found, find the closest upcoming segment
            upcoming = [(i, s) for i, s in enumerate(self.segments) if s["start"] > current_time]
            if upcoming:
                current_segment_idx = min(upcoming, key=lambda x: x[1]["start"])[0]
            else:
                # If no upcoming segment, use the last segment
                current_segment_idx = len(self.segments) - 1 if self.segments else None

        if current_segment_idx is None:
            return []

        # Calculate the range of segments to return
        start_idx = max(0, current_segment_idx - before)
        end_idx = min(len(self.segments) - 1, current_segment_idx + after)

        # Return segments with their index and active status
        result = []
        for i in range(start_idx, end_idx + 1):
            segment = self.segments[i].copy()
            segment["active"] = i == current_segment_idx and segment["start"] <= current_time <= segment["end"]
            segment["index"] = i
            result.append(segment)

        return result


class TranscriptionProcessor:
    """Transcribe audio in-process with pywhispercpp."""

    SUPPORTED_LANGUAGES = ("en", "zh")

    # Language-specific prompts and max segment length, carried over from whisper.sh.
    PROMPTS = {
        "en": "This is a song transcription. Lyrics should be poetic and structured.",
        "zh": "這是歌曲轉錄，歌詞應該具有詩意和結構性。",
    }
    MAX_LENGTH = {"en": 60, "zh": 16}

    def __init__(self, model_name: str, model_dir: Optional[str] = None) -> None:
        """Initialize the transcription processor.

        Args:
            model_name: pywhispercpp model name (for example "large-v3-turbo") or
                an absolute path to a GGML .bin file.
            model_dir: Optional directory used to resolve a local model file.
        """
        self.model_name = model_name
        self.model_dir = model_dir

    def _resolve_model_path(self) -> str:
        """Resolve a local model file when one exists, else return the model name."""
        if os.path.isabs(self.model_name):
            if not os.path.exists(self.model_name):
                raise FileNotFoundError(f"Model file not found: {self.model_name}")
            return self.model_name

        if self.model_dir:
            candidates = [
                os.path.join(self.model_dir, self.model_name),
                os.path.join(self.model_dir, f"ggml-{self.model_name}.bin"),
            ]
            for candidate in candidates:
                if os.path.exists(candidate):
                    return candidate

        # pywhispercpp downloads a named model on first use.
        return self.model_name

    @staticmethod
    def _format_timestamp(seconds: float) -> str:
        """Format seconds as an SRT timestamp (HH:MM:SS,mmm)."""
        total_ms = max(0, int(round(seconds * 1000)))
        hours, remainder = divmod(total_ms, 3_600_000)
        minutes, remainder = divmod(remainder, 60_000)
        secs, millis = divmod(remainder, 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

    @classmethod
    def _write_srt(cls, segments: List[Dict[str, Any]], srt_path: str) -> None:
        """Write segments as an SRT file in the whisper-cli format."""
        blocks = []
        for index, segment in enumerate(segments, start=1):
            blocks.append(
                f"{index}\n"
                f"{cls._format_timestamp(segment['start'])} --> {cls._format_timestamp(segment['end'])}\n"
                f"{segment['text']}\n"
            )
        with open(srt_path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(blocks))

    def transcribe(
        self, audio_path: str, language: str = "en", output_dir: Optional[str] = None
    ) -> Optional[Transcription]:
        """Transcribe an audio file with pywhispercpp.

        Args:
            audio_path: Path to the audio file to transcribe.
            language: Language code (en, zh).
            output_dir: Optional directory to save the SRT file.

        Returns:
            Transcription object if successful, None otherwise.
        """
        if Model is None:
            print("Error: pywhispercpp is not installed. Run: pip install pywhispercpp")
            return None

        if not os.path.exists(audio_path):
            print(f"Error: audio file not found at {audio_path}")
            return None

        if language not in self.SUPPORTED_LANGUAGES:
            print(f"Error: Language '{language}' not supported. Only 'en' and 'zh' are supported.")
            print("Defaulting to English (en)")
            language = "en"

        if not output_dir:
            output_dir = os.path.join(os.path.dirname(audio_path), "whisper_output")
        os.makedirs(output_dir, exist_ok=True)

        try:
            model_path = self._resolve_model_path()
            print(f"Loading model: {model_path}")
            model = Model(model_path, print_progress=False, print_realtime=False)

            print(f"Transcribing audio: {audio_path}")
            raw_segments = model.transcribe(
                str(audio_path),
                language=language,
                initial_prompt=self.PROMPTS[language],
                max_len=self.MAX_LENGTH[language],
                split_on_word=True,
            )

            segments = [
                {
                    "start": segment.t0 / 100.0,
                    "end": segment.t1 / 100.0,
                    "text": (segment.text or "").strip(),
                }
                for segment in raw_segments
            ]

            transcription = Transcription()
            transcription.segments = segments

            srt_path = os.path.join(output_dir, "transcription.srt")
            self._write_srt(segments, srt_path)
            print(f"Transcribed {len(segments)} segments. SRT saved to {srt_path}")
            return transcription
        except Exception as e:
            print(f"Error in transcription process: {e}")
            return None
