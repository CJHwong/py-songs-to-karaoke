import json
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

import main
from src.transcription import Transcription
from src.transcription_output import transcribe_song


def staged_result(audio, language, output_dir):
    result = Transcription()
    result.segments = [{"start": 0, "end": 1, "text": "test"}]
    (Path(output_dir) / "transcription.srt").write_text("new")
    return result


@pytest.mark.parametrize("outcome", ["success", "empty", "disk-full"])
def test_cli_preserves_other_songs_and_releases_scratch(tmp_path, monkeypatch, outcome):
    success = outcome == "success"
    shared = tmp_path / "whisper_output"
    shared.mkdir()
    sentinel = shared / "transcription.srt"
    sentinel.write_text("other song")
    track = tmp_path / "track.wav"
    track.touch()
    scratch = tmp_path / "own"
    scratch.mkdir()
    monkeypatch.setattr(sys, "argv", ["main", str(track), "--skip-separation", "--output", str(tmp_path)])
    monkeypatch.setattr(main, "create_temp_dir", lambda: str(scratch))
    monkeypatch.setattr(main, "AudioProcessor", Mock())
    processor = Mock()
    processor.transcribe.side_effect = staged_result
    if outcome == "empty":
        processor.transcribe.side_effect = None
        processor.transcribe.return_value = None
    elif outcome == "disk-full":
        monkeypatch.setattr("src.transcription_output.os.replace", Mock(side_effect=OSError("disk full")))
    monkeypatch.setattr(main, "TranscriptionProcessor", Mock(return_value=processor))
    for player in ("run_qt_player", "KaraokePlayer"):
        if hasattr(main, player):
            monkeypatch.setattr(main, player, Mock())
    assert main.main() == (0 if success else 1)
    assert not scratch.exists()
    assert not list(tmp_path.glob(".transcribe-*"))
    assert sentinel.read_text() == "other song"
    saved = tmp_path / "track_transcription.json"
    assert saved.exists() == success
    if success:
        assert json.loads(saved.read_text())["segments"][0]["text"] == "test"
        assert saved.with_suffix(".srt").read_text() == "new"


def test_failed_save_preserves_previous_results(tmp_path, monkeypatch):
    target = tmp_path / "track_transcription.json"
    target.write_text("previous")
    target.with_suffix(".srt").write_text("previous")
    monkeypatch.setattr(Transcription, "save_to_file", lambda *args: False)
    processor = Mock()
    processor.transcribe.side_effect = staged_result
    assert transcribe_song(processor, "track.wav", "en", str(target)) is None
    assert target.read_text() == target.with_suffix(".srt").read_text() == "previous"
    assert not list(tmp_path.glob(".transcribe-*"))
