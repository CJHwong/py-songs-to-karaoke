#!/usr/bin/env python3
"""
Test cases for player.py module - focusing on pitch shifting functionality
"""

import os
import tempfile
import unittest.mock as mock

import numpy as np
import pytest

from player import KaraokePlayer


class TestKaraokePlayerPitchShift:
    """Test cases for the KaraokePlayer pitch shifting functionality"""

    @pytest.fixture
    def mock_pygame(self):
        """Mock pygame to avoid GUI initialization in tests"""
        with mock.patch("player.pygame") as mock_pg:
            mock_pg.init.return_value = None
            mock_pg.mixer.init.return_value = None
            mock_pg.mixer.set_num_channels.return_value = None
            mock_pg.display.set_caption.return_value = None
            mock_pg.display.set_mode.return_value = mock.MagicMock()
            mock_pg.font.init.return_value = None
            yield mock_pg

    @pytest.fixture
    def player(self, mock_pygame):
        """Fixture to create a KaraokePlayer instance with mocked pygame"""
        with mock.patch("player.KaraokePlayer._setup_fonts"):
            return KaraokePlayer(pitch_shift=0)

    def test_player_initialization_default_pitch(self, mock_pygame):
        """Test player initializes with default pitch of 0"""
        with mock.patch("player.KaraokePlayer._setup_fonts"):
            player = KaraokePlayer()
            assert player.pitch_shift == 0

    def test_player_initialization_custom_pitch(self, mock_pygame):
        """Test player initializes with custom pitch value"""
        with mock.patch("player.KaraokePlayer._setup_fonts"):
            player = KaraokePlayer(pitch_shift=3)
            assert player.pitch_shift == 3

    @mock.patch("player.sf.read")
    @mock.patch("player.pyrb.pitch_shift")
    @mock.patch("player.sf.write")
    def test_apply_pitch_shift_zero_returns_original(self, mock_sf_write, mock_pitch_shift, mock_read, player):
        """Test that zero pitch shift returns the original file path"""
        audio_path = "/path/to/audio.wav"
        result = player._apply_pitch_shift(audio_path, 0)
        assert result == audio_path
        mock_read.assert_not_called()
        mock_pitch_shift.assert_not_called()

    @mock.patch("player.sf.read")
    @mock.patch("player.pyrb.pitch_shift")
    @mock.patch("player.sf.write")
    def test_apply_pitch_shift_mono_audio(self, mock_sf_write, mock_pitch_shift, mock_read, player):
        """Test pitch shift on mono audio"""
        audio_path = "/path/to/audio.wav"
        sample_rate = 44100
        # Simulate mono audio (1D array)
        audio_data = np.random.rand(44100).astype(np.float32)
        shifted_data = np.random.rand(44100).astype(np.float32)

        mock_read.return_value = (audio_data, sample_rate)
        mock_pitch_shift.return_value = shifted_data

        result = player._apply_pitch_shift(audio_path, 3)

        assert result is not None
        assert result.endswith("_pitch+3.wav")
        mock_read.assert_called_once_with(audio_path, dtype="float32")
        mock_pitch_shift.assert_called_once_with(audio_data, sample_rate, 3)
        mock_sf_write.assert_called_once()

    @mock.patch("player.sf.read")
    @mock.patch("player.pyrb.pitch_shift")
    @mock.patch("player.sf.write")
    def test_apply_pitch_shift_stereo_audio(self, mock_sf_write, mock_pitch_shift, mock_read, player):
        """Test pitch shift on stereo audio"""
        audio_path = "/path/to/audio.wav"
        sample_rate = 44100
        # Simulate stereo audio (n_samples, 2 channels)
        audio_data = np.random.rand(44100, 2).astype(np.float32)
        shifted_data = np.random.rand(44100, 2).astype(np.float32)

        mock_read.return_value = (audio_data, sample_rate)
        mock_pitch_shift.return_value = shifted_data

        result = player._apply_pitch_shift(audio_path, -2)

        assert result is not None
        assert result.endswith("_pitch-2.wav")
        mock_read.assert_called_once_with(audio_path, dtype="float32")
        mock_pitch_shift.assert_called_once_with(audio_data, sample_rate, -2)
        mock_sf_write.assert_called_once()

    @mock.patch("player.sf.read")
    def test_apply_pitch_shift_handles_error(self, mock_read, player):
        """Test pitch shift handles errors gracefully"""
        audio_path = "/path/to/audio.wav"
        mock_read.side_effect = Exception("Failed to load audio")

        result = player._apply_pitch_shift(audio_path, 3)

        assert result is None

    @mock.patch("player.sf.read")
    @mock.patch("player.pyrb.pitch_shift")
    @mock.patch("player.sf.write")
    def test_apply_pitch_shift_caching(self, mock_sf_write, mock_pitch_shift, mock_read, player):
        """Test that pitch-shifted files are cached"""
        audio_path = "/path/to/audio.wav"
        sample_rate = 44100
        audio_data = np.random.rand(44100).astype(np.float32)
        shifted_data = np.random.rand(44100).astype(np.float32)

        mock_read.return_value = (audio_data, sample_rate)
        mock_pitch_shift.return_value = shifted_data

        # First call should process
        result1 = player._apply_pitch_shift(audio_path, 3)
        assert mock_read.call_count == 1

        # Second call with same parameters should use cache
        result2 = player._apply_pitch_shift(audio_path, 3)
        assert result1 == result2
        assert mock_read.call_count == 1  # Should not load again

        # Different pitch should process again
        result3 = player._apply_pitch_shift(audio_path, 5)
        assert result3 is not None
        assert mock_read.call_count == 2

    @mock.patch.object(KaraokePlayer, "load_audio")
    def test_change_pitch_validates_range(self, mock_load_audio, player):
        """Test that change_pitch enforces pitch range limits"""
        player.pitch_shift = 10
        player.instrumental_path = "/path/to/audio.wav"

        # Try to exceed upper limit
        result = player.change_pitch(5)
        assert result is False
        mock_load_audio.assert_not_called()

        # Try to exceed lower limit
        player.pitch_shift = -10
        result = player.change_pitch(-5)
        assert result is False
        mock_load_audio.assert_not_called()

    @mock.patch.object(KaraokePlayer, "load_audio")
    @mock.patch("player.pygame.mixer.stop")
    @mock.patch("player.time.time")
    def test_change_pitch_updates_pitch_value(self, mock_time, mock_stop, mock_load_audio, player):
        """Test that change_pitch updates the pitch_shift value"""
        player.pitch_shift = 0
        player.instrumental_path = "/path/to/audio.wav"
        player.playing = False
        player.current_position = 0.0

        mock_load_audio.return_value = True
        mock_time.return_value = 100.0

        result = player.change_pitch(3)

        assert result is True
        assert player.pitch_shift == 3
        mock_load_audio.assert_called_once_with(player.instrumental_path, player.vocals_path)

    @mock.patch.object(KaraokePlayer, "load_audio")
    @mock.patch("player.pygame.mixer.stop")
    @mock.patch("player.time.time")
    def test_change_pitch_fails_without_audio_path(self, mock_time, mock_stop, mock_load_audio, player):
        """Test that change_pitch fails if no audio is loaded"""
        player.pitch_shift = 0
        player.instrumental_path = None

        result = player.change_pitch(3)

        assert result is False
        mock_load_audio.assert_not_called()

    def test_cleanup_temp_files(self, player):
        """Test that temporary pitch-shifted files are cleaned up"""
        # Create a real temporary directory for this test
        real_temp_dir = tempfile.mkdtemp(prefix="test_karaoke_")
        player.temp_dir = real_temp_dir

        # Create a dummy file in the temp directory
        test_file = os.path.join(real_temp_dir, "test.wav")
        with open(test_file, "w") as f:
            f.write("test")

        assert os.path.exists(real_temp_dir)
        assert os.path.exists(test_file)

        # Mock pygame to avoid actual pygame quit
        with mock.patch("player.pygame.mixer.quit"), mock.patch("player.pygame.quit"):
            player.quit()

        # Verify cleanup
        assert not os.path.exists(real_temp_dir)
        assert not os.path.exists(test_file)
