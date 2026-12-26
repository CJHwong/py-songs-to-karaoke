"""Publish only completed transcriptions, without reusing other songs' work files."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

from src.transcription import Transcription, TranscriptionProcessor


def transcribe_song(
    processor: TranscriptionProcessor, audio: str, language: str, transcription_file: str
) -> Transcription | None:
    destination = Path(transcription_file)
    # The processor uses a fixed SRT filename. Give each invocation its own
    # directory on the output volume so publishing never needs a partial copy.
    with TemporaryDirectory(prefix=".transcribe-", dir=destination.parent) as work:
        result = processor.transcribe(audio, language, output_dir=work)
        if not result or not result.segments:
            return None
        staged = Path(work) / "result.json"
        if not result.save_to_file(str(staged)):
            return None
        os.replace(staged, destination)
        subtitle = Path(work) / "transcription.srt"
        if subtitle.is_file():
            try:
                os.replace(subtitle, destination.with_suffix(".srt"))
            except OSError as exc:
                print(f"Warning: lyrics saved, but subtitle export failed: {exc}")
        return result
