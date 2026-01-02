import streamlit as st
import torch
import torch.nn as nn
from PIL import Image
import os
import mlflow
from data_handler import get_transforms
import glob
import logging
import sys
import warnings
# import mediapipe as mp
import numpy as np
import cv2
from feature_visualization import get_feature_maps, display_feature_maps
from video_processor import VideoProcessor
from audio_processor import AudioProcessor, load_and_process_audio, validate_audio_file
from audio_models import AudioDeepfakeDetector, create_dummy_audio_model
import subprocess
import gc
import time
from contextlib import contextmanager
import tempfile

# Configure memory management
torch.backends.cudnn.benchmark = False
torch.backends.cudnn.deterministic = True

# Run setup script if models don't exist
if not os.path.exists("converted_models"):
    try:
        subprocess.run(['bash', 'setup.sh'], check=True)
    except subprocess.CalledProcessError as e:
        st.error(f"Error running setup script: {str(e)}")
        st.stop()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Suppress specific warnings
warnings.filterwarnings('ignore', category=UserWarning, module='timm')
warnings.filterwarnings('ignore', category=UserWarning, module='huggingface_hub')
warnings.filterwarnings('ignore', category=FutureWarning, module='torch.serialization')

# Initialize OpenCV Face Detection
face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')

# mp_face_detection = mp.solutions.face_detection
# mp_drawing = mp.solutions.drawing_utils

# Set page config
st.set_page_config(
    page_title="TRUE VISION DETECTION",
    page_icon="🔍",
    layout="wide"
)

# Custom CSS for better styling
st.markdown("""
    <style>
        /* Control maximum size of all images */
        .stImage > img {
            max-height: 300px !important;
            max-width: 100% !important;
            width: auto !important;
            object-fit: contain;
        }
        
        /* Specific control for face grid images */
        .face-grid-image > img {
            max-height: 200px !important;
            max-width: 100% !important;
            width: auto !important;
            object-fit: contain;
        }
        
        /* Feature map images */
        .feature-map-image > img {
            max-height: 150px !important;
            max-width: 100% !important;
            width: auto !important;
            object-fit: contain;
        }
        
        div.stMarkdown {
            max-width: 100%;
        }
        div[data-testid="column"] {
            background-color: #1e1e1e;
            padding: 15px;
            border-radius: 10px;
            margin: 5px;
            border: 1px solid #333;
        }
        div[data-testid="column"] h4 {
            color: #ffffff;
        }
        div[data-testid="column"] p {
            color: #e0e0e0;
        }
    </style>
""", unsafe_allow_html=True)

# Constants
MODEL_IMAGE_SIZES = {
    "xception": 299,
    "efficientnet": 300,
    "swin": 224,
    "cross_attention": 224,
    "cnn_transformer": 224
}

SESSION_TIMEOUT = 3600  # 1 hour in seconds
LAST_ACTIVITY_KEY = "last_activity"
SESSION_DATA_KEY = "session_data"

@contextmanager
def cleanup_on_exit():
    """Context manager to ensure cleanup when processing is done"""
    try:
        yield
    finally:
        # Clear memory
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        gc.collect()

def init_session_state():
    """Initialize or update session state"""
    if LAST_ACTIVITY_KEY not in st.session_state:
        st.session_state[LAST_ACTIVITY_KEY] = time.time()
    if SESSION_DATA_KEY not in st.session_state:
        st.session_state[SESSION_DATA_KEY] = {}
    
    # Update last activity
    st.session_state[LAST_ACTIVITY_KEY] = time.time()

def check_session_timeout():
    """Check if session has timed out"""
    if LAST_ACTIVITY_KEY in st.session_state:
        last_activity = st.session_state[LAST_ACTIVITY_KEY]
        if time.time() - last_activity > SESSION_TIMEOUT:
            # Clear session state
            st.session_state[SESSION_DATA_KEY] = {}
            st.session_state[LAST_ACTIVITY_KEY] = time.time()
            return True
    return False

def clear_session_data():
    """Clear session-specific data"""
    if SESSION_DATA_KEY in st.session_state:
        st.session_state[SESSION_DATA_KEY] = {}
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    gc.collect()

@st.cache_resource
def get_cached_model(model_path, model_type):
    """Cache and share model instances across sessions"""
    try:
        # Initialize model based on type
        model = None
        if model_type == "xception":
            from train_xception import DeepfakeXception
            model = DeepfakeXception(pretrained=False)
        elif model_type == "efficientnet":
            from train_efficientnet import DeepfakeEfficientNet
            model = DeepfakeEfficientNet(pretrained=False)
        elif model_type == "swin":
            from train_swin import DeepfakeSwin
            model = DeepfakeSwin(pretrained=False)
        elif model_type == "cross_attention":
            from train_cross_attention import DeepfakeCrossAttention
            model = DeepfakeCrossAttention(pretrained=False)
        elif model_type == "cnn_transformer":
            from train_cnn_transformer import DeepfakeCNNTransformer
            model = DeepfakeCNNTransformer(pretrained=False)
            
        if model is None:
            return None
            
        # Load state dict
        state_dict = torch.load(model_path, map_location='cpu', weights_only=True)
        model.load_state_dict(state_dict, strict=False)
        model.eval()
        
        return model
    except Exception as e:
        return None

