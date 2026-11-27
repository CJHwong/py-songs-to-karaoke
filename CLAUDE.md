# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Songs to Karaoke is a Python tool that creates karaoke versions of songs with time-synchronized lyrics. It uses AI models for vocal separation (vocal-remover) and speech recognition (pywhispercpp) to automatically generate karaoke tracks with synchronized lyrics.

## Core Architecture

The project follows a pipeline architecture with three main processing stages:

1. **Audio Processing** (`src/audio.py`): Handles audio conversion and vocal separation
   - Converts input files to high-quality WAV (44.1kHz, 24-bit PCM stereo)
   - Separates vocals from instrumentals using external vocal-remover tool
   - Falls back to standard quality (16kHz) if high-quality conversion fails

2. **Transcription** (`src/transcription.py`): Manages lyrics transcription with timing
   - Runs pywhispercpp in-process with a GGML model name or an absolute `.bin` path
   - Uses language-specific prompts and max-length settings (16 chars for Chinese, 60 for English)
   - Writes `transcription.srt` for compatibility and builds `segments` with start/end timestamps
   - The `Transcription` class provides segment retrieval with context (before/after segments)

3. **Audio Manager** (`src/audio_manager.py`): Audio playback engine
   - Built on sounddevice for cross-platform audio streaming with low latency
   - Uses numpy arrays for efficient audio mixing of instrumental and vocals tracks
   - Implements thread-safe streaming callback for real-time audio processing
   - Handles pitch shifting with persistent caching and parallel pre-generation
   - Supports seeking to arbitrary positions in the audio stream
   - Provides clean API for playback control (play, pause, stop, seek, pitch, volume)
   - Decoupled from UI for flexibility

4. **Karaoke Player** (`src/qt_player.py`): Modern PyQt6 player UI
   - Built with PyQt6 for native desktop experience
   - Modern controls: play/pause button, vocals toggle, pitch slider
   - Timeline scrubber for navigation
   - Real-time lyrics display with synchronized highlighting
   - Keyboard shortcuts for quick control
   - Integrates with AudioManager for playback

5. **GUI Launcher** (`src/launcher.py`): Project management interface
   - Built with PyQt6 for cross-platform desktop GUI
   - Provides drag & drop file selection and visual option controls
   - Uses background threading to prevent UI blocking during processing
   - Integrates with existing processing pipeline and launches player automatically

## External Dependencies

This project uses one external tool that is not managed by pip/uv:

- **vocal-remover**: AI-based vocal separation. Path configured via `VOCAL_REMOVER_PATH` env var

Speech recognition runs in-process through `pywhispercpp`, which `uv sync` installs. The model is a pywhispercpp name or an absolute `.bin` path. The vocal-remover path is loaded from `.env` by `src/utils.py:get_env_path()`. The project fails gracefully if it is missing or invalid.

## Development Commands

### Environment Setup

```bash
# Install dependencies (includes dev dependencies)
uv sync

# Set up pre-commit hooks (ruff linting + formatting)
pre-commit install

# Configure external tools
cp .env.example .env
# Edit .env to set VOCAL_REMOVER_PATH
```

### Testing

```bash
# Run all tests
pytest

# Run tests with coverage report
pytest --cov=src

# Run specific test file
pytest tests/test_transcription.py

# Run specific test function
pytest tests/test_audio.py::test_convert_to_wav
```

### Linting and Formatting

```bash
# Run ruff linter with auto-fix
ruff check --fix

# Run ruff formatter
ruff format

# Check linting without fixing
ruff check
```

### Running the Application

#### GUI Mode (Recommended)

```bash
# Launch the graphical user interface
uv run main.py --gui
```

The GUI provides:
- Drag & drop file selection for audio files (MP3, WAV, FLAC, M4A, OGG, etc.)
- Visual controls for all options (language, pitch shift, skip flags, output directory)
- Progress indication during processing
- Automatic player launch when ready

#### CLI Mode

```bash
# Basic usage (processes audio, separates vocals, transcribes, then plays)
uv run main.py path/to/song.mp3

# With Chinese language support
uv run main.py song.mp3 --language zh

# With pitch shift for different vocal range (e.g., +3 semitones for male→female)
uv run main.py song.mp3 --pitch 3

# Skip vocal separation (use original audio)
uv run main.py song.mp3 --skip-separation

# Skip transcription (load existing transcription file)
uv run main.py song.mp3 --skip-transcription

# Custom output directory
uv run main.py song.mp3 --output ./my-karaoke-output
```

## Key Implementation Details

### Audio Processing Pipeline (main.py:24-177)

The main flow checks for existing output files to avoid redundant processing:
- If instrumental, vocals, and transcription files all exist, it loads them directly
- Otherwise, it runs the full pipeline: convert → separate → transcribe → play
- Temporary WAV files are stored in a temp directory, cleaned up on exit
- Final output (Instruments.wav, Vocals.wav, transcription.json) goes to project directory

### Transcription State Management

The `Transcription` class uses segment-based time indexing:
- `get_text_at_time(time)` returns the active text for a given timestamp
- `get_segments_around_time(time, before=2, after=2)` provides context segments for scrolling display
- Segments include `start`, `end`, `text`, `active` (boolean), and `index` (position)

### Speech Recognition (src/transcription.py)

