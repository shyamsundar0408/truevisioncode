"""
Audio processing utilities for deepfake detection.

This module provides comprehensive audio processing capabilities including:
- Audio loading and preprocessing
- Feature extraction (mel-spectrograms, MFCCs, spectral features)
- Audio extraction from video files
- Visualization generation (waveforms, spectrograms)
"""

import numpy as np
import librosa
import librosa.display
import soundfile as sf
import matplotlib.pyplot as plt
import io
from PIL import Image
import logging
import tempfile
import os
import subprocess
from typing import Tuple, Optional, Dict
import warnings

warnings.filterwarnings('ignore', category=FutureWarning)
warnings.filterwarnings('ignore', category=UserWarning)

logger = logging.getLogger(__name__)


class AudioProcessor:
    """
    Main class for audio processing and feature extraction.
    """
    
    def __init__(self, 
                 sample_rate: int = 16000,
                 n_mels: int = 128,
                 n_mfcc: int = 40,
                 hop_length: int = 512,
                 n_fft: int = 2048):
        """
        Initialize AudioProcessor with configuration parameters.
        
        Args:
            sample_rate: Target sampling rate for audio (default: 16000 Hz)
            n_mels: Number of mel bands for spectrogram (default: 128)
            n_mfcc: Number of MFCC coefficients (default: 40)
            hop_length: Number of samples between frames (default: 512)
            n_fft: FFT window size (default: 2048)
        """
        self.sample_rate = sample_rate
        self.n_mels = n_mels
        self.n_mfcc = n_mfcc
        self.hop_length = hop_length
        self.n_fft = n_fft
        
    def load_audio(self, file_path: str, duration: Optional[float] = None) -> Tuple[np.ndarray, int]:
        """
        Load audio file and resample to target sample rate.
        
        Args:
            file_path: Path to audio file
            duration: Optional duration to load (in seconds)
            
        Returns:
            Tuple of (audio_array, sample_rate)
        """
        # Try multiple methods to load the audio
        methods = [
            ('librosa_direct', lambda: librosa.load(file_path, sr=self.sample_rate, duration=duration, mono=True)),
            ('soundfile', self._load_with_soundfile),
            ('ffmpeg_conversion', self._load_with_ffmpeg_conversion)
        ]
        
        last_error = None
        for method_name, method_func in methods:
            try:
                logger.info(f"Attempting to load audio with method: {method_name}")
                
                if method_name == 'librosa_direct':
                    audio, sr = method_func()
                else:
                    audio, sr = method_func(file_path, duration)
                
                # Validate loaded audio
                if len(audio) == 0:
                    logger.warning(f"{method_name}: Loaded audio is empty")
                    continue
                
                # Check for NaN or Inf values
                if np.any(np.isnan(audio)) or np.any(np.isinf(audio)):
                    logger.warning(f"{method_name}: Audio contains NaN or Inf values")
                    continue
                
                logger.info(f"Successfully loaded audio with {method_name}: duration: {len(audio)/sr:.2f}s, sr: {sr}")
                return audio, sr
                
            except Exception as e:
                logger.warning(f"Failed to load with {method_name}: {str(e)}")
                last_error = e
                continue
        
        # All methods failed
        error_msg = str(last_error).lower() if last_error else "unknown error"
        
        # Provide user-friendly error messages
        if "junk" in error_msg or "mpeg" in error_msg or "header" in error_msg or "corrupt" in error_msg:
            raise ValueError(
                "🚫 Audio File Error: The file appears to be corrupted or has an invalid format.\n\n"
                "💡 Solutions:\n"
                "• Convert the file to WAV format using an audio converter\n"
                "• Try re-downloading the original file\n"
                "• Use a different audio file\n\n"
                "Supported formats: WAV (recommended), MP3, OGG, M4A, FLAC"
            )
        elif "no backend" in error_msg or "soundfile" in error_msg:
            raise ValueError(
                "⚙️ Audio Backend Error: Required audio libraries are not properly configured.\n\n"
                "Please ensure ffmpeg and soundfile are installed."
            )
        else:
            raise ValueError(
                f"❌ Failed to load audio file after trying multiple methods.\n\n"
                f"Error details: {str(last_error)}\n\n"
                f"💡 Try:\n"
                f"• Converting to WAV format\n"
                f"• Using a different audio file\n"
                f"• Checking file permissions"
            )
    
    def _load_with_soundfile(self, file_path: str, duration: Optional[float] = None) -> Tuple[np.ndarray, int]:
        """
        Load audio using soundfile directly.
        
        Args:
            file_path: Path to audio file
            duration: Optional duration limit
            
        Returns:
            Tuple of (audio_array, sample_rate)
        """
        audio, sr = sf.read(file_path, dtype='float32')
        
        # Convert to mono if stereo
        if len(audio.shape) > 1 and audio.shape[1] > 1:
            audio = np.mean(audio, axis=1)
        
        # Resample if needed
        if sr != self.sample_rate:
            audio = librosa.resample(audio, orig_sr=sr, target_sr=self.sample_rate)
            sr = self.sample_rate
        
        # Truncate if duration specified
        if duration is not None:
            max_samples = int(duration * sr)
            audio = audio[:max_samples]
        
        return audio, sr
    
    def _load_with_ffmpeg_conversion(self, file_path: str, duration: Optional[float] = None) -> Tuple[np.ndarray, int]:
        """
        Load audio by first converting it with ffmpeg.
        
        Args:
            file_path: Path to audio file
            duration: Optional duration limit
            
        Returns:
            Tuple of (audio_array, sample_rate)
        """
        # Create temporary WAV file
        temp_wav = tempfile.NamedTemporaryFile(delete=False, suffix='.wav')
        temp_wav_path = temp_wav.name
        temp_wav.close()
        
        try:
            # Build ffmpeg command
            cmd = [
                'ffmpeg', '-y', '-i', file_path,
                '-ar', str(self.sample_rate),
                '-ac', '1',  # mono
                '-acodec', 'pcm_s16le'
            ]
            
            if duration is not None:
                cmd.extend(['-t', str(duration)])
            
            cmd.append(temp_wav_path)
            
            # Run conversion
            result = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=30
            )
            
            if result.returncode != 0:
                raise RuntimeError(f"FFmpeg conversion failed: {result.stderr.decode()}")
            
            # Load converted file
            audio, sr = sf.read(temp_wav_path, dtype='float32')
            
            return audio, sr
            
        finally:
            # Cleanup temp file
            if os.path.exists(temp_wav_path):
                try:
                    os.unlink(temp_wav_path)
                except:
                    pass
    
    def extract_audio_from_video(self, video_path: str) -> Optional[str]:
        """
        Extract audio track from video file using FFmpeg.
        
        Args:
            video_path: Path to video file
            
        Returns:
            Path to extracted audio file (WAV format) or None if extraction fails
        """
        try:
            # Create temporary file for extracted audio
            temp_audio = tempfile.NamedTemporaryFile(delete=False, suffix='.wav')
            temp_audio_path = temp_audio.name
            temp_audio.close()
            
            # FFmpeg command to extract audio
            cmd = [
                'ffmpeg', '-y', '-i', video_path,
                '-vn',  # No video
                '-acodec', 'pcm_s16le',  # PCM 16-bit
                '-ar', str(self.sample_rate),  # Sample rate
                '-ac', '1',  # Mono
                temp_audio_path
            ]
            
            logger.info(f"Extracting audio from video: {video_path}")
            result = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=60
            )
            
            if result.returncode == 0 and os.path.exists(temp_audio_path):
                file_size = os.path.getsize(temp_audio_path)
                if file_size > 0:
                    logger.info(f"Audio extracted successfully: {temp_audio_path} ({file_size} bytes)")
                    return temp_audio_path
                else:
                    logger.warning("Extracted audio file is empty")
                    os.unlink(temp_audio_path)
                    return None
            else:
                logger.error(f"FFmpeg failed with return code {result.returncode}")
                if os.path.exists(temp_audio_path):
                    os.unlink(temp_audio_path)
                return None
                
        except subprocess.TimeoutExpired:
            logger.error("Audio extraction timed out")
            return None
        except Exception as e:
            logger.error(f"Error extracting audio from video: {e}")
            return None
    
    def normalize_audio(self, audio: np.ndarray) -> np.ndarray:
        """
        Normalize audio to [-1, 1] range.
        
        Args:
            audio: Audio array
            
        Returns:
            Normalized audio array
        """
        if np.max(np.abs(audio)) > 0:
            return audio / np.max(np.abs(audio))
        return audio
    
    def extract_mel_spectrogram(self, audio: np.ndarray, sr: int) -> np.ndarray:
        """
        Extract mel-spectrogram from audio.
        
        Args:
            audio: Audio array
            sr: Sample rate
            
        Returns:
            Mel-spectrogram array (n_mels x time_frames)
        """
        try:
            # Compute mel-spectrogram
            mel_spec = librosa.feature.melspectrogram(
                y=audio,
                sr=sr,
                n_mels=self.n_mels,
                n_fft=self.n_fft,
                hop_length=self.hop_length,
                power=2.0
            )
            
            # Convert to log scale (dB)
            mel_spec_db = librosa.power_to_db(mel_spec, ref=np.max)
            
            return mel_spec_db
        except Exception as e:
            logger.error(f"Error extracting mel-spectrogram: {e}")
            raise
    
    def extract_mfcc(self, audio: np.ndarray, sr: int) -> np.ndarray:
        """
        Extract MFCC features from audio.
        
        Args:
            audio: Audio array
            sr: Sample rate
            
        Returns:
            MFCC array (n_mfcc x time_frames)
        """
        try:
            mfcc = librosa.feature.mfcc(
                y=audio,
                sr=sr,
                n_mfcc=self.n_mfcc,
                n_fft=self.n_fft,
                hop_length=self.hop_length
            )
            return mfcc
        except Exception as e:
            logger.error(f"Error extracting MFCC: {e}")
            raise
    
    def extract_spectral_features(self, audio: np.ndarray, sr: int) -> Dict[str, np.ndarray]:
        """
        Extract various spectral features from audio.
        
        Args:
            audio: Audio array
            sr: Sample rate
            
        Returns:
            Dictionary of spectral features
        """
        try:
            features = {}
            
            # Spectral centroid
            features['spectral_centroid'] = librosa.feature.spectral_centroid(
                y=audio, sr=sr, hop_length=self.hop_length
            )[0]
            
            # Spectral rolloff
            features['spectral_rolloff'] = librosa.feature.spectral_rolloff(
                y=audio, sr=sr, hop_length=self.hop_length
            )[0]
            
            # Spectral bandwidth
            features['spectral_bandwidth'] = librosa.feature.spectral_bandwidth(
                y=audio, sr=sr, hop_length=self.hop_length
            )[0]
            
            # Zero crossing rate
            features['zero_crossing_rate'] = librosa.feature.zero_crossing_rate(
                audio, hop_length=self.hop_length
            )[0]
            
            # Root mean square energy
            features['rms'] = librosa.feature.rms(
                y=audio, hop_length=self.hop_length
            )[0]
            
            return features
        except Exception as e:
            logger.error(f"Error extracting spectral features: {e}")
            raise
    
    def extract_all_features(self, audio: np.ndarray, sr: int) -> Dict[str, np.ndarray]:
        """
        Extract all audio features at once.
        
        Args:
            audio: Audio array
            sr: Sample rate
            
        Returns:
            Dictionary containing all extracted features
        """
        features = {}
        
        # Normalize audio first
        audio_normalized = self.normalize_audio(audio)
        
        # Extract features
        features['mel_spectrogram'] = self.extract_mel_spectrogram(audio_normalized, sr)
        features['mfcc'] = self.extract_mfcc(audio_normalized, sr)
        features['spectral'] = self.extract_spectral_features(audio_normalized, sr)
        features['duration'] = len(audio) / sr
        features['sample_rate'] = sr
        
        return features
    
    def plot_waveform(self, audio: np.ndarray, sr: int, figsize: Tuple[int, int] = (12, 4)) -> Image.Image:
        """
        Generate waveform visualization.
        
        Args:
            audio: Audio array
            sr: Sample rate
            figsize: Figure size (width, height)
            
        Returns:
            PIL Image of waveform
        """
        try:
            fig, ax = plt.subplots(figsize=figsize, facecolor='#0e1117')
            ax.set_facecolor('#0e1117')
            
            # Plot waveform
            times = np.arange(len(audio)) / sr
            ax.plot(times, audio, color='#00d4ff', linewidth=0.5)
            ax.fill_between(times, audio, alpha=0.3, color='#00d4ff')
            
            # Styling
            ax.set_xlabel('Time (s)', color='white', fontsize=12)
            ax.set_ylabel('Amplitude', color='white', fontsize=12)
            ax.set_title('Audio Waveform', color='white', fontsize=14, fontweight='bold')
            ax.tick_params(colors='white')
            ax.grid(True, alpha=0.2, color='white')
            ax.spines['bottom'].set_color('white')
            ax.spines['top'].set_color('white')
            ax.spines['left'].set_color('white')
            ax.spines['right'].set_color('white')
            
            # Convert to PIL Image
            buf = io.BytesIO()
            plt.tight_layout()
            plt.savefig(buf, format='png', facecolor='#0e1117', edgecolor='none', dpi=100)
            buf.seek(0)
            img = Image.open(buf)
            plt.close(fig)
            
            return img
        except Exception as e:
            logger.error(f"Error plotting waveform: {e}")
            raise
    
    def plot_spectrogram(self, audio: np.ndarray, sr: int, figsize: Tuple[int, int] = (12, 6)) -> Image.Image:
        """
        Generate mel-spectrogram visualization.
        
        Args:
            audio: Audio array
            sr: Sample rate
            figsize: Figure size (width, height)
            
        Returns:
            PIL Image of spectrogram
        """
        try:
            # Extract mel-spectrogram
            mel_spec_db = self.extract_mel_spectrogram(audio, sr)
            
            fig, ax = plt.subplots(figsize=figsize, facecolor='#0e1117')
            ax.set_facecolor('#0e1117')
            
            # Plot spectrogram
            img = librosa.display.specshow(
                mel_spec_db,
                sr=sr,
                hop_length=self.hop_length,
                x_axis='time',
                y_axis='mel',
                cmap='magma',
                ax=ax
            )
            
            # Colorbar
            cbar = fig.colorbar(img, ax=ax, format='%+2.0f dB')
            cbar.ax.tick_params(colors='white')
            cbar.set_label('dB', color='white', fontsize=12)
            
            # Styling
            ax.set_xlabel('Time (s)', color='white', fontsize=12)
            ax.set_ylabel('Frequency (Hz)', color='white', fontsize=12)
            ax.set_title('Mel-Spectrogram', color='white', fontsize=14, fontweight='bold')
            ax.tick_params(colors='white')
            
            # Convert to PIL Image
            buf = io.BytesIO()
            plt.tight_layout()
            plt.savefig(buf, format='png', facecolor='#0e1117', edgecolor='none', dpi=100)
            buf.seek(0)
            img = Image.open(buf)
            plt.close(fig)
            
            return img
        except Exception as e:
            logger.error(f"Error plotting spectrogram: {e}")
            raise
    
    def plot_spectral_features(self, features: Dict[str, np.ndarray], sr: int, 
                              figsize: Tuple[int, int] = (12, 8)) -> Image.Image:
        """
        Generate visualization of spectral features.
        
        Args:
            features: Dictionary of spectral features
            sr: Sample rate
            figsize: Figure size (width, height)
            
        Returns:
            PIL Image of spectral features
        """
        try:
            fig, axes = plt.subplots(3, 2, figsize=figsize, facecolor='#0e1117')
            fig.suptitle('Spectral Features Analysis', color='white', fontsize=16, fontweight='bold')
            
            feature_names = ['spectral_centroid', 'spectral_rolloff', 'spectral_bandwidth', 
                           'zero_crossing_rate', 'rms']
            
            for idx, feature_name in enumerate(feature_names):
                if feature_name in features:
                    row = idx // 2
                    col = idx % 2
                    ax = axes[row, col]
                    ax.set_facecolor('#0e1117')
                    
                    feature_data = features[feature_name]
                    times = np.arange(len(feature_data)) * self.hop_length / sr
                    
                    ax.plot(times, feature_data, color='#00d4ff', linewidth=1)
                    ax.fill_between(times, feature_data, alpha=0.3, color='#00d4ff')
                    ax.set_xlabel('Time (s)', color='white', fontsize=10)
                    ax.set_ylabel('Value', color='white', fontsize=10)
                    ax.set_title(feature_name.replace('_', ' ').title(), color='white', fontsize=12)
                    ax.tick_params(colors='white', labelsize=8)
                    ax.grid(True, alpha=0.2, color='white')
                    
                    for spine in ax.spines.values():
                        spine.set_color('white')
            
            # Hide the last subplot if odd number of features
            if len(feature_names) % 2 == 1:
                axes[-1, -1].axis('off')
            
            # Convert to PIL Image
            buf = io.BytesIO()
            plt.tight_layout()
            plt.savefig(buf, format='png', facecolor='#0e1117', edgecolor='none', dpi=100)
            buf.seek(0)
            img = Image.open(buf)
            plt.close(fig)
            
            return img
        except Exception as e:
            logger.error(f"Error plotting spectral features: {e}")
            raise
    
    def get_audio_info(self, file_path: str) -> Dict[str, any]:
        """
        Get metadata information about audio file.
        
        Args:
            file_path: Path to audio file
            
        Returns:
            Dictionary containing audio metadata
        """
        try:
            info = sf.info(file_path)
            
            metadata = {
                'sample_rate': info.samplerate,
                'channels': info.channels,
                'duration': info.duration,
                'format': info.format,
                'subtype': info.subtype,
                'frames': info.frames
            }
            
            return metadata
        except Exception as e:
            logger.error(f"Error getting audio info: {e}")
            return {}