def extract_face(image, padding=0.1):
    """Extract face from image using OpenCV Haarcascade with padding"""
    # Convert PIL Image to cv2 format
    img_cv = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
    height, width = img_cv.shape[:2]
    
    # Convert to grayscale for detection
    gray = cv2.cvtColor(img_cv, cv2.COLOR_BGR2GRAY)
    
    # Detect faces
    faces = face_cascade.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(30, 30)
    )
    
    if len(faces) == 0:
        return None, None
        
    # Get the largest face
    faces = sorted(faces, key=lambda x: x[2] * x[3], reverse=True)
    x, y, w, h = faces[0]
        
    # Calculate padding with bounds checking
    pad_w = max(int(w * padding), 0)
    pad_h = max(int(h * padding), 0)
    
    # Convert coordinates with padding
    x_pad = max(0, x - pad_w)
    y_pad = max(0, y - pad_h)
    w_pad = min(w + (2 * pad_w), width - x_pad)
    h_pad = min(h + (2 * pad_h), height - y_pad)
    
    # Additional checks for valid dimensions
    if w_pad <= 0 or h_pad <= 0 or x_pad >= width or y_pad >= height:
        return None, None
    
    # Extract face region with padding
    try:
        face_region = img_cv[y_pad:y_pad+h_pad, x_pad:x_pad+w_pad]
        if face_region.size == 0:  # Check if region is empty
            return None, None
            
        # Convert back to RGB for PIL
        face_region_rgb = cv2.cvtColor(face_region, cv2.COLOR_BGR2RGB)
        face_pil = Image.fromarray(face_region_rgb)
        
        # Create visualization
        img_cv_viz = img_cv.copy()
        cv2.rectangle(img_cv_viz, (x, y), (x+w, y+h), (0, 255, 0), 2)
        img_viz = cv2.cvtColor(img_cv_viz, cv2.COLOR_BGR2RGB)
        
        return face_pil, Image.fromarray(img_viz)
    except Exception as e:
        logger.error(f"Error in face extraction: {str(e)}")
        return None, None

def resize_image_for_display(image, max_size=300):
    """Resize image for display while maintaining aspect ratio"""
    width, height = image.size
    if width > height:
        if width > max_size:
            ratio = max_size / width
            new_size = (max_size, int(height * ratio))
    else:
        if height > max_size:
            ratio = max_size / height
            new_size = (int(width * ratio), max_size)
    
    if width > max_size or height > max_size:
        image = image.resize(new_size, Image.Resampling.LANCZOS)
    return image

def process_image(image, model_type):
    """Process uploaded image using the same transforms as training"""
    try:
        # Get correct image size for model
        img_size = MODEL_IMAGE_SIZES.get(model_type, 224)
        transform = get_transforms(img_size)
        transformed_image = transform(image).unsqueeze(0)
        logger.info(f"Successfully processed image for {model_type} (size: {img_size})")
        return transformed_image
    except Exception as e:
        logger.error(f"Error processing image: {str(e)}")
        return None

def load_model(model_path, model_type):
    """Load a model using the cached function"""
    return get_cached_model(model_path, model_type)

def format_confidence(confidence):
    """Format confidence score with color based on value"""
    if confidence >= 0.8:
        color = "#00ffff"  # Bright cyan
    elif confidence >= 0.6:
        color = "#00bfff"  # Deep sky blue
    else:
        color = "#87ceeb"  # Sky blue
    return f'<span style="color: {color}; font-weight: bold;">{confidence:.1%}</span>'

def format_prediction(prediction):
    """Format prediction with color (red for FAKE, green for REAL)"""
    color = "#ff4444" if prediction == "FAKE" else "#00ff9d"  # Bright red for FAKE, Bright green for REAL
    return f'<span style="color: {color}; font-weight: bold; font-size: 1.1em;">{prediction}</span>'

def display_final_verdict(predictions):
    """Display a consolidated final verdict based on multiple model predictions"""
    if not predictions:
        return

    # Calculate average fake probability
    total_fake_prob = 0
    count = 0
    
    for p in predictions:
        # Get probability of being FAKE
        if 'fake_probability' in p:
            prob = p['fake_probability']
        elif 'prediction' in p and 'confidence' in p:
            # Infer from prediction and confidence
            if p['prediction'] == 'FAKE':
                prob = p['confidence']
            else:
                prob = 1.0 - p['confidence']
        else:
            continue
            
        total_fake_prob += prob
        count += 1
    
    if count == 0:
        return

    avg_fake_prob = total_fake_prob / count
    final_prediction = "FAKE" if avg_fake_prob > 0.5 else "REAL"
    final_confidence = avg_fake_prob if final_prediction == "FAKE" else 1.0 - avg_fake_prob
    
    color = "#ff4444" if final_prediction == "FAKE" else "#00ff9d"
    icon = "⚠️" if final_prediction == "FAKE" else "✅"
    
    st.markdown(f"""
    <div style='background-color: #1e1e1e; padding: 20px; border-radius: 10px; border: 2px solid {color}; text-align: center; margin-bottom: 20px;'>
        <h2 style='color: {color}; margin: 0;'>{icon} FINAL VERDICT: {final_prediction}</h2>
        <p style='color: #e0e0e0; font-size: 1.2em; margin-top: 10px;'>
            Confidence: <strong>{final_confidence:.1%}</strong>
        </p>
    </div>
    """, unsafe_allow_html=True)

