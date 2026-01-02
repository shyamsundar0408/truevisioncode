# 🚀 Quick Start Guide - TRUE VISION Multimodal Deepfake Detection

## Installation

### 1. Navigate to Project Directory

```bash
cd "/Users/karthik/Desktop/TRUEVISION - Copy/deepfake-detection-project-v4-main/deepfake-detection-project-v4-main"
```

### 2. Install Python Dependencies

```bash
pip install -r requirements.txt
```

This will install:
- **Existing dependencies:** streamlit, torch, opencv, mediapipe, etc.
- **New audio dependencies:** librosa, soundfile, pydub, plotly, streamlit-webrtc

### 3. Ensure System Dependencies (macOS)

```bash
# Install ffmpeg (required for audio extraction from videos)
brew install ffmpeg
```

For Linux/other systems, ffmpeg and libsndfile1 should be installed via your package manager.

---

## Running the Application

```bash
streamlit run app.py
```

The application will open in your default browser at `http://localhost:8501`

---

## Using the Application

### 🖼️ **Image Analysis Tab**

1. Click on "Image Analysis" tab
2. Upload a JPG, JPEG, or PNG image
3. View results:
   - Face detection
   - Multiple model predictions
   - Confidence scores
   - Feature visualizations

### 🎥 **Video Analysis Tab**

1. Click on "Video Analysis" tab
2. Upload a MP4, AVI, or MOV video
3. Select number of frames to analyze (10-300)
4. Click "Start Processing"
5. View results:
   - Frame-by-frame predictions
   - Detected faces
   - Aggregate statistics

### 🎵 **Audio Analysis Tab** (NEW!)

1. Click on "Audio Analysis" tab
2. Upload audio file (MP3, WAV, OGG, M4A, FLAC)
3. View visualizations:
   - Waveform
   - Mel-spectrogram
   - Spectral features
4. See detection results (if models are trained)

**Note:** Audio models are not pre-trained. Without trained models, you'll see:
- All visualizations working perfectly
- Audio metrics and information
- Instructions on how to train models

### 🎬 **Multimodal Analysis Tab** (NEW!)

1. Click on "Multimodal Analysis" tab
2. Upload video with audio track
3. Set parameters:
   - Number of frames to analyze
   - Audio duration to analyze
4. Click "Start Analysis"
5. View results:
   - Visual analysis (left column)
   - Audio analysis (right column)
   - Combined verdict

---

## Training Audio Models (Optional)

### Prerequisites

1. **Prepare audio dataset:**
   ```
   audio_dataset/
   ├── real/
   │   ├── sample1.wav
   │   ├── sample2.wav
   │   └── ...
   └── fake/
       ├── sample1.wav
       ├── sample2.wav
       └── ...
   ```

2. **Recommended dataset sources:**
   - Real audio: LibriSpeech, Common Voice
   - Fake audio: FakeAVCeleb, WaveFake dataset

### Training Process

1. **Update dataset path** in `train_audio_cnn.py`:
   ```python
   DATASET_DIR = '/path/to/your/audio_dataset'
   ```

2. **Run training:**
   ```bash
   python train_audio_cnn.py
   ```

3. **Monitor training:**
   - MLflow UI will show metrics
   - Model checkpoints saved automatically

4. **Deploy trained model:**
   ```bash
   # Copy trained model to converted_models directory
   cp audio_cnn_trained.pth converted_models/audio_cnn.pth
   ```

5. **Restart application:**
   ```bash
   streamlit run app.py
   ```

---

## Demo Mode (No Training Required)

You can use the application RIGHT NOW without any audio models:

✅ **Image analysis** - Works perfectly (existing models)
✅ **Video analysis** - Works perfectly (existing models)  
✅ **Audio visualizations** - Works perfectly (feature extraction only)
✅ **Multimodal UI** - Works perfectly (visual analysis + audio viz)

⚠️ **Audio deepfake detection** - Shows helpful message about training

---

## Troubleshooting

### Issue: "ModuleNotFoundError: No module named 'librosa'"

**Solution:**
```bash
pip install librosa soundfile pydub
```

### Issue: "ffmpeg not found"

**Solution (macOS):**
```bash
brew install ffmpeg
```

**Solution (Ubuntu/Debian):**
```bash
sudo apt-get install ffmpeg libsndfile1
```

### Issue: "No audio models found"

