"""
Deep learning models for audio deepfake detection.

This module provides CNN and RNN-based architectures for detecting
deepfake audio, including voice cloning and synthetic speech.
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
import numpy as np
import logging
from typing import Tuple, Optional, Dict
from audio_processor import AudioProcessor, preprocess_audio_for_model

logger = logging.getLogger(__name__)


class AudioCNN(nn.Module):
    """
    Convolutional Neural Network for audio deepfake detection.
    
    Input: Mel-spectrogram (1 x n_mels x time_frames)
    Output: Binary classification (Real/Fake)
    """
    
    def __init__(self, n_mels: int = 128, dropout: float = 0.3):
        """
        Initialize AudioCNN model.
        
        Args:
            n_mels: Number of mel bands in input spectrogram
            dropout: Dropout rate for regularization
        """
        super(AudioCNN, self).__init__()
        
        self.n_mels = n_mels
        
        # Convolutional blocks
        self.conv1 = nn.Sequential(
            nn.Conv2d(1, 32, kernel_size=3, padding=1),
            nn.BatchNorm2d(32),
            nn.ReLU(),
            nn.MaxPool2d(2, 2),
            nn.Dropout2d(dropout)
        )
        
        self.conv2 = nn.Sequential(
            nn.Conv2d(32, 64, kernel_size=3, padding=1),
            nn.BatchNorm2d(64),
            nn.ReLU(),
            nn.MaxPool2d(2, 2),
            nn.Dropout2d(dropout)
        )
        
        self.conv3 = nn.Sequential(
            nn.Conv2d(64, 128, kernel_size=3, padding=1),
            nn.BatchNorm2d(128),
            nn.ReLU(),
            nn.MaxPool2d(2, 2),
            nn.Dropout2d(dropout)
        )
        
        self.conv4 = nn.Sequential(
            nn.Conv2d(128, 256, kernel_size=3, padding=1),
            nn.BatchNorm2d(256),
            nn.ReLU(),
            nn.AdaptiveAvgPool2d((1, 1))  # Global average pooling
        )
        
        # Fully connected layers
        self.fc = nn.Sequential(
            nn.Flatten(),
            nn.Linear(256, 128),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(128, 64),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(64, 1)  # Binary classification
        )
    
    def forward(self, x):
        """
        Forward pass.
        
        Args:
            x: Input tensor (batch_size, 1, n_mels, time_frames)
            
        Returns:
            Output logits (batch_size, 1)
        """
        x = self.conv1(x)
        x = self.conv2(x)
        x = self.conv3(x)
        x = self.conv4(x)
        x = self.fc(x)
        return x


class AudioRNN(nn.Module):
    """
    Recurrent Neural Network (LSTM) for audio deepfake detection.
    
    Processes temporal features from audio for sequential pattern detection.
    """
    
    def __init__(self, input_size: int = 40, hidden_size: int = 128, 
                 num_layers: int = 2, dropout: float = 0.3):
        """
        Initialize AudioRNN model.
        
        Args:
            input_size: Size of input features (e.g., number of MFCCs)
            hidden_size: Size of LSTM hidden state
            num_layers: Number of LSTM layers
            dropout: Dropout rate
        """
        super(AudioRNN, self).__init__()
        
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        
        # LSTM layers
        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0,
            bidirectional=True
        )
        
        # Attention mechanism
        self.attention = nn.Linear(hidden_size * 2, 1)
        
        # Fully connected layers
        self.fc = nn.Sequential(
            nn.Linear(hidden_size * 2, 128),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(128, 64),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(64, 1)
        )
    
    def forward(self, x):
        """
        Forward pass.
        
        Args:
            x: Input tensor (batch_size, time_steps, input_size)
            
        Returns:
            Output logits (batch_size, 1)
        """
        # LSTM processing
        lstm_out, _ = self.lstm(x)  # (batch, time, hidden*2)
        
        # Attention weights
        attn_weights = F.softmax(self.attention(lstm_out), dim=1)  # (batch, time, 1)
        
        # Weighted sum
        context = torch.sum(attn_weights * lstm_out, dim=1)  # (batch, hidden*2)
        
        # Classification
        out = self.fc(context)
        return out


class HybridAudioModel(nn.Module):
    """
    Hybrid model combining CNN and RNN for robust audio deepfake detection.
    
    Uses CNN to extract spatial features from spectrograms and RNN to
    capture temporal patterns.
    """
    
    def __init__(self, n_mels: int = 128, dropout: float = 0.3):
        """
        Initialize Hybrid model.
        
        Args:
            n_mels: Number of mel bands
            dropout: Dropout rate
        """
        super(HybridAudioModel, self).__init__()
        
        # CNN feature extractor
        self.cnn = nn.Sequential(
            nn.Conv2d(1, 32, kernel_size=3, padding=1),
            nn.BatchNorm2d(32),
            nn.ReLU(),
            nn.MaxPool2d(2, 2),
            
            nn.Conv2d(32, 64, kernel_size=3, padding=1),
            nn.BatchNorm2d(64),
            nn.ReLU(),
            nn.MaxPool2d(2, 2),
            
            nn.Conv2d(64, 128, kernel_size=3, padding=1),
            nn.BatchNorm2d(128),
            nn.ReLU(),
            nn.AdaptiveAvgPool2d((n_mels // 4, None))  # Reduce frequency dimension
        )
        
        # RNN for temporal modeling
        self.rnn = nn.LSTM(
            input_size=128 * (n_mels // 4),
            hidden_size=256,
            num_layers=2,
            batch_first=True,
            dropout=dropout,
            bidirectional=True
        )
        
        # Classification head
        self.classifier = nn.Sequential(
            nn.Linear(512, 256),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(256, 128),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(128, 1)
        )
    
    def forward(self, x):
        """
        Forward pass.
        
        Args:
            x: Input tensor (batch_size, 1, n_mels, time_frames)
            
        Returns:
            Output logits (batch_size, 1)
        """
        # CNN feature extraction
        cnn_out = self.cnn(x)  # (batch, 128, n_mels//4, time)
        
        # Reshape for RNN
        batch, channels, freq, time = cnn_out.size()
        rnn_in = cnn_out.permute(0, 3, 1, 2).contiguous()  # (batch, time, channels, freq)
        rnn_in = rnn_in.view(batch, time, -1)  # (batch, time, channels*freq)
        
        # RNN processing
        rnn_out, _ = self.rnn(rnn_in)
        
        # Take last timestep
        last_out = rnn_out[:, -1, :]  # (batch, 512)
        
        # Classification
        out = self.classifier(last_out)
        return out


class AudioDeepfakeDetector:
    """
    High-level wrapper for audio deepfake detection.
    
    Handles loading models, preprocessing audio, and making predictions.
    """
    
    def __init__(self, 
                 model_path: Optional[str] = None,
                 model_type: str = 'cnn',
                 device: Optional[torch.device] = None):
        """
        Initialize detector.
        
        Args:
            model_path: Path to saved model weights
            model_type: Type of model ('cnn', 'rnn', 'hybrid')
            device: Torch device to use
        """
        self.model_type = model_type
        self.device = device if device else torch.device('cpu')
        self.processor = AudioProcessor()
        
        # Initialize model
        if model_type == 'cnn':
            self.model = AudioCNN()
        elif model_type == 'rnn':
            self.model = AudioRNN()
        elif model_type == 'hybrid':
            self.model = HybridAudioModel()
        else:
            raise ValueError(f"Unknown model type: {model_type}")
        
        # Load weights if provided
        if model_path:
            self.load_model(model_path)
        
        self.model.to(self.device)
        self.model.eval()
        
        logger.info(f"AudioDeepfakeDetector initialized with {model_type} model on {self.device}")
    
    def load_model(self, model_path: str):
        """
        Load model weights from file.
        
        Args:
            model_path: Path to model checkpoint
        """
        try:
            checkpoint = torch.load(model_path, map_location=self.device)
            
            # Handle different checkpoint formats
            if isinstance(checkpoint, dict):
                if 'model_state_dict' in checkpoint:
                    self.model.load_state_dict(checkpoint['model_state_dict'])
                elif 'state_dict' in checkpoint:
                    self.model.load_state_dict(checkpoint['state_dict'])
                else:
                    self.model.load_state_dict(checkpoint)
            else:
                self.model.load_state_dict(checkpoint)
            
            logger.info(f"Model loaded from {model_path}")
        except Exception as e:
            logger.error(f"Error loading model: {e}")
            raise
    
    def predict(self, audio: np.ndarray, sr: int) -> Dict[str, any]:
        """
        Make prediction on audio sample.
        
        Args:
            audio: Audio array
            sr: Sample rate
            
        Returns:
            Dictionary containing prediction results
        """
        try:
            # Preprocess audio
            mel_spec = preprocess_audio_for_model(audio, sr, processor=self.processor)
            
            # Convert to tensor
            if self.model_type == 'rnn':
                # For RNN, use MFCC features
                mfcc = self.processor.extract_mfcc(audio, sr)
                input_tensor = torch.FloatTensor(mfcc.T).unsqueeze(0)  # (1, time, n_mfcc)
            else:
                # For CNN and Hybrid, use mel-spectrogram
                input_tensor = torch.FloatTensor(mel_spec).unsqueeze(0).unsqueeze(0)  # (1, 1, n_mels, time)
            
            input_tensor = input_tensor.to(self.device)
            
            # Inference
            with torch.no_grad():
                logits = self.model(input_tensor)
                prob = torch.sigmoid(logits).item()
            
            # Determine prediction
            prediction = "FAKE" if prob > 0.5 else "REAL"
            confidence = prob if prediction == "FAKE" else 1.0 - prob
            
            return {
                'prediction': prediction,
                'confidence': confidence,
                'fake_probability': prob,
                'real_probability': 1.0 - prob,
                'model_type': self.model_type
            }
        except Exception as e:
            logger.error(f"Error during prediction: {e}")
            raise
    
    def predict_file(self, file_path: str, duration: Optional[float] = None) -> Dict[str, any]:
        """
        Make prediction directly from audio file.
        
        Args:
            file_path: Path to audio file
            duration: Optional duration limit in seconds
            
        Returns:
            Dictionary containing prediction results
        """
        audio, sr = self.processor.load_audio(file_path, duration=duration)
        return self.predict(audio, sr)


def create_dummy_audio_model(model_type: str = 'cnn', save_path: Optional[str] = None) -> nn.Module:
    """
    Create a dummy (untrained) model for testing purposes.
    
    Args:
        model_type: Type of model to create
        save_path: Optional path to save the model
        
    Returns:
        Initialized model
    """
    if model_type == 'cnn':
        model = AudioCNN()
    elif model_type == 'rnn':
        model = AudioRNN()
    elif model_type == 'hybrid':
        model = HybridAudioModel()
    else:
        raise ValueError(f"Unknown model type: {model_type}")
    
    if save_path:
        torch.save({
            'model_state_dict': model.state_dict(),
            'model_type': model_type
        }, save_path)
        logger.info(f"Dummy model saved to {save_path}")
    
    return model


# Example usage
if __name__ == "__main__":
    # Create dummy models for testing
    import os
    
    models_dir = "converted_models"
    os.makedirs(models_dir, exist_ok=True)
    
    create_dummy_audio_model('cnn', f'{models_dir}/audio_cnn.pth')
    create_dummy_audio_model('rnn', f'{models_dir}/audio_rnn.pth')
    create_dummy_audio_model('hybrid', f'{models_dir}/audio_hybrid.pth')
    
    print("Dummy audio models created successfully!")