def main():
    # Initialize session state
    init_session_state()
    
    # Check for timeout
    if check_session_timeout():
        st.warning("Your session has timed out. Please reload the page.")
        return

    st.title("🔍 DEEP FAKE - Multimodal Deepfake Detection")
    st.write("Advanced deepfake detection system analyzing images, videos, audio, and multimodal content using state-of-the-art deep learning models.")
    
    # Create tabs for different input types
    tab1, tab2, tab3, tab4 = st.tabs(["🖼️ Image Analysis", "🎥 Video Analysis", "🎵 Audio Analysis", "🎬 Multimodal Analysis"])
    
    with tab1:
        st.write("### Image Deepfake Detection")
        st.write("Upload an image containing a face to analyze whether it's real or manipulated.")
        uploaded_file = st.file_uploader("Choose an image...", type=["jpg", "jpeg", "png"], key="image_uploader")
        
        if uploaded_file is not None:
            with cleanup_on_exit():
                process_image_input(uploaded_file)
    
    with tab2:
        st.write("### Video Deepfake Detection")
        st.write("Upload a video file to analyze frames for deepfake manipulation.")
        uploaded_file = st.file_uploader("Choose a video...", type=["mp4", "avi", "mov"], key="video_uploader")
        
        if uploaded_file is not None:
            with cleanup_on_exit():
                process_video_input(uploaded_file)
    
    with tab3:
        st.write("### Audio Deepfake Detection")
        st.write("Upload an audio file or record audio to detect synthetic speech, voice cloning, and AI-generated audio.")
        process_audio_input()
    
    with tab4:
        st.write("### Multimodal Deepfake Detection")
        st.write("Upload a video with audio to perform comprehensive analysis on both visual and audio components.")
        uploaded_file = st.file_uploader("Choose a video with audio...", type=["mp4", "avi", "mov"], key="multimodal_uploader")
        
        if uploaded_file is not None:
            with cleanup_on_exit():
                process_multimodal_input(uploaded_file)

def process_video_input(video_file):
    try:
        # Store video path in session state
        if 'video_path' not in st.session_state[SESSION_DATA_KEY]:
            st.session_state[SESSION_DATA_KEY]['video_path'] = None
        
        # Get number of frames from user with a start button
        col1, col2 = st.columns([3, 1])
        with col1:
            num_frames = st.slider("Number of frames to analyze", min_value=10, max_value=300, value=100, step=10,
                                help="More frames = more accurate but slower processing")
        with col2:
            start_button = st.button("Start Processing", type="primary")
        
        if not start_button:
            return
        
        # Create progress bars
        st.write("### Processing Video")
        progress_load = st.progress(0)
        status_load = st.empty()
        progress_extract = st.progress(0)
        status_extract = st.empty()
        progress_faces = st.progress(0)
        status_faces = st.empty()
        progress_process = st.progress(0)
        status_process = st.empty()
        
        # Initialize video processor
        video_processor = VideoProcessor(num_frames=num_frames)
        
        # Save uploaded video
        video_path = video_processor.save_uploaded_video(video_file)
        
        # Load models with progress tracking
        status_load.text("Loading models: Initializing...")
        progress_load.progress(0.1)
        
        # Load models
        converted_dir = "converted_models"
        if not os.path.exists(converted_dir):
            st.error("Please run convert_models.py first to convert the models!")
            return
        
        model_files = glob.glob(os.path.join(converted_dir, "*_converted.pth"))
        if not model_files:
            st.error("No converted models found! Please run convert_models.py first.")
            return
        
        # Load all models with progress tracking
        models_data = []
        total_models = len(model_files)
        for i, model_path in enumerate(model_files):
            model_type = os.path.basename(model_path).replace("_converted.pth", "")
            status_load.text(f"Loading models: {model_type.upper()}")
            progress_load.progress((i + 1) / (total_models + 1))
            
            model = load_model(model_path, model_type)
            if model is not None:
                models_data.append({
                    'model': model,
                    'model_type': model_type,
                    'image_size': MODEL_IMAGE_SIZES[model_type]
                })
        
        progress_load.progress(1.0)
        status_load.text("Models loaded successfully!")
        
        if not models_data:
            st.error("No models could be loaded! Please check the model files.")
            return
        
        def update_progress(progress_bar, status_placeholder, stage):
            def callback(progress):
                progress_bar.progress(progress)
                status_placeholder.text(f"{stage}: {progress:.1%}")
            return callback
        
        # Process video with progress tracking
        progress_callbacks = {
            'extract_frames': update_progress(progress_extract, status_extract, "Extracting frames"),
            'extract_faces': update_progress(progress_faces, status_faces, "Detecting faces"),
            'process_frames': update_progress(progress_process, status_process, "Processing frames")
        }
        
        results, frame_results, faces = video_processor.process_video(
            video_path,
            extract_face_fn=extract_face,
            process_image_fn=process_image,
            models=models_data,
            progress_callbacks=progress_callbacks
        )
        
        # Clear progress bars and status messages
        progress_load.empty()
        status_load.empty()
        progress_extract.empty()
        status_extract.empty()
        progress_faces.empty()
        status_faces.empty()
        progress_process.empty()
        status_process.empty()
        
        if results:
            # Display Final Verdict
            display_final_verdict(results)
            
            # Create tabs for different views
            pred_tab, faces_tab = st.tabs(["Predictions", "Detected Faces"])
            
            with pred_tab:
                st.write("### Model Predictions")
                cols = st.columns(2)
                col_idx = 0
                
                for result in results:
                    with cols[col_idx % 2]:
                        st.markdown(f"""
                        <div style='padding: 15px; border-radius: 10px; border: 1px solid #ddd; margin: 5px 0;'>
                            <h4>{result['model_type'].upper()}</h4>
                            <p>Overall Prediction: {format_prediction(result['prediction'])}<br>
                            Average Confidence: {format_confidence(result['confidence'])}<br>
                            Fake Frames: {result['fake_frame_ratio']:.1%}</p>
                        </div>
                        """, unsafe_allow_html=True)
                    col_idx += 1
            
            with faces_tab:
                st.write("### Sample Detected Faces")
                # Display a subset of detected faces in a grid
                n_sample_faces = min(12, len(faces))  # Show up to 12 faces
                sample_indices = np.linspace(0, len(faces)-1, n_sample_faces, dtype=int)
                
                # Create grid layout for faces in video processing
                cols = st.columns(4)  # 4 faces per row
                for idx, face_idx in enumerate(sample_indices):
                    with cols[idx % 4]:
                        face = faces[face_idx]
                        resized_face = resize_image_for_display(face, max_size=200)
                        st.markdown('<div class="face-grid-image">', unsafe_allow_html=True)
                        st.image(resized_face, caption=f"Frame {face_idx}", use_container_width=False)
                        st.markdown('</div>', unsafe_allow_html=True)
        else:
            st.warning("No faces could be detected in the video frames.")
        
        # Display final verdict
        display_final_verdict(results)
        
        # Cleanup
        if st.session_state[SESSION_DATA_KEY].get('video_path'):
            try:
                os.unlink(st.session_state[SESSION_DATA_KEY]['video_path'])
                st.session_state[SESSION_DATA_KEY]['video_path'] = None
            except:
                pass
        
        clear_session_data()
        
    except Exception as e:
        st.error(f"An error occurred: {str(e)}")
        logger.error(f"Error processing video: {str(e)}")
        clear_session_data()