**Expected behavior!** This is not an error. The application will:
- Show all audio visualizations
- Display helpful instructions for training models
- Work perfectly for image/video analysis

### Issue: Streamlit port already in use

**Solution:**
```bash
# Use a different port
streamlit run app.py --server.port 8502
```

---

## File Structure

```
deepfake-detection-project-v4-main/
├── app.py                      # Main application ⭐
├── audio_processor.py          # Audio processing (NEW!)
├── audio_models.py             # Audio detection models (NEW!)
├── video_processor.py          # Video processing
├── feature_visualization.py    # Visual feature maps
├── data_handler.py             # Data transformations
├── train_audio_cnn.py          # Audio model training (NEW!)
├── train_*.py                  # Visual model training scripts
├── requirements.txt            # Python dependencies
├── packages.txt                # System dependencies
├── README.md                   # Documentation
└── converted_models/           # Model storage
    ├── xception_converted.pth
    ├── efficientnet_converted.pth
    ├── swin_converted.pth
    ├── cross_attention_converted.pth
    ├── cnn_transformer_converted.pth
    └── audio_cnn.pth          # (After training)
```

---

## Key Features

### Visual Detection
- ✅ 5 state-of-the-art models
- ✅ Ensemble predictions
- ✅ Feature visualization
- ✅ Real-time face detection

### Audio Detection (NEW!)
- ✅ Mel-spectrogram analysis
- ✅ Spectral feature extraction
- ✅ Waveform visualization
- ✅ Multiple audio formats

### Multimodal Detection (NEW!)
- ✅ Combined visual + audio analysis
- ✅ Cross-modal consistency checking
- ✅ Synchronized results display

---

## Performance Tips

### For Faster Processing

1. **Reduce frames for video:**
   - Use 50-100 frames instead of 300
   - Faster processing, still accurate

2. **Limit audio duration:**
   - Use 5-10 seconds instead of 30
   - Sufficient for detection

3. **Close other applications:**
   - Free up RAM
   - Better performance

### For Better Accuracy

1. **Use more frames:**
   - 200-300 frames for critical analysis
   - More comprehensive coverage

2. **Longer audio samples:**
   - 15-30 seconds
   - More temporal patterns

3. **High-quality inputs:**
   - HD videos perform better
   - Clear audio with minimal noise

---

## Next Steps

1. ✅ **Run the application now** - Everything works in demo mode!
2. 📊 **Explore visualizations** - Upload audio to see beautiful charts
3. 🎨 **Test image/video analysis** - Existing models are ready
4. 📚 **Prepare audio dataset** - For full audio detection
5. 🚀 **Train audio models** - Follow training guide above

---

## Support & Resources

### Documentation
- [README.md](file:///Users/karthik/Desktop/TRUEVISION%20-%20Copy/deepfake-detection-project-v4-main/deepfake-detection-project-v4-main/README.md) - Full documentation
- [Implementation Plan](file:///Users/karthik/.gemini/antigravity/brain/0c42ccb4-44dd-43c6-a4cb-edcbcf10fdf6/implementation_plan.md) - Technical details
- [Walkthrough](file:///Users/karthik/.gemini/antigravity/brain/0c42ccb4-44dd-43c6-a4cb-edcbcf10fdf6/walkthrough.md) - Implementation walkthrough

### Code Files
- [app.py](file:///Users/karthik/Desktop/TRUEVISION%20-%20Copy/deepfake-detection-project-v4-main/deepfake-detection-project-v4-main/app.py) - Main application
- [audio_processor.py](file:///Users/karthik/Desktop/TRUEVISION%20-%20Copy/deepfake-detection-project-v4-main/deepfake-detection-project-v4-main/audio_processor.py) - Audio processing
- [audio_models.py](file:///Users/karthik/Desktop/TRUEVISION%20-%20Copy/deepfake-detection-project-v4-main/deepfake-detection-project-v4-main/audio_models.py) - Audio models

---

## Quick Commands Reference

```bash
# Navigate to project
cd "/Users/karthik/Desktop/TRUEVISION - Copy/deepfake-detection-project-v4-main/deepfake-detection-project-v4-main"

# Install dependencies
pip install -r requirements.txt

# Run application
streamlit run app.py

# Train audio model (optional)
python train_audio_cnn.py
```

---

**🎉 You're all set! Run `streamlit run app.py` to start exploring your enhanced multimodal deepfake detection system!**
