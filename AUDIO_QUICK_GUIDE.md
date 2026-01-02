# 🎵 Audio Upload Quick Guide

## ✅ Recommended Format

**For best results, use WAV files:**
- Format: WAV (PCM 16-bit)
- Sample Rate: 16 kHz (or higher, will be resampled)
- Channels: Mono (stereo will be converted)
- Duration: 3-30 seconds

## 🔄 How to Convert Your Audio

### Option 1: Online Converter (Easiest)
1. Go to [https://online-audio-converter.com/](https://online-audio-converter.com/)
2. Upload your MP3/audio file
3. Select **WAV** format
4. Click **Convert**
5. Download and use in TRUE VISION

### Option 2: Use Our Converter Script
```bash
# Simple conversion
python3 convert_audio.py your_audio.mp3

# Convert multiple files
python3 convert_audio.py --batch "*.mp3"

# Limit duration to 30 seconds
python3 convert_audio.py --duration 30 your_audio.mp3
```

### Option 3: Use FFmpeg (Advanced)
```bash
# Install FFmpeg first
brew install ffmpeg  # macOS

# Convert to optimal format
ffmpeg -i input.mp3 -ar 16000 -ac 1 output.wav
```

## ⚠️ Common Issues

### "Audio file appears to be corrupted"
**Solution:** Convert the file to WAV format using one of the methods above.

### "File is very large"
**Solution:** 
- Trim the audio to 30 seconds or less
- Use: `python3 convert_audio.py --duration 30 your_file.mp3`

### MP3 Files Not Loading
**Why:** MP3 format can have compatibility issues
**Solution:** Convert to WAV format (recommended)

## 📊 Supported Formats

| Format | Works? | Recommendation |
|--------|--------|----------------|
| WAV | ✅ Best | **Use this** |
| OGG | ✅ Good | Works well |
| FLAC | ✅ Good | High quality |
| M4A | ⚠️ Usually | May need conversion |
| MP3 | ⚠️ Maybe | Convert to WAV if issues |

## 💡 Tips for Best Results

1. **Use clear audio** with minimal background noise
2. **3-30 seconds** duration works best
3. **Single speaker** audio is ideal
4. **WAV format** for guaranteed compatibility
5. **Check file size** - under 50MB recommended

## 🆘 Need Help?

1. Check the validation warnings in the app
2. Read [AUDIO_TROUBLESHOOTING.md](AUDIO_TROUBLESHOOTING.md)
3. Try converting your file to WAV
4. Use the `convert_audio.py` script with `--validate` to check your file

## 🚀 Quick Start

**Fastest path to success:**
```bash
# 1. Convert your audio
python3 convert_audio.py your_audio.mp3

# 2. Upload the generated *_converted.wav file to the app
# 3. Analyze!
```

---

**Remember:** When in doubt, convert to WAV! 🎯