def process_image_input(uploaded_file):
    try:
        with cleanup_on_exit():
            # Load and display the image
            image = Image.open(uploaded_file).convert('RGB')
            
            # Extract face
            face_image, viz_image = extract_face(image)
            
            if face_image is None:
                st.error("No face detected in the image. Please upload an image containing a clear face.")
                return
            
            # Create two columns for image and info
            col1, col2 = st.columns([1, 2])
            
            with col1:
                # Display original image with face detection
                st.write("### Original Image with Face Detection")
                st.image(viz_image, use_container_width=False)
                
                # Display extracted face
                st.write("### Extracted Face")
                display_face = resize_image_for_display(face_image)
                st.image(display_face, use_container_width=False)
                st.write(f"Face size: {face_image.size[0]}x{face_image.size[1]}")
            
            with col2:
                # Load all converted models
                converted_dir = "converted_models"
                if not os.path.exists(converted_dir):
                    st.error("Please run convert_models.py first to convert the models!")
                    return
                
                # Find all converted model files
                model_files = glob.glob(os.path.join(converted_dir, "*_converted.pth"))
                if not model_files:
                    st.error("No converted models found! Please run convert_models.py first.")
                    return
                
                st.write("### Model Predictions")
                
                # Create tabs for predictions and visualizations
                pred_tab, viz_tab = st.tabs(["Predictions", "Feature Visualizations"])
                
                with pred_tab:
                    # Create columns for results
                    cols = st.columns(2)
                    col_idx = 0
                    models_loaded = False
                    
                    progress_bar = st.progress(0)
                    predictions_data = []  # Store predictions for later use
                    
                    for i, model_path in enumerate(model_files):
                        # Get model type from filename
                        model_type = os.path.basename(model_path).replace("_converted.pth", "")
                        
                        with st.spinner(f'Processing with {model_type.upper()}...'):
                            model = load_model(model_path, model_type)
                            if model is None:
                                continue
                            
                            models_loaded = True
                            
                            # Process image for this specific model
                            processed_image = process_image(face_image, model_type)
                            if processed_image is None:
                                st.error(f"Failed to process image for {model_type}")
                                continue
                            
                            # Make prediction
                            try:
                                with torch.no_grad():
                                    output = model(processed_image)
                                    probability = torch.sigmoid(output).item()
                                    prediction = "FAKE" if probability > 0.5 else "REAL"
                                    confidence = probability if prediction == "FAKE" else 1 - probability
                                
                                # Store prediction data
                                predictions_data.append({
                                    'model_type': model_type,
                                    'prediction': prediction,
                                    'confidence': confidence,
                                    'fake_probability': probability,
                                    'model': model,
                                    'processed_image': processed_image
                                })
                                
                                # Display results in card format
                                with cols[col_idx % 2]:
                                    st.markdown(f"""
                                    <div style='padding: 15px; border-radius: 10px; border: 1px solid #ddd; margin: 5px 0;'>
                                        <h4>{model_type.upper()}</h4>
                                        <p>Prediction: {format_prediction(prediction)}<br>
                                        Confidence: {format_confidence(confidence)}</p>
                                    </div>
                                    """, unsafe_allow_html=True)
                                col_idx += 1
                                
                            except Exception as e:
                                st.error(f"Error making prediction with {model_type}: {str(e)}")
                        
                        progress_bar.progress((i + 1) / len(model_files))
                    
                    # Display Final Verdict
                    if predictions_data:
                        st.write("---")
                        display_final_verdict(predictions_data)

                
                with viz_tab:
                    if predictions_data:
                        # Filter for CNN models only
                        cnn_predictions = [p for p in predictions_data 
                                        if p['model_type'].lower() in ['xception', 'efficientnet']]
                        
                        if cnn_predictions:
                            # Add model selector for CNN models only
                            selected_model = st.selectbox(
                                "Select CNN Model for Feature Visualization",
                                options=[p['model_type'].upper() for p in cnn_predictions],
                                format_func=lambda x: f"{x} Model"
                            )
                            
                            # Get selected model data
                            model_data = next(p for p in cnn_predictions if p['model_type'].upper() == selected_model)
                            
                            st.write("### Feature Map Visualization")
                            
                            # Add model-specific descriptions
                            if model_data['model_type'].lower() == 'xception':
                                st.markdown("""
                                <div style='background-color: #1e1e1e; padding: 15px; border-radius: 10px; border: 1px solid #333;'>
                                    <h4 style='color: #00bfff; margin-bottom: 10px;'>🔍 Xception Architecture Analysis</h4>
                                    <p style='color: #e0e0e0; margin-bottom: 5px;'>The model processes features through three main flows:</p>
                                    <ol style='color: #e0e0e0;'>
                                        <li><strong style='color: #00ffff;'>Entry Flow:</strong> Captures basic visual elements like edges, textures, and colors</li>
                                        <li><strong style='color: #00ffff;'>Middle Flow:</strong> Processes intermediate features and patterns</li>
                                        <li><strong style='color: #00ffff;'>Exit Flow:</strong> Combines complex features for final classification</li>
                                    </ol>
                                </div>
                                """, unsafe_allow_html=True)
                            else:  # EfficientNet
                                st.markdown("""
                                <div style='background-color: #1e1e1e; padding: 15px; border-radius: 10px; border: 1px solid #333;'>
                                    <h4 style='color: #00bfff; margin-bottom: 10px;'>🔍 EfficientNet Architecture Analysis</h4>
                                    <p style='color: #e0e0e0; margin-bottom: 5px;'>The model processes features through progressive stages:</p>
                                    <ol style='color: #e0e0e0;'>
                                        <li><strong style='color: #00ffff;'>Initial Stage:</strong> Basic feature extraction (edges, colors)</li>
                                        <li><strong style='color: #00ffff;'>Early Stages (1-2):</strong> Simple pattern recognition</li>
                                        <li><strong style='color: #00ffff;'>Middle Stages (3-4):</strong> Complex pattern processing</li>
                                        <li><strong style='color: #00ffff;'>Late Stages (5-6):</strong> High-level feature composition</li>
                                        <li><strong style='color: #00ffff;'>Final Stage:</strong> Feature refinement for classification</li>
                                    </ol>
                                </div>
                                """, unsafe_allow_html=True)
                            
                            st.markdown("""
                            <div style='background-color: #1e1e1e; padding: 15px; border-radius: 10px; border: 1px solid #333; margin-top: 20px;'>
                                <h4 style='color: #00bfff; margin-bottom: 10px;'>🎯 Model's Internal Feature Representations</h4>
                                <p style='color: #e0e0e0;'>
                                    Below are the visualizations of how the model "sees" and processes the image at different stages. 
                                    Brighter areas indicate stronger feature activation, showing what the model considers important for detection.
                                </p>
                            </div>
                            """, unsafe_allow_html=True)
                            
                            # Get feature maps
                            visualizations = get_feature_maps(
                                model_data['model'],
                                model_data['model_type'],
                                model_data['processed_image']
                            )
                            
                            if visualizations:
                                # Sort visualizations by architectural order
                                if model_data['model_type'].lower() == 'xception':
                                    # Sort by flow order
                                    sorted_maps = {}
                                    for k, v in visualizations.items():
                                        if 'entry_' in k:
                                            sorted_maps[k.replace('entry_', '1_')] = v
                                        elif 'middle_' in k:
                                            sorted_maps[k.replace('middle_', '2_')] = v
                                        elif 'exit_' in k:
                                            sorted_maps[k.replace('exit_', '3_')] = v
                                    
                                    # Display all maps in order
                                    display_feature_maps(face_image, dict(sorted(sorted_maps.items())))
                                
                                else:  # EfficientNet
                                    # Sort by stage order
                                    sorted_maps = {}
                                    stage_order = {
                                        'initial': '1',
                                        'stage1': '2',
                                        'stage2': '3',
                                        'stage3': '4',
                                        'stage4': '5',
                                        'stage5': '6',
                                        'stage6': '7',
                                        'final': '8',
                                        'conv_head': '9'
                                    }
                                    
                                    for k, v in visualizations.items():
                                        for stage, order in stage_order.items():
                                            if stage in k:
                                                sorted_maps[f"{order}_{k}"] = v
                                                break
                                    
                                    # Display all maps in order
                                    display_feature_maps(face_image, dict(sorted(sorted_maps.items())))
                            else:
                                st.info("No feature maps available for this model.")
                        else:
                            st.info("Please select a CNN model (Xception or EfficientNet) for feature visualization.")
                    else:
                        st.warning("No models available for visualization.")
                    
                    if not models_loaded:
                        st.error("No models could be loaded! Please check the model files.")
    
    except Exception as e:
        st.error(f"An error occurred: {str(e)}")
        logger.error(f"Error in process_image_input: {str(e)}")
        clear_session_data()