def preprocess_audio_for_model(audio: np.ndarray, sr: int, 
                               target_length: int = 3,
                               processor: Optional[AudioProcessor] = None) -> np.ndarray:
    """
    Preprocess audio for model inference.
    
    Args:
        audio: Audio array
        sr: Sample rate
        target_length: Target length in seconds
        processor: AudioProcessor instance (creates new if None)
        
    Returns:
        Preprocessed mel-spectrogram ready for model input
    """
    if processor is None:
        processor = AudioProcessor(sample_rate=sr)
    
    # Calculate target number of samples
    target_samples = target_length * sr
    
    # Pad or truncate audio to target length
    if len(audio) < target_samples:
        # Pad with zeros
        audio = np.pad(audio, (0, target_samples - len(audio)), mode='constant')
    elif len(audio) > target_samples:
        # Truncate
        audio = audio[:target_samples]
    
    # Normalize
    audio = processor.normalize_audio(audio)
    
    # Extract mel-spectrogram
    mel_spec = processor.extract_mel_spectrogram(audio, sr)
    
    return mel_spec


# Convenience functions for quick usage
def validate_audio_file(file_path: str) -> Dict[str, any]:
    """
    Validate audio file before processing.
    
    Args:
        file_path: Path to audio file
        
    Returns:
        Dictionary with validation results and recommendations
    """
    result = {
        'valid': False,
        'issues': [],
        'recommendations': [],
        'file_info': {}
    }
    
    # Check file exists
    if not os.path.exists(file_path):
        result['issues'].append("File does not exist")
        return result
    
    # Check file size
    file_size = os.path.getsize(file_path)
    result['file_info']['size_bytes'] = file_size
    result['file_info']['size_mb'] = file_size / (1024 * 1024)
    
    if file_size == 0:
        result['issues'].append("File is empty (0 bytes)")
        result['recommendations'].append("Re-download or re-export the audio file")
        return result
    
    if file_size > 200 * 1024 * 1024:  # 200 MB
        result['issues'].append(f"File is very large ({result['file_info']['size_mb']:.1f} MB)")
        result['recommendations'].append("Consider trimming the audio to 30 seconds or less")
    
    # Check file extension
    ext = os.path.splitext(file_path)[1].lower()
    result['file_info']['extension'] = ext
    
    supported_extensions = ['.wav', '.mp3', '.ogg', '.m4a', '.flac']
    if ext not in supported_extensions:
        result['issues'].append(f"Unsupported file extension: {ext}")
        result['recommendations'].append(f"Convert to one of: {', '.join(supported_extensions)}")
        return result
    
    # MP3 warning
    if ext == '.mp3':
        result['recommendations'].append("MP3 files may have compatibility issues. WAV format recommended.")
    
    # Try to get audio info - use multiple methods
    metadata_success = False
    
    # Try soundfile first
    try:
        info = sf.info(file_path)
        result['file_info']['sample_rate'] = info.samplerate
        result['file_info']['channels'] = info.channels
        result['file_info']['duration'] = info.duration
        result['file_info']['format'] = info.format
        metadata_success = True
        
        # Duration checks
        if info.duration < 1:
            result['issues'].append(f"Audio is very short ({info.duration:.2f}s)")
            result['recommendations'].append("Audio should be at least 1 second long")
        
        if info.duration > 60:
            result['recommendations'].append(f"Audio is long ({info.duration:.1f}s). Consider trimming to 30s for faster processing")
        
        # Sample rate check
        if info.samplerate < 8000:
            result['issues'].append(f"Very low sample rate ({info.samplerate} Hz)")
            result['recommendations'].append("Resample to at least 16000 Hz")
        
    except Exception as e:
        # Try with librosa as fallback
        try:
            import librosa
            y, sr = librosa.load(file_path, sr=None, duration=0.1)  # Just load a tiny bit
            duration = librosa.get_duration(path=file_path)
            result['file_info']['sample_rate'] = sr
            result['file_info']['channels'] = 1 if len(y.shape) == 1 else y.shape[0]
            result['file_info']['duration'] = duration
            result['file_info']['format'] = ext.upper()
            metadata_success = True
            
            # Duration checks
            if duration < 1:
                result['issues'].append(f"Audio is very short ({duration:.2f}s)")
                result['recommendations'].append("Audio should be at least 1 second long")
            
            if duration > 60:
                result['recommendations'].append(f"Audio is long ({duration:.1f}s). Consider trimming to 30s for faster processing")
            
        except Exception as e2:
            # If both methods fail, it's okay - we'll try to load it anyway
            logger.warning(f"Could not read metadata for {file_path}: {str(e)}")
            # Don't add this as a critical issue since the actual loading might still work
            pass
    
    # Set valid based on critical issues only
    result['valid'] = len([issue for issue in result['issues'] if 'very short' not in issue.lower()]) == 0
    
    return result


def load_and_process_audio(file_path: str, 
                          sample_rate: int = 16000,
                          duration: Optional[float] = None) -> Tuple[np.ndarray, Dict]:
    """
    Load audio file and extract all features in one call.
    
    Args:
        file_path: Path to audio file
        sample_rate: Target sample rate
        duration: Optional duration limit
        
    Returns:
        Tuple of (audio_array, features_dict)
    """
    processor = AudioProcessor(sample_rate=sample_rate)
    audio, sr = processor.load_audio(file_path, duration=duration)
    features = processor.extract_all_features(audio, sr)
    return audio, features
