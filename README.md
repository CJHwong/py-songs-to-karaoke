# Songs to Karaoke

A Python tool to create karaoke versions of songs with time-synchronized lyrics.

## Overview

Songs to Karaoke is a tool that can:

- Separate vocals from instrumental tracks using advanced AI models
- Transcribe lyrics from songs using pywhispercpp for speech recognition
- Display a karaoke-style playback with time-synced lyrics
- Support both English and Chinese lyrics

## Features

- **Audio Conversion**: Convert various audio/video formats to high-quality WAV
- **Vocal Separation**: Split songs into instrumental and vocal tracks
- **Lyric Transcription**: Automatically generate time-synced lyrics from vocals
- **Karaoke Player**: Interactive player with lyrics display
- **Pitch Control**: Real-time pitch shifting to match your vocal range (±12 semitones)
- **Language Support**: Works with both English and Chinese lyrics
- **CJK Support**: Special handling for Asian character rendering

## Requirements

- Python 3.8 or higher
- FFmpeg
- [vocal-remover](https://github.com/tsurumeso/vocal-remover) - for separating vocals and instrumentals
- [Rubber Band Library](https://breakfastquay.com/rubberband/) - for pitch shifting (installed automatically with pyrubberband)

## Installation

1. Clone this repository:

   ```bash
   git clone https://github.com/CJHwong/py-songs-to-karaoke.git
   cd py-songs-to-karaoke
   ```

2. Create and activate a virtual environment and install dependencies using uv:

   ```bash
   uv sync
   ```

3. Install external dependencies:
   - Install [FFmpeg](https://ffmpeg.org/download.html)
   - Clone and set up [vocal-remover](https://github.com/tsurumeso/vocal-remover) following its installation instructions

   `pywhispercpp` installs with `uv sync`. It downloads the whisper model on first use.

4. Configure environment:

   ```bash
   cp .env.example .env
   # Edit .env to set the vocal-remover path
   ```

## Configuration

Edit the `.env` file to set the paths to your installations:

```plain
# Path to vocal-remover installation directory
VOCAL_REMOVER_PATH=~/path/to/vocal-remover
```

Whisper models come from pywhispercpp. It downloads them to
`~/Library/Application Support/pywhispercpp/models/` on first use.
Pass `--whisper-model` to select a model name or an absolute `.bin` path.

## Usage

### Basic Usage

```bash
uv run main.py your_song_file.mp3
```

This will:

1. Convert the audio file to WAV format
2. Separate vocals from instrumentals using vocal-remover
3. Transcribe the lyrics using pywhispercpp
4. Launch a karaoke player with time-synced lyrics

### Advanced Options

```bash
uv run main.py your_song_file.mp3 --language zh --output your_output_dir
```

Available options:

- `--vocal-remover PATH`: Path to vocal-remover directory
- `--whisper-model NAME`: pywhispercpp model name or absolute .bin path (default: large-v3-turbo)
- `--language {en,zh}`: Language code for transcription (en=English, zh=Chinese)
- `--output DIR`: Output directory for generated files
- `--pitch N`: Initial pitch shift in semitones (range: -12 to +12, positive = higher, negative = lower)
- `--no-preload-pitches`: Disable pre-generation of common pitch shifts (faster startup, slower pitch switching)
- `--skip-separation`: Skip vocal separation step
- `--skip-transcription`: Skip transcription step

### Pitch Control

The karaoke player includes pitch shifting to help you sing along in your vocal range:

- Use `--pitch N` to start with a specific pitch shift (e.g., `--pitch 3` for 3 semitones higher)
- **Intelligent Pre-Generation**: By default, common pitch shifts (-5 to +5 semitones) are pre-generated in parallel during startup
  - Uses all available CPU cores for fast parallel processing
  - Makes pitch switching **instant** during playback (no waiting!)
  - Takes ~5-15 seconds on startup (depending on CPU cores)
  - Disable with `--no-preload-pitches` if you want faster startup
- During playback, use the **UP/DOWN arrow keys** to adjust pitch
  - Note: Changing pitch during playback will restart the song from the beginning
  - Pre-generated pitches switch instantly; others take 1-2 seconds to process
- Typical adjustments:
  - Male → Female voice range: +3 to +5 semitones (all pre-generated)
  - Female → Male voice range: -3 to -5 semitones (all pre-generated)
- Range is limited to ±12 semitones (one octave each direction)
- Current pitch is displayed in the player UI with color coding:
  - Green: Higher pitch (positive)
  - Yellow: Lower pitch (negative)
  - White: Original pitch (0)
- Uses Rubber Band library for high-quality, fast pitch shifting

## How It Works

1. **Audio Processing**:
   - The input audio file is converted to WAV format using FFmpeg
   - The WAV file is processed by vocal-remover to separate vocals and instrumentals

2. **Transcription**:
   - The vocals track is transcribed in-process by pywhispercpp
   - A language-specific prompt helps whisper generate better lyrics
   - Segments are written to an SRT file and returned as structured data

3. **Karaoke Playback**:
   - The instrumental track is played by default
   - Lyrics are displayed in sync with the music timing
   - The current lyric is highlighted and centered
   - Users can toggle vocal track on/off as needed
   - Real-time pitch shifting adjusts both instrumental and vocal tracks to match your vocal range

### Player Controls

During playback, you can use the following keyboard controls:

- **SPACE**: Pause/Resume playback
- **V**: Toggle vocals on/off
- **UP/DOWN arrows**: Increase/decrease pitch by 1 semitone
- **ESC**: Quit the player

## Project Structure

- `main.py`: Main application entry point
- `src/audio.py`: Audio processing and vocal separation
- `src/transcription.py`: Lyrics transcription and processing
- `src/player.py`: Karaoke player implementation
- `src/utils.py`: Utility functions
- `scripts/whisper.sh`: Legacy whisper.cpp wrapper, no longer wired

## Development

### Setting up for development

```bash
# Install development dependencies
uv sync --dev

# Set up pre-commit hooks
pre-commit install
```

### Running tests

```bash
pytest
# With coverage report
pytest --cov=src
```

## Troubleshooting

- **No transcription generated**: Ensure `pywhispercpp` is installed and the model name or `.bin` path is correct
- **Vocal separation not working**: Check that vocal-remover is properly set up and the path is correct in `.env`
- **Font rendering issues**: The application tries to find suitable fonts for CJK characters; you might need to install additional fonts

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Acknowledgements

- [pywhispercpp](https://github.com/absadiki/pywhispercpp) and [whisper.cpp](https://github.com/ggerganov/whisper.cpp) for providing the speech recognition capability
- [vocal-remover](https://github.com/tsurumeso/vocal-remover) for the vocal separation algorithm
- [pygame](https://www.pygame.org/) for the audio playback and UI
