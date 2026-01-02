#!/usr/bin/env python3
"""
Audio File Converter and Validator for TRUE VISION

This script helps convert audio files to the optimal format for deepfake detection.
It validates files and converts them to 16kHz mono WAV format.

Usage:
    python convert_audio.py input.mp3
    python convert_audio.py input.mp3 output.wav
    python convert_audio.py --validate input.mp3
    python convert_audio.py --batch *.mp3
"""

import argparse
import subprocess
import os
import sys
import glob
from pathlib import Path

def check_ffmpeg():
    """Check if FFmpeg is installed"""
    try:
        result = subprocess.run(
            ['ffmpeg', '-version'],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=5
        )
        return result.returncode == 0
    except:
        return False

def validate_audio(input_file):
    """Validate audio file using FFprobe"""
    if not os.path.exists(input_file):
        print(f"❌ Error: File '{input_file}' does not exist")
        return False
    
    try:
        result = subprocess.run(
            ['ffprobe', '-v', 'error', '-show_entries',
             'format=duration,bit_rate,format_name', '-show_entries',
             'stream=sample_rate,channels,codec_name',
             '-of', 'default=noprint_wrappers=1', input_file],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=10
        )
        
        if result.returncode == 0:
            output = result.stdout.decode('utf-8')
            print(f"\n✅ Valid audio file: {input_file}")
            print("Audio Information:")
            print(output)
            return True
        else:
            print(f"❌ Invalid or corrupted audio file: {input_file}")
            print(result.stderr.decode('utf-8'))
            return False
    except Exception as e:
        print(f"❌ Error validating file: {e}")
        return False

def convert_audio(input_file, output_file=None, duration=None, verbose=False):
    """
    Convert audio to optimal format for deepfake detection
    
    Args:
        input_file: Path to input audio file
        output_file: Path to output file (optional)
        duration: Maximum duration in seconds (optional)
        verbose: Show FFmpeg output
    """
    if not os.path.exists(input_file):
        print(f"❌ Error: Input file '{input_file}' does not exist")
        return False
    
    # Generate output filename if not provided
    if output_file is None:
        input_path = Path(input_file)
        output_file = str(input_path.parent / f"{input_path.stem}_converted.wav")
    
    # Ensure output has .wav extension
    if not output_file.lower().endswith('.wav'):
        output_file += '.wav'
    
    print(f"\n🔄 Converting: {input_file}")
    print(f"📁 Output: {output_file}")
    
    # Build FFmpeg command
    cmd = [
        'ffmpeg', '-y',  # Overwrite output
        '-i', input_file,
        '-ar', '16000',  # 16kHz sample rate
        '-ac', '1',       # Mono
        '-acodec', 'pcm_s16le',  # PCM 16-bit
    ]
    
    # Add duration limit if specified
    if duration:
        cmd.extend(['-t', str(duration)])
    
    cmd.append(output_file)
    
    try:
        # Run conversion
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE if not verbose else None,
            stderr=subprocess.PIPE if not verbose else None,
            timeout=60
        )
        
        if result.returncode == 0:
            file_size = os.path.getsize(output_file) / 1024  # KB
            print(f"✅ Conversion successful!")
            print(f"   Output: {output_file}")
            print(f"   Size: {file_size:.1f} KB")
            return True
        else:
            print(f"❌ Conversion failed!")
            if not verbose and result.stderr:
                print(f"Error: {result.stderr.decode('utf-8')}")
            return False
            
    except subprocess.TimeoutExpired:
        print("❌ Conversion timed out (>60 seconds)")
        return False
    except Exception as e:
        print(f"❌ Error during conversion: {e}")
        return False

def batch_convert(pattern, output_dir=None, duration=None):
    """Convert multiple files matching a pattern"""
    files = glob.glob(pattern)
    
    if not files:
        print(f"❌ No files found matching pattern: {pattern}")
        return
    
    print(f"\n📦 Found {len(files)} files to convert")
    
    # Create output directory if specified
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)
    
    successful = 0
    failed = 0
    
    for input_file in files:
        # Generate output filename
        if output_dir:
            filename = Path(input_file).stem + "_converted.wav"
            output_file = os.path.join(output_dir, filename)
        else:
            output_file = None
        
        if convert_audio(input_file, output_file, duration):
            successful += 1
        else:
            failed += 1
        print()  # Empty line between files
    
    print(f"\n{'='*50}")
    print(f"📊 Batch conversion complete!")
    print(f"   ✅ Successful: {successful}")
    print(f"   ❌ Failed: {failed}")
    print(f"{'='*50}")

def main():
    parser = argparse.ArgumentParser(
        description="Convert and validate audio files for TRUE VISION deepfake detection",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Convert single file (auto-generates output name)
  python convert_audio.py audio.mp3
  
  # Convert with specific output name
  python convert_audio.py audio.mp3 converted.wav
  
  # Validate file without converting
  python convert_audio.py --validate audio.mp3
  
  # Convert with duration limit (30 seconds)
  python convert_audio.py --duration 30 audio.mp3
  
  # Batch convert all MP3 files
  python convert_audio.py --batch "*.mp3"
  
  # Batch convert to specific directory
  python convert_audio.py --batch "*.mp3" --output-dir converted/
        """
    )
    
    parser.add_argument('input', nargs='?', help='Input audio file')
    parser.add_argument('output', nargs='?', help='Output file (optional)')
    parser.add_argument('--validate', action='store_true', 
                       help='Validate file without converting')
    parser.add_argument('--batch', metavar='PATTERN',
                       help='Batch convert files matching pattern')
    parser.add_argument('--output-dir', metavar='DIR',
                       help='Output directory for batch conversion')
    parser.add_argument('--duration', type=float, metavar='SECONDS',
                       help='Limit audio duration (seconds)')
    parser.add_argument('--verbose', '-v', action='store_true',
                       help='Show FFmpeg output')
    
    args = parser.parse_args()
    
    # Check FFmpeg installation
    if not check_ffmpeg():
        print("❌ Error: FFmpeg is not installed or not in PATH")
        print("\nInstallation instructions:")
        print("  macOS:   brew install ffmpeg")
        print("  Ubuntu:  sudo apt-get install ffmpeg")
        print("  Windows: Download from https://ffmpeg.org/download.html")
        sys.exit(1)
    
    print("="*50)
    print("🎵 TRUE VISION Audio Converter")
    print("="*50)
    
    # Batch conversion mode
    if args.batch:
        batch_convert(args.batch, args.output_dir, args.duration)
        return
    
    # Require input file for other modes
    if not args.input:
        parser.print_help()
        sys.exit(1)
    
    # Validation mode
    if args.validate:
        validate_audio(args.input)
        return
    
    # Conversion mode
    success = convert_audio(args.input, args.output, args.duration, args.verbose)
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()