`TranscriptionProcessor` runs pywhispercpp in-process:
- Accepts a pywhispercpp model name or an absolute `.bin` path
- Applies language prompts and max segment length (16 chars for Chinese, 60 for English)
- Converts segments (`t0`, `t1` in centiseconds) to seconds
- Writes `transcription.srt` for compatibility and returns the `Transcription` object

`scripts/whisper.sh` is the legacy whisper.cpp wrapper. It is no longer wired into the pipeline.

### Player Controls (src/qt_player.py)

The Qt player provides both GUI controls and keyboard shortcuts:

**GUI Controls:**
- Play/Pause button: Start or pause playback
- Vocals toggle button: Show vocals on/off status
- Pitch slider: Adjust pitch from -12 to +12 semitones with live preview
- Timeline scrubber: Visual progress indicator with click-to-seek functionality
- Time display: Current time / Total duration

**Keyboard Shortcuts:**
- SPACE: Play/Pause
- V: Toggle vocals on/off
- UP/DOWN arrows: Increase/decrease pitch by 1 semitone (range: -12 to +12)
- ESC: Quit

**Lyrics Display:**
- Auto-scrolling synchronized lyrics
- Current line highlighted in blue and enlarged
- Previous/next lines shown in context with dimmed color
- HTML-formatted for better readability

### Pitch Shifting (src/audio_manager.py)

The audio manager includes real-time pitch shifting capabilities with intelligent pre-generation:

**Core Technology:**
- Uses `pyrubberband` (Rubber Band audio library) for fast, high-quality pitch shifting
- Much faster than librosa (~10-20x speedup) for processing full-length songs
- Supports both mono and stereo audio processing
- Depends on `rubberband-cli` being installed on the system (installed automatically with pyrubberband)

**Pre-Generation System:**
- By default, common pitch shifts (-3 to +3 semitones) are pre-generated during audio loading
- Uses `ProcessPoolExecutor` for parallel processing across all CPU cores
- Pre-generation function at module level (`_pitch_shift_worker`) for multiprocessing compatibility
- Progress displayed during pre-generation with completion count
- Pre-generation can be disabled with `--no-preload-pitches` CLI flag

**Persistent Cache:**
- Pitch-shifted files are stored in `{song_directory}/{song_name}_pitch_cache/`
- Cache persists across sessions - only generates missing variations
- On subsequent runs, cached files load instantly (no regeneration needed)
- Cache includes both instrumental and vocal tracks for each pitch shift
- Example: `my-song/my-song_pitch_cache/my-song_Instruments_pitch_+3.wav`

**Runtime Behavior:**
- Changes can be made during playback; playback continues from the current position after processing
  - sounddevice supports seeking, so the audio manager restores the playback position after pitch change
- Cached pitches (both pre-generated and previously used) switch **instantly**
- Non-cached pitches take 1-2 seconds to process on first use, then cached for future use
- Both instrumental and vocal tracks are pitch-shifted together
- UI displays current pitch shift with color coding (green for positive, orange for negative)
- Cache files remain on disk for future sessions (not deleted on exit)

**Performance:**
- Pre-generation on 8-core CPU: ~5-7 seconds for 6 pitch variations (2 tracks × 6 pitches each)
- Sequential processing would take ~1-2 minutes, so parallelization provides ~10x speedup
- Switching between cached pitches: < 1 second (instant)
- Subsequent sessions: instant loading from cache (no regeneration)

### UI Architecture

The application uses PyQt6 for all user interfaces:
- **Launcher** (`src/launcher.py`): Initial file selection and configuration
- **Player** (`src/qt_player.py`): Playback interface with controls and lyrics
- **Audio Manager** (`src/audio_manager.py`): Backend audio engine using sounddevice for streaming

This separation allows for:
- Clean architecture with decoupled UI and audio logic
- Reusable audio engine for different UI implementations
- Native look and feel across platforms (Fusion style)
- Modern controls and better user experience
- Full seeking support with sounddevice streaming backend

## Testing Strategy

Tests use pytest with unittest.mock for external dependencies:
- `test_audio.py`: Mocks ffmpeg and subprocess calls to vocal-remover
- `test_transcription.py`: Mocks the pywhispercpp `Model` and covers SRT output
- `test_utils.py`: Tests utility functions with temporary directories

When adding new features, mock the pywhispercpp `Model` and external processes (ffmpeg, vocal-remover) to avoid requiring these tools in CI/test environments.

## Common Patterns

### Error Handling

Functions return `None`, `False`, or empty tuples on failure and print descriptive error messages to stdout. The main script checks return values and exits with code 1 on critical failures.

### Path Handling

All paths use `os.path` for cross-platform compatibility. User home directory expansion (`~`) is handled by `utils.get_env_path()`.

### File Existence Checks

The codebase frequently checks if output files already exist before regenerating them, allowing users to resume processing or skip expensive steps like transcription.

## Ruff Configuration

The project uses ruff for linting and formatting with these key settings (pyproject.toml:38-59):
- Line length: 120 characters
- Target: Python 3.8+
- Enabled rules: Pyflakes (F), pycodestyle (E), isort (I), pep8-naming (N), pyupgrade (UP), flake8-bugbear (B), flake8-comprehensions (C4)
- Double quotes for strings, 4-space indentation

## Pre-commit Hooks

The project uses pre-commit with:
- Standard hooks: trailing-whitespace, end-of-file-fixer, check-yaml, check-toml, debug-statements, detect-private-key
- Ruff linter with auto-fix
- Ruff formatter

Hooks run automatically on `git commit`. To run manually: `pre-commit run --all-files`
