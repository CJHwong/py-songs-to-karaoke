#!/usr/bin/env python3
"""
Test cases for transcription.py module
"""

import json
import unittest.mock as mock

import pytest

from transcription import Transcription, TranscriptionProcessor


class TestTranscription:
    """Test cases for the Transcription class"""

    @pytest.fixture
    def sample_transcription(self):
        """Create a sample transcription object with predefined segments"""
        transcription = Transcription()
        transcription.segments = [
            {"start": 0.0, "end": 2.5, "text": "This is segment one"},
            {"start": 2.5, "end": 5.0, "text": "This is segment two"},
            {"start": 5.0, "end": 7.5, "text": "This is segment three"},
            {"start": 7.5, "end": 10.0, "text": "This is segment four"},
        ]
        return transcription

    def test_load_from_srt(self):
        """Test loading transcription from SRT format"""
        # Setup
        srt_content = """1
00:00:01,000 --> 00:00:02,500
This is segment one

2
00:00:02,500 --> 00:00:05,000
This is segment two
"""
        mock_open = mock.mock_open(read_data=srt_content)

        # Execute
        with mock.patch("builtins.open", mock_open):
            transcription = Transcription()
            result = transcription.load_from_srt("fake_path.srt")

        # Assert
        assert result is not None
        assert len(transcription.segments) == 2
        assert transcription.segments[0]["text"] == "This is segment one"
        assert transcription.segments[1]["start"] == 2.5

    def test_load_from_srt_error(self):
        """Test error handling when loading from SRT file"""
        # Setup
        mock_open = mock.mock_open()
        mock_open.side_effect = Exception("File not found")

        # Execute
        with mock.patch("builtins.open", mock_open):
            transcription = Transcription()
            result = transcription.load_from_srt("nonexistent_file.srt")

        # Assert
        assert result is None

    def test_load_from_srt_invalid_format(self):
        """Test loading transcription from invalid SRT format"""
        # Setup - Invalid format missing timestamps
        srt_content = """1
This is segment one without timestamp

2
00:00:02,500 --> 00:00:05,000
This is segment two
"""
        mock_open = mock.mock_open(read_data=srt_content)

        # Execute
        with mock.patch("builtins.open", mock_open):
            transcription = Transcription()
            result = transcription.load_from_srt("invalid_format.srt")

        # Assert
        assert result is not None
        assert len(transcription.segments) == 1  # Only the valid segment should be loaded

    def test_parse_timestamp(self):
        """Test parsing SRT timestamp format"""
        # Setup
        transcription = Transcription()

        # Execute and Assert
        assert transcription._parse_timestamp("00:00:01,500") == 1.5
        assert transcription._parse_timestamp("01:30:00,000") == 5400.0
        assert transcription._parse_timestamp("00:01:30,250") == 90.25

    def test_parse_timestamp_invalid(self):
        """Test parsing invalid timestamp format"""
        # Setup
        transcription = Transcription()

        # Execute and Assert
        assert transcription._parse_timestamp("00:00") == 0.0  # Invalid format returns 0.0

    @mock.patch("json.load")
    def test_load_from_file(self, mock_json_load):
        """Test loading transcription from JSON file"""
        # Setup
        mock_json_load.return_value = {
            "segments": [
                {"start": 0.0, "end": 2.5, "text": "This is segment one"},
                {"start": 2.5, "end": 5.0, "text": "This is segment two"},
            ]
        }
        mock_open = mock.mock_open()

        # Execute
        with mock.patch("builtins.open", mock_open):
            transcription = Transcription()
            result = transcription.load_from_file("fake_path.json")

        # Assert
        assert result is not None
        assert len(transcription.segments) == 2
        assert transcription.segments[1]["text"] == "This is segment two"

    @mock.patch("json.load")
    def test_load_from_file_flat_format(self, mock_json_load):
        """Test loading transcription from JSON file with flat format (no segments key)"""
        # Setup
        mock_json_load.return_value = [
            {"start": 0.0, "end": 2.5, "text": "This is segment one"},
            {"start": 2.5, "end": 5.0, "text": "This is segment two"},
        ]
        mock_open = mock.mock_open()

        # Execute
        with mock.patch("builtins.open", mock_open):
            transcription = Transcription()
            result = transcription.load_from_file("fake_path.json")

        # Assert
        assert result is not None
        assert len(transcription.segments) == 2

    @mock.patch("json.load")
    def test_load_from_file_error(self, mock_json_load):
        """Test error handling when loading from JSON file"""
        # Setup
        mock_json_load.side_effect = json.JSONDecodeError("Invalid JSON", "", 0)
        mock_open = mock.mock_open()

        # Execute
        with mock.patch("builtins.open", mock_open):
            transcription = Transcription()
            result = transcription.load_from_file("invalid.json")

        # Assert
        assert result is None

    @mock.patch("json.dump")
    def test_save_to_file(self, mock_json_dump):
        """Test saving transcription to JSON file"""
        # Setup
        transcription = Transcription()
        transcription.segments = [
            {"start": 0.0, "end": 2.5, "text": "This is segment one"},
            {"start": 2.5, "end": 5.0, "text": "This is segment two"},
        ]
        mock_open = mock.mock_open()

        # Execute
        with mock.patch("builtins.open", mock_open):
            result = transcription.save_to_file("output.json")

        # Assert
        assert result is True
        mock_open.assert_called_once_with("output.json", "w")
        mock_json_dump.assert_called_once()

    @mock.patch("json.dump")
    def test_save_to_file_error(self, mock_json_dump):
        """Test error handling when saving to JSON file"""
        # Setup
        transcription = Transcription()
        mock_open = mock.mock_open()
        mock_json_dump.side_effect = Exception("Permission denied")

        # Execute
        with mock.patch("builtins.open", mock_open):
            result = transcription.save_to_file("output.json")

        # Assert
        assert result is False

    def test_get_text_at_time(self, sample_transcription):
        """Test getting text at a specific time"""
        # Execute and Assert
        assert sample_transcription.get_text_at_time(1.0) == "This is segment one"
        assert sample_transcription.get_text_at_time(3.0) == "This is segment two"
        assert sample_transcription.get_text_at_time(11.0) == ""  # Outside any segment

    def test_get_segments_around_time(self, sample_transcription):
        """Test getting segments around a specific time"""
        # Execute
        segments_at_3 = sample_transcription.get_segments_around_time(3.0, before=1, after=1)

        # Assert
        assert len(segments_at_3) == 3
        assert segments_at_3[0]["text"] == "This is segment one"
        assert segments_at_3[1]["text"] == "This is segment two"
        assert segments_at_3[1]["active"] is True

        # Test edge case at beginning
        segments_at_start = sample_transcription.get_segments_around_time(0.5, before=1, after=1)
        assert len(segments_at_start) == 2
        assert segments_at_start[0]["active"] is True

        # Test edge case at end
        segments_at_end = sample_transcription.get_segments_around_time(9.0, before=1, after=1)
        assert len(segments_at_end) == 2
        assert segments_at_end[1]["active"] is True

        # Test time not inside any segment but between segments
        segments_between = sample_transcription.get_segments_around_time(11.0, before=1, after=1)
        assert len(segments_between) <= 2
        assert all(not segment.get("active", False) for segment in segments_between)

    def test_get_segments_around_time_empty(self):
        """Test getting segments around a time with empty segments list"""
        # Setup
        transcription = Transcription()  # Empty segments list

        # Execute
        result = transcription.get_segments_around_time(1.0)

        # Assert
        assert result == []

    def test_get_segments_around_time_upcoming(self, sample_transcription):
        """Test getting segments when current time is before the first segment"""
        # Execute - Get segments when time is -1.0 (before first segment)
        result = sample_transcription.get_segments_around_time(-1.0, before=1, after=1)

        # Assert
        assert len(result) > 0
        assert result[0]["text"] == "This is segment one"
        assert result[0]["active"] is False  # Not active because time is before segment


