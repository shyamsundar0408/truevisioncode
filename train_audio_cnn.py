"""
Training script for Audio CNN deepfake detection model.

This script trains an audio deepfake detection model on mel-spectrograms
extracted from audio files.
"""

import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader
import numpy as np
import os
import logging
from pathlib import Path
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, roc_auc_score
from tqdm import tqdm
import mlflow
import mlflow.pytorch

from audio_models import AudioCNN
from audio_processor import AudioProcessor, preprocess_audio_for_model

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class AudioDataset(Dataset):
    """
    PyTorch Dataset for audio files.
    """
    
    def __init__(self, file_paths, labels, processor, target_length=3, augment=False):
        """
        Args:
            file_paths: List of paths to audio files
            labels: List of labels (0=Real, 1=Fake)
            processor: AudioProcessor instance
            target_length: Target audio length in seconds
            augment: Whether to apply data augmentation
        """
        self.file_paths = file_paths
        self.labels = labels
        self.processor = processor
        self.target_length = target_length
        self.augment = augment
    
    def __len__(self):
        return len(self.file_paths)
    
    def __getitem__(self, idx):
        try:
            # Load audio
            audio, sr = self.processor.load_audio(self.file_paths[idx])
            
            # Apply augmentation if enabled
            if self.augment and np.random.rand() > 0.5:
                audio = self.augment_audio(audio, sr)
            
            # Preprocess for model
            mel_spec = preprocess_audio_for_model(audio, sr, self.target_length, self.processor)
            
            # Convert to tensor
            mel_tensor = torch.FloatTensor(mel_spec).unsqueeze(0)  # Add channel dimension
            label = torch.FloatTensor([self.labels[idx]])
            
            return mel_tensor, label
        except Exception as e:
            logger.error(f"Error loading {self.file_paths[idx]}: {e}")
            # Return a zero tensor if loading fails
            mel_tensor = torch.zeros(1, 128, int(self.target_length * 16000 / 512))
            label = torch.FloatTensor([self.labels[idx]])
            return mel_tensor, label
    
    def augment_audio(self, audio, sr):
        """Apply random augmentation to audio."""
        augmentations = []
        
        # Time stretching (50% chance)
        if np.random.rand() > 0.5:
            import librosa
            rate = np.random.uniform(0.9, 1.1)
            audio = librosa.effects.time_stretch(audio, rate=rate)
        
        # Pitch shifting (50% chance)
        if np.random.rand() > 0.5:
            import librosa
            n_steps = np.random.randint(-2, 3)
            audio = librosa.effects.pitch_shift(audio, sr=sr, n_steps=n_steps)
        
        # Add Gaussian noise (30% chance)
        if np.random.rand() > 0.7:
            noise = np.random.normal(0, 0.005, audio.shape)
            audio = audio + noise
        
        return audio


def load_dataset(dataset_dir, test_size=0.2, val_size=0.1):
    """
    Load audio dataset from directory structure:
    dataset_dir/
        real/
            audio1.wav
            audio2.wav
            ...
        fake/
            audio1.wav
            audio2.wav
            ...
    
    Args:
        dataset_dir: Root directory of dataset
        test_size: Fraction of data for testing
        val_size: Fraction of training data for validation
        
    Returns:
        train_files, train_labels, val_files, val_labels, test_files, test_labels
    """
    dataset_path = Path(dataset_dir)
    
    real_dir = dataset_path / 'real'
    fake_dir = dataset_path / 'fake'
    
    # Get all audio files
    real_files = list(real_dir.glob('*.wav')) + list(real_dir.glob('*.mp3')) + list(real_dir.glob('*.m4a'))
    fake_files = list(fake_dir.glob('*.wav')) + list(fake_dir.glob('*.mp3')) + list(fake_dir.glob('*.m4a'))
    
    real_files = [str(f) for f in real_files]
    fake_files = [str(f) for f in fake_files]
    
    logger.info(f"Found {len(real_files)} real and {len(fake_files)} fake audio files")
    
    # Create labels
    files = real_files + fake_files
    labels = [0] * len(real_files) + [1] * len(fake_files)
    
    # Split into train, val, test
    train_files, test_files, train_labels, test_labels = train_test_split(
        files, labels, test_size=test_size, random_state=42, stratify=labels
    )
    
    train_files, val_files, train_labels, val_labels = train_test_split(
        train_files, train_labels, test_size=val_size, random_state=42, stratify=train_labels
    )
    
    logger.info(f"Dataset split: {len(train_files)} train, {len(val_files)} val, {len(test_files)} test")
    
    return train_files, train_labels, val_files, val_labels, test_files, test_labels