def process_audio_input():
    """Process audio-only input for deepfake detection"""
    try:
        # Audio upload options
        col1, col2 = st.columns(2)
        
        with col1:
            st.write("#### Upload Audio File")
            uploaded_audio = st.file_uploader(
                "Choose an audio file...", 
                type=["mp3", "wav", "ogg", "m4a", "flac"],
                key="audio_file_uploader"
            )
        
        with col2:
            st.write("#### Quick Info")
            st.info("""
            **Supported Formats:** MP3, WAV, OGG, M4A, FLAC
            
            **Detection Capabilities:**
            - Synthetic voice detection
            - Voice cloning identification  
            - AI-generated speech detection
            - Audio manipulation detection
            
            **💡 Best Practices:**
            - WAV format recommended for best results
            - Clear audio with minimal background noise
            - Duration: 3-30 seconds optimal
            """)
        
        if uploaded_audio is not None:
            # Save uploaded audio
            with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(uploaded_audio.name)[1]) as tmp_file:
                tmp_file.write(uploaded_audio.read())
                audio_path = tmp_file.name
            
            try:
                # Validate audio file first
                st.write("### Audio File Validation")
                with st.spinner("Validating audio file..."):
                    validation = validate_audio_file(audio_path)
                
                # Show file info
                if validation['file_info']:
                    info_cols = st.columns(4)
                    with info_cols[0]:
                        if 'size_mb' in validation['file_info']:
                            st.metric("File Size", f"{validation['file_info']['size_mb']:.2f} MB")
                    with info_cols[1]:
                        if 'extension' in validation['file_info']:
                            st.metric("Format", validation['file_info']['extension'].upper())
                    with info_cols[2]:
                        if 'duration' in validation['file_info']:
                            st.metric("Duration", f"{validation['file_info']['duration']:.1f}s")
                    with info_cols[3]:
                        if 'sample_rate' in validation['file_info']:
                            st.metric("Sample Rate", f"{validation['file_info']['sample_rate']} Hz")
                
                # Show validation issues
                if validation['issues']:
                    st.warning("⚠️ **Validation Issues Found:**")
                    for issue in validation['issues']:
                        st.write(f"• {issue}")
                
                # Show recommendations
                if validation['recommendations']:
                    with st.expander("💡 Recommendations", expanded=bool(validation['issues'])):
                        for rec in validation['recommendations']:
                            st.write(f"• {rec}")
                        st.markdown("---")
                        st.markdown("**Quick Fix:** Convert your audio using FFmpeg:")
                        st.code(f"ffmpeg -i '{uploaded_audio.name}' -ar 16000 -ac 1 output.wav", language="bash")
                
                # Only stop if there are critical issues (file doesn't exist, empty file, etc.)
                critical_issues = [issue for issue in validation['issues'] 
                                  if any(keyword in issue.lower() for keyword in 
                                        ['does not exist', 'empty', 'unsupported'])]
                
                if critical_issues:
                    st.error("❌ Cannot process audio due to critical validation issues. Please fix the problems above.")
                    return
                
                # If only metadata reading failed, show warning but continue
                if validation['issues'] and not validation['valid']:
                    st.warning("⚠️ Some validation checks failed, but we'll try to load the file anyway.")
                
                # Initialize audio processor
                processor = AudioProcessor()
                
                # Load and process audio
                st.write("### Audio Analysis")
                
                try:
                    with st.spinner("Loading and analyzing audio..."):
                        # Try to get audio info first (for display purposes)
                        try:
                            audio_info = processor.get_audio_info(audio_path)
                        except Exception:
                            # If getting info fails, set defaults
                            audio_info = {
                                'sample_rate': processor.sample_rate,
                                'channels': 1,
                                'duration': 0,
                                'format': 'Unknown'
                            }
                        
                        # Load audio with enhanced error handling
                        audio, sr = processor.load_audio(audio_path)
                        
                        # Update duration from loaded audio
                        audio_info['duration'] = len(audio) / sr
                        audio_info['sample_rate'] = sr
                        
                except ValueError as ve:
                    st.error("### Audio Loading Failed")
                    st.markdown(str(ve))
                    return
                except Exception as e:
                    st.error("### Unexpected Error")
                    st.markdown(
                        f"An unexpected error occurred while processing the audio file.\n\n"
                        f"**Error Details:** `{str(e)}`\n\n"
                        f"**Troubleshooting Steps:**\n"
                        f"1. ✅ Try converting the file to WAV format\n"
                        f"2. ✅ Ensure the file is not corrupted\n"
                        f"3. ✅ Try a different audio file\n"
                        f"4. ✅ Check that the file is actually an audio file\n"
                    )
                    logger.error(f"Audio loading error: {str(e)}", exc_info=True)
                    return
                
                # Display audio info
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric("Duration", f"{audio_info.get('duration', 0):.2f}s")
                with col2:
                    st.metric("Sample Rate", f"{audio_info.get('sample_rate', 0)} Hz")
                with col3:
                    st.metric("Channels", audio_info.get('channels', 0))
                
                # Visualizations
                st.write("### Audio Visualizations")
                viz_col1, viz_col2 = st.columns(2)
                
                with viz_col1:
                    with st.spinner("Generating waveform..."):
                        waveform_img = processor.plot_waveform(audio, sr)
                        st.image(waveform_img, caption="Audio Waveform", use_container_width=True)
                
                with viz_col2:
                    with st.spinner("Generating spectrogram..."):
                        spectrogram_img = processor.plot_spectrogram(audio, sr)
                        st.image(spectrogram_img, caption="Mel-Spectrogram", use_container_width=True)
                
                # Extract features
                with st.spinner("Extracting audio features..."):
                    features = processor.extract_spectral_features(audio, sr)
                    spectral_viz = processor.plot_spectral_features(features, sr)
                
                with st.expander("📊 Spectral Features Analysis"):
                    st.image(spectral_viz, caption="Spectral Features", use_container_width=True)
                
                # Load audio models and make predictions
                st.write("### Deepfake Detection Results")
                
                # Check for audio models
                audio_model_dir = "converted_models"
                audio_model_files = glob.glob(os.path.join(audio_model_dir, "audio_*.pth"))
                
                if not audio_model_files:
                    st.warning("""
                    **No audio models found!**
                    
                    Audio detection models are not yet trained. To use audio detection:
                    1. Prepare an audio deepfake dataset
                    2. Run `train_audio_cnn.py` to train the model
                    3. Place the trained model in the `converted_models/` directory
                    
                    For demonstration purposes, showing feature analysis only.
                    """)
                else:
                    # Load and run audio models
                    results = []
                    
                    for model_path in audio_model_files:
                        model_type = os.path.basename(model_path).replace('audio_', '').replace('.pth', '')
                        
                        try:
                            with st.spinner(f"Running {model_type.upper()} model..."):
                                detector = AudioDeepfakeDetector(model_path=model_path, model_type=model_type)
                                result = detector.predict(audio, sr)
                                results.append(result)
                        except Exception as e:
                            logger.error(f"Error with audio model {model_type}: {e}")
                            continue
                    
                    if results:
                        # Display Final Verdict
                        display_final_verdict(results)
                        
                        # Display results in cards
                        cols = st.columns(min(len(results), 3))
                        for idx, result in enumerate(results):
                            with cols[idx % 3]:
                                st.markdown(f"""
                                <div style='padding: 15px; border-radius: 10px; border: 1px solid #ddd; margin: 5px 0;'>
                                    <h4>{result['model_type'].upper()}</h4>
                                    <p>Prediction: {format_prediction(result['prediction'])}<br>
                                    Confidence: {format_confidence(result['confidence'])}</p>
                                </div>
                                """, unsafe_allow_html=True)
                
            finally:
                # Cleanup temp file
                if os.path.exists(audio_path):
                    os.unlink(audio_path)
    
    except Exception as e:
        st.error(f"An error occurred during audio processing: {str(e)}")
        logger.error(f"Error in process_audio_input: {str(e)}")