class _FakeSegment:
    """Minimal stand-in for a pywhispercpp segment."""

    def __init__(self, t0: int, t1: int, text: str) -> None:
        self.t0 = t0
        self.t1 = t1
        self.text = text


class _FakeModel:
    """Minimal stand-in for pywhispercpp's Model."""

    instances = []

    def __init__(self, model_path, **kwargs) -> None:
        self.model_path = model_path
        self.kwargs = kwargs
        self.transcribe_calls = []
        _FakeModel.instances.append(self)

    def transcribe(self, audio, **kwargs):
        self.transcribe_calls.append((audio, kwargs))
        return [_FakeSegment(0, 250, " Hello world "), _FakeSegment(250, 500, "Second line")]


class TestTranscriptionProcessor:
    """Test cases for the pywhispercpp-backed TranscriptionProcessor."""

    @pytest.fixture(autouse=True)
    def reset_fake_model(self):
        _FakeModel.instances = []
        yield

    @pytest.fixture
    def patch_model(self, monkeypatch):
        monkeypatch.setattr("transcription.Model", _FakeModel)
        return _FakeModel

    def test_transcribe_success(self, tmp_path, patch_model):
        audio_path = tmp_path / "audio.wav"
        audio_path.write_bytes(b"fake audio")
        output_dir = tmp_path / "output"

        processor = TranscriptionProcessor("tiny.en")
        result = processor.transcribe(str(audio_path), language="en", output_dir=str(output_dir))

        assert result is not None
        assert result.segments == [
            {"start": 0.0, "end": 2.5, "text": "Hello world"},
            {"start": 2.5, "end": 5.0, "text": "Second line"},
        ]

        srt_path = output_dir / "transcription.srt"
        assert srt_path.exists()
        srt_text = srt_path.read_text(encoding="utf-8")
        assert "00:00:00,000 --> 00:00:02,500" in srt_text
        assert "00:00:02,500 --> 00:00:05,000" in srt_text
        assert "Hello world" in srt_text

        assert len(_FakeModel.instances) == 1
        _, kwargs = _FakeModel.instances[0].transcribe_calls[0]
        assert kwargs["language"] == "en"
        assert kwargs["max_len"] == 60
        assert kwargs["split_on_word"] is True
        assert kwargs["initial_prompt"]

    def test_transcribe_chinese_uses_short_segments(self, tmp_path, patch_model):
        audio_path = tmp_path / "audio.wav"
        audio_path.write_bytes(b"fake audio")

        processor = TranscriptionProcessor("tiny")
        result = processor.transcribe(str(audio_path), language="zh", output_dir=str(tmp_path))

        assert result is not None
        _, kwargs = _FakeModel.instances[0].transcribe_calls[0]
        assert kwargs["language"] == "zh"
        assert kwargs["max_len"] == 16

    def test_unsupported_language_falls_back_to_english(self, tmp_path, patch_model):
        audio_path = tmp_path / "audio.wav"
        audio_path.write_bytes(b"fake audio")

        processor = TranscriptionProcessor("tiny.en")
        result = processor.transcribe(str(audio_path), language="fr", output_dir=str(tmp_path))

        assert result is not None
        _, kwargs = _FakeModel.instances[0].transcribe_calls[0]
        assert kwargs["language"] == "en"

    def test_missing_audio_returns_none(self, tmp_path, patch_model):
        processor = TranscriptionProcessor("tiny.en")
        result = processor.transcribe(str(tmp_path / "missing.wav"), language="en")

        assert result is None
        assert _FakeModel.instances == []

    def test_model_error_returns_none(self, tmp_path, monkeypatch):
        audio_path = tmp_path / "audio.wav"
        audio_path.write_bytes(b"fake audio")

        def broken_model(*args, **kwargs):
            raise RuntimeError("model failed to load")

        monkeypatch.setattr("transcription.Model", broken_model)
        processor = TranscriptionProcessor("tiny.en")
        result = processor.transcribe(str(audio_path), language="en", output_dir=str(tmp_path))

        assert result is None

    def test_missing_pywhispercpp_returns_none(self, tmp_path, monkeypatch):
        audio_path = tmp_path / "audio.wav"
        audio_path.write_bytes(b"fake audio")

        monkeypatch.setattr("transcription.Model", None)
        processor = TranscriptionProcessor("tiny.en")
        result = processor.transcribe(str(audio_path), language="en")

        assert result is None

    def test_absolute_model_path_is_used(self, tmp_path, monkeypatch):
        audio_path = tmp_path / "audio.wav"
        audio_path.write_bytes(b"fake audio")
        model_path = tmp_path / "custom-model.bin"
        model_path.write_bytes(b"fake model")

        monkeypatch.setattr("transcription.Model", _FakeModel)
        processor = TranscriptionProcessor(str(model_path))
        processor.transcribe(str(audio_path), language="en", output_dir=str(tmp_path))

        assert _FakeModel.instances[0].model_path == str(model_path)

    def test_model_dir_resolves_local_file(self, tmp_path, monkeypatch):
        audio_path = tmp_path / "audio.wav"
        audio_path.write_bytes(b"fake audio")
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        (model_dir / "ggml-tiny.en.bin").write_bytes(b"fake model")

        monkeypatch.setattr("transcription.Model", _FakeModel)
        processor = TranscriptionProcessor("tiny.en", model_dir=str(model_dir))
        processor.transcribe(str(audio_path), language="en", output_dir=str(tmp_path))

        assert _FakeModel.instances[0].model_path == str(model_dir / "ggml-tiny.en.bin")

    def test_missing_absolute_model_returns_none(self, tmp_path, monkeypatch):
        audio_path = tmp_path / "audio.wav"
        audio_path.write_bytes(b"fake audio")

        monkeypatch.setattr("transcription.Model", _FakeModel)
        processor = TranscriptionProcessor(str(tmp_path / "nope.bin"))
        result = processor.transcribe(str(audio_path), language="en", output_dir=str(tmp_path))

        assert result is None

    def test_format_timestamp(self):
        assert TranscriptionProcessor._format_timestamp(0) == "00:00:00,000"
        assert TranscriptionProcessor._format_timestamp(2.5) == "00:00:02,500"
        assert TranscriptionProcessor._format_timestamp(3661.25) == "01:01:01,250"
