# Audio Processing Troubleshooting Guide

## Common Audio Loading Issues and Solutions

### Issue: "Audio file appears to be corrupted or invalid"

**Symptoms:**
- Error message about corrupted or invalid file format
- MPEG/header/junk errors
- File won't load despite being a supported format

**Solutions:**

1. **Convert to WAV Format (Recommended)**
   - Use an online converter (e.g., online-audio-converter.com)
   - Use FFmpeg command line:
     ```bash
     ffmpeg -i input.mp3 -ar 16000 -ac 1 output.wav
     ```
   - Use audio editing software (Audacity, Adobe Audition, etc.)

2. **Re-download the File**
   - The download may have been interrupted or corrupted
   - Try downloading from a different source

3. **Check File Integrity**
   - Verify the file can be played in a media player
   - Check file size is reasonable (not 0 bytes or abnormally small)

### Issue: "Audio backend error"

**Symptoms:**
- Errors mentioning soundfile or backend issues
- No audio can be loaded regardless of format

**Solutions:**

1. **Install/Reinstall Required Libraries**
   ```bash
   pip install soundfile librosa --upgrade
   ```

2. **Install FFmpeg**
   - **macOS:**
     ```bash
     brew install ffmpeg
     ```
   - **Linux:**
     ```bash
     sudo apt-get install ffmpeg
     ```
   - **Windows:**
     Download from https://ffmpeg.org/download.html

3. **Verify Installation**
   ```bash
   ffmpeg -version
   python -c "import soundfile; print(soundfile.__version__)"
   ```

### Issue: MP3 Files Not Working

**Why This Happens:**
- MP3 format can have various encoding issues
- Some MP3 files have non-standard headers
- Librosa/soundfile may struggle with certain MP3 encodings

**Solutions:**

1. **Convert to WAV (Best Solution)**
   ```bash
   ffmpeg -i your_file.mp3 -ar 16000 -ac 1 output.wav
   ```

2. **Use Standard Bitrate MP3**
   - Re-encode with standard settings:
   ```bash
   ffmpeg -i input.mp3 -b:a 128k -ar 44100 output.mp3
   ```

3. **Try Different Formats**
   - OGG Vorbis is a good alternative
   - FLAC for lossless quality
   - M4A (AAC) often works better than MP3

### Supported Audio Formats

| Format | Extension | Recommendation | Notes |
|--------|-----------|----------------|-------|
| WAV | .wav | ⭐⭐⭐⭐⭐ Best | Uncompressed, most compatible |
| OGG | .ogg | ⭐⭐⭐⭐ Very Good | Open format, good compression |
| FLAC | .flac | ⭐⭐⭐⭐ Very Good | Lossless compression |
| M4A | .m4a | ⭐⭐⭐ Good | AAC format, good quality |
| MP3 | .mp3 | ⭐⭐ Okay | May have compatibility issues |

### Optimal Audio Specifications

For best detection results:

- **Format:** WAV (PCM 16-bit)
- **Sample Rate:** 16 kHz (will be resampled if different)
- **Channels:** Mono (will be converted if stereo)
- **Duration:** 3-30 seconds optimal
- **Quality:** Clear speech, minimal background noise

### Converting Audio with FFmpeg

**Basic Conversion to Optimal Format:**
```bash
ffmpeg -i input.mp3 -ar 16000 -ac 1 -acodec pcm_s16le output.wav
```

**Extract Audio from Video:**
```bash
ffmpeg -i video.mp4 -vn -ar 16000 -ac 1 output.wav
```

**Reduce Background Noise (Optional):**
```bash
ffmpeg -i input.wav -af "highpass=f=200, lowpass=f=3000" output_filtered.wav
```

### Quick Audio File Validation

Before uploading, you can check your audio file:

1. **Check Duration:**
   ```bash
   ffprobe -i your_file.mp3 -show_entries format=duration -v quiet -of csv="p=0"
   ```

2. **Check Format Details:**
   ```bash
   ffprobe -i your_file.mp3
   ```

3. **Test Playback:**
   - Play the file in VLC, Windows Media Player, or similar
   - If it doesn't play properly, it won't load in the app

### Advanced Troubleshooting

**Issue: File loads but no prediction appears**
- Check audio duration (minimum 1 second recommended)
- Ensure audio contains speech/voice (not just silence)
- Verify audio models are trained and available

**Issue: Memory errors with large files**
- Trim audio to 30 seconds or less
- Use duration parameter when loading:
  ```python
  processor.load_audio(file_path, duration=30)
  ```

**Issue: Processing is very slow**
- Use shorter audio clips
- Convert to WAV before uploading
- Ensure audio sample rate is 16kHz

### Getting Help

If issues persist after trying these solutions:

1. Check the log files for detailed error messages
2. Test with a simple WAV file first
3. Verify all dependencies are installed:
   ```bash
   pip list | grep -E "librosa|soundfile|numpy"
   ```
4. Try the sample audio files provided in the repository

### Quick Reference: Converting Problem Files

**1. Corrupted MP3:**
```bash
ffmpeg -i corrupted.mp3 -ar 16000 -ac 1 fixed.wav
```

**2. High-bitrate Audio:**
```bash
ffmpeg -i large.flac -ar 16000 -ac 1 -b:a 128k optimized.wav
```

**3. Multi-channel Audio:**
```bash
ffmpeg -i stereo.wav -ar 16000 -ac 1 mono.wav
```

**4. From YouTube/Video:**
```bash
# Extract and optimize
ffmpeg -i video.mp4 -vn -ar 16000 -ac 1 -t 30 audio.wav
```

---

## Technical Details

### Why These Formats Work Better

- **WAV:** Direct PCM data, no decoding needed
- **OGG:** Well-supported by librosa and soundfile
- **FLAC:** Lossless compression, standard format

### Why MP3 Can Be Problematic

- Multiple encoding standards
- Variable bitrate (VBR) can cause issues
- ID3 tags sometimes cause header problems
- Requires additional codecs/libraries

### Audio Processing Pipeline

1. Load audio file (multiple fallback methods)
2. Convert to mono if stereo
3. Resample to 16kHz if needed
4. Normalize amplitude to [-1, 1]
5. Extract features (mel-spectrogram, MFCC, etc.)
6. Feed to neural network for prediction

---

*Last Updated: November 23, 2025*