def train_model(model, train_loader, val_loader, device, num_epochs=30, learning_rate=0.001):
    """
    Train the model.
    
    Args:
        model: PyTorch model
        train_loader: Training data loader
        val_loader: Validation data loader
        device: Device to train on
        num_epochs: Number of training epochs
        learning_rate: Learning rate
        
    Returns:
        Trained model
    """
    criterion = nn.BCEWithLogitsLoss()
    optimizer = optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=0.01)
    scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode='min', factor=0.5, patience=3)
    
    best_val_loss = float('inf')
    best_model_state = None
    
    for epoch in range(num_epochs):
        # Training phase
        model.train()
        train_loss = 0.0
        train_preds = []
        train_targets = []
        
        train_pbar = tqdm(train_loader, desc=f'Epoch {epoch+1}/{num_epochs} [Train]')
        for batch_idx, (data, target) in enumerate(train_pbar):
            data, target = data.to(device), target.to(device)
            
            optimizer.zero_grad()
            output = model(data)
            loss = criterion(output, target)
            loss.backward()
            optimizer.step()
            
            train_loss += loss.item()
            
            # Collect predictions
            preds = torch.sigmoid(output).detach().cpu().numpy()
            train_preds.extend(preds)
            train_targets.extend(target.cpu().numpy())
            
            train_pbar.set_postfix({'loss': train_loss / (batch_idx + 1)})
        
        train_loss /= len(train_loader)
        train_acc = accuracy_score(train_targets, np.array(train_preds) > 0.5)
        
        # Validation phase
        model.eval()
        val_loss = 0.0
        val_preds = []
        val_targets = []
        
        with torch.no_grad():
            val_pbar = tqdm(val_loader, desc=f'Epoch {epoch+1}/{num_epochs} [Val]')
            for batch_idx, (data, target) in enumerate(val_pbar):
                data, target = data.to(device), target.to(device)
                
                output = model(data)
                loss = criterion(output, target)
                val_loss += loss.item()
                
                preds = torch.sigmoid(output).cpu().numpy()
                val_preds.extend(preds)
                val_targets.extend(target.cpu().numpy())
                
                val_pbar.set_postfix({'loss': val_loss / (batch_idx + 1)})
        
        val_loss /= len(val_loader)
        val_acc = accuracy_score(val_targets, np.array(val_preds) > 0.5)
        
        # Calculate metrics
        val_preds_binary = np.array(val_preds) > 0.5
        val_precision = precision_score(val_targets, val_preds_binary)
        val_recall = recall_score(val_targets, val_preds_binary)
        val_f1 = f1_score(val_targets, val_preds_binary)
        val_auc = roc_auc_score(val_targets, val_preds)
        
        # Log metrics
        logger.info(f"Epoch {epoch+1}/{num_epochs}")
        logger.info(f"Train Loss: {train_loss:.4f}, Train Acc: {train_acc:.4f}")
        logger.info(f"Val Loss: {val_loss:.4f}, Val Acc: {val_acc:.4f}")
        logger.info(f"Val Precision: {val_precision:.4f}, Val Recall: {val_recall:.4f}")
        logger.info(f"Val F1: {val_f1:.4f}, Val AUC: {val_auc:.4f}")
        
        # MLflow logging
        mlflow.log_metrics({
            'train_loss': train_loss,
            'train_accuracy': train_acc,
            'val_loss': val_loss,
            'val_accuracy': val_acc,
            'val_precision': val_precision,
            'val_recall': val_recall,
            'val_f1': val_f1,
            'val_auc': val_auc,
            'learning_rate': optimizer.param_groups[0]['lr']
        }, step=epoch)
        
        # Learning rate scheduling
        scheduler.step(val_loss)
        
        # Save best model
        if val_loss < best_val_loss:
            best_val_loss = val_loss
            best_model_state = model.state_dict().copy()
            logger.info(f"New best model with val_loss: {val_loss:.4f}")
    
    # Load best model
    if best_model_state is not None:
        model.load_state_dict(best_model_state)
    
    return model