def process_multimodal_input(video_file):
    """Process video with both visual and audio analysis"""
    try:
        st.write("### Multimodal Analysis (Visual + Audio)")
        st.info("This mode analyzes both the video frames and audio track for comprehensive deepfake detection.")
        
        # Get processing parameters
        col1, col2, col3 = st.columns([2, 2, 1])
        with col1:
            num_frames = st.slider(
                "Number of frames to analyze", 
                min_value=10, max_value=200, value=50, step=10,
                key="multimodal_frames"
            )
        with col2:
            audio_duration = st.slider(
                "Audio duration to analyze (seconds)",
                min_value=3, max_value=30, value=10, step=1,
                key="multimodal_audio_duration"
            )
        with col3:
            start_button = st.button("🚀 Start Analysis", type="primary", key="multimodal_start")
        
        if not start_button:
            return
        
        # Initialize processors
        video_processor = VideoProcessor(num_frames=num_frames)
        audio_processor = AudioProcessor()
        
        # Save video
        video_path = video_processor.save_uploaded_video(video_file)
        
        try:
            # Create two columns for parallel analysis
            video_col, audio_col = st.columns(2)
            
            # VIDEO ANALYSIS
            with video_col:
                st.write("#### 🎥 Visual Analysis")
                
                with st.spinner("Processing video frames..."):
                    # Load visual models
                    converted_dir = "converted_models"
                    model_files = glob.glob(os.path.join(converted_dir, "*_converted.pth"))
                    
                    models_data = []
                    for model_path in model_files:
                        model_type = os.path.basename(model_path).replace("_converted.pth", "")
                        model = load_model(model_path, model_type)
                        if model is not None:
                            models_data.append({
                                'model': model,
                                'model_type': model_type,
                                'image_size': MODEL_IMAGE_SIZES[model_type]
                            })
                    
                    if models_data:
                        # Process video
                        visual_results, frame_results, faces = video_processor.process_video(
                            video_path,
                            extract_face_fn=extract_face,
                            process_image_fn=process_image,
                            models=models_data,
                            progress_callbacks={'extract_frames': lambda x: None, 
                                              'extract_faces': lambda x: None,
                                              'process_frames': lambda x: None}
                        )
                        
                        # Display visual results
                        if visual_results:
                            for result in visual_results:
                                st.markdown(f"""
                                <div style='padding: 10px; border-radius: 8px; border: 1px solid #555; margin: 5px 0; background-color: #1e1e1e;'>
                                    <strong>{result['model_type'].upper()}</strong><br>
                                    Prediction: {format_prediction(result['prediction'])}<br>
                                    Confidence: {format_confidence(result['confidence'])}<br>
                                    Fake Frames: {result['fake_frame_ratio']:.1%}
                                </div>
                                """, unsafe_allow_html=True)
                            
                            # Show sample faces
                            with st.expander("Sample Detected Faces"):
                                if faces:
                                    n_sample = min(6, len(faces))
                                    sample_indices = np.linspace(0, len(faces)-1, n_sample, dtype=int)
                                    face_cols = st.columns(3)
                                    for idx, face_idx in enumerate(sample_indices):
                                        with face_cols[idx % 3]:
                                            st.image(resize_image_for_display(faces[face_idx], 150), 
                                                   caption=f"Frame {face_idx}", use_container_width=True)
                        else:
                            st.warning("No faces detected in video")
                    else:
                        st.error("No visual models available")
            
            # AUDIO ANALYSIS
            with audio_col:
                st.write("#### 🎵 Audio Analysis")
                
                with st.spinner("Extracting and analyzing audio..."):
                    # Extract audio from video
                    audio_path = audio_processor.extract_audio_from_video(video_path)
                    
                    if audio_path:
                        try:
                            # Load audio
                            audio, sr = audio_processor.load_audio(audio_path, duration=audio_duration)
                            
                            # Show waveform
                            waveform_img = audio_processor.plot_waveform(audio, sr, figsize=(8, 3))
                            st.image(waveform_img, caption="Audio Waveform", use_container_width=True)
                            
                            # Check for audio models
                            audio_model_files = glob.glob(os.path.join(converted_dir, "audio_*.pth"))
                            
                            if audio_model_files:
                                audio_results = []
                                for model_path in audio_model_files:
                                    model_type = os.path.basename(model_path).replace('audio_', '').replace('.pth', '')
                                    try:
                                        detector = AudioDeepfakeDetector(model_path=model_path, model_type=model_type)
                                        result = detector.predict(audio, sr)
                                        audio_results.append(result)
                                    except Exception as e:
                                        logger.error(f"Audio model error: {e}")
                                
                                # Display audio results
                                if audio_results:
                                    for result in audio_results:
                                        st.markdown(f"""
                                        <div style='padding: 10px; border-radius: 8px; border: 1px solid #555; margin: 5px 0; background-color: #1e1e1e;'>
                                            <strong>{result['model_type'].upper()}</strong><br>
                                            Prediction: {format_prediction(result['prediction'])}<br>
                                            Confidence: {format_confidence(result['confidence'])}
                                        </div>
                                        """, unsafe_allow_html=True)
                                else:
                                    st.info("Audio models processed but no results")
                            else:
                                st.warning("No audio detection models found. Train audio models for audio analysis.")
                        
                        finally:
                            if os.path.exists(audio_path):
                                os.unlink(audio_path)
                    else:
                        st.warning("Could not extract audio from video")
            
            # COMBINED VERDICT
            st.write("### 🎯 Combined Multimodal Verdict")
            
            # Combine results
            all_results = []
            if 'visual_results' in locals() and visual_results:
                all_results.extend(visual_results)
            if 'audio_results' in locals() and audio_results:
                all_results.extend(audio_results)
            
            if all_results:
                display_final_verdict(all_results)
            
            st.info("""
            **Multimodal Analysis:** Combining visual and audio signals provides more robust deepfake detection.
            Deepfakes often have inconsistencies between visual and audio that single-modal analysis might miss.
            """)
            
        finally:
            # Cleanup
            if os.path.exists(video_path):
                os.unlink(video_path)
            clear_session_data()
    
    except Exception as e:
        st.error(f"An error occurred during multimodal processing: {str(e)}")
        logger.error(f"Error in process_multimodal_input: {str(e)}")


if __name__ == "__main__":
    main()