def evaluate_model(model, test_loader, device):
    """
    Evaluate the model on test set.
    
    Args:
        model: Trained model
        test_loader: Test data loader
        device: Device
        
    Returns:
        Dictionary of evaluation metrics
    """
    model.eval()
    test_preds = []
    test_targets = []
    
    with torch.no_grad():
        for data, target in tqdm(test_loader, desc='Testing'):
            data, target = data.to(device), target.to(device)
            output = model(data)
            preds = torch.sigmoid(output).cpu().numpy()
            test_preds.extend(preds)
            test_targets.extend(target.cpu().numpy())
    
    test_preds = np.array(test_preds)
    test_targets = np.array(test_targets)
    test_preds_binary = test_preds > 0.5
    
    metrics = {
        'accuracy': accuracy_score(test_targets, test_preds_binary),
        'precision': precision_score(test_targets, test_preds_binary),
        'recall': recall_score(test_targets, test_preds_binary),
        'f1': f1_score(test_targets, test_preds_binary),
        'auc': roc_auc_score(test_targets, test_preds)
    }
    
    logger.info("Test Set Evaluation:")
    for metric, value in metrics.items():
        logger.info(f"{metric.capitalize()}: {value:.4f}")
    
    return metrics


def main():
    """Main training function."""
    
    # Configuration
    DATASET_DIR = '/kaggle/input/audio-deepfake-dataset'  # Update this path
    BATCH_SIZE = 32
    NUM_EPOCHS = 30
    LEARNING_RATE = 0.001
    TARGET_LENGTH = 3  # seconds
    SAMPLE_RATE = 16000
    
    # Set device
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    logger.info(f"Using device: {device}")
    
    # Initialize audio processor
    processor = AudioProcessor(sample_rate=SAMPLE_RATE)
    
    # Load dataset
    logger.info("Loading dataset...")
    train_files, train_labels, val_files, val_labels, test_files, test_labels = load_dataset(DATASET_DIR)
    
    # Create datasets
    train_dataset = AudioDataset(train_files, train_labels, processor, TARGET_LENGTH, augment=True)
    val_dataset = AudioDataset(val_files, val_labels, processor, TARGET_LENGTH, augment=False)
    test_dataset = AudioDataset(test_files, test_labels, processor, TARGET_LENGTH, augment=False)
    
    # Create data loaders
    train_loader = DataLoader(train_dataset, batch_size=BATCH_SIZE, shuffle=True, num_workers=2)
    val_loader = DataLoader(val_dataset, batch_size=BATCH_SIZE, shuffle=False, num_workers=2)
    test_loader = DataLoader(test_dataset, batch_size=BATCH_SIZE, shuffle=False, num_workers=2)
    
    # Initialize model
    model = AudioCNN(n_mels=128, dropout=0.3).to(device)
    logger.info(f"Model initialized with {sum(p.numel() for p in model.parameters())} parameters")
    
    # Start MLflow run
    mlflow.set_experiment("audio_deepfake_detection")
    with mlflow.start_run():
        # Log parameters
        mlflow.log_params({
            'model_type': 'AudioCNN',
            'batch_size': BATCH_SIZE,
            'num_epochs': NUM_EPOCHS,
            'learning_rate': LEARNING_RATE,
            'sample_rate': SAMPLE_RATE,
            'target_length': TARGET_LENGTH,
            'n_mels': 128
        })
        
        # Train model
        logger.info("Starting training...")
        model = train_model(model, train_loader, val_loader, device, NUM_EPOCHS, LEARNING_RATE)
        
        # Evaluate model
        logger.info("Evaluating on test set...")
        test_metrics = evaluate_model(model, test_loader, device)
        
        # Log test metrics
        mlflow.log_metrics({f'test_{k}': v for k, v in test_metrics.items()})
        
        # Save model
        model_path = 'audio_cnn_trained.pth'
        torch.save({
            'model_state_dict': model.state_dict(),
            'model_type': 'AudioCNN',
            'config': {
                'n_mels': 128,
                'dropout': 0.3,
                'sample_rate': SAMPLE_RATE,
                'target_length': TARGET_LENGTH
            },
            'test_metrics': test_metrics
        }, model_path)
        
        logger.info(f"Model saved to {model_path}")
        mlflow.log_artifact(model_path)
        
        # Log model to MLflow
        mlflow.pytorch.log_model(model, "model")
    
    logger.info("Training complete!")


if __name__ == "__main__":
    main()
