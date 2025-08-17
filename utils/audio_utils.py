import numpy as np
import wave
import io
import struct
import asyncio
import concurrent.futures
from typing import Optional, Tuple, List, Union
import webrtcvad
import collections
import tempfile
import os
from config.settings import settings

class AudioFormatError(Exception):
    """Custom exception for audio format errors"""
    pass

class AudioProcessor:
    """Utility class for audio processing operations"""
    
    def __init__(self, sample_rate: int = None, channels: int = None):
        self.sample_rate = sample_rate or settings.audio_sample_rate
        self.channels = channels or settings.audio_channels
        self.bit_depth = settings.audio_bit_depth
        
    def validate_audio_format(self, audio_data: bytes) -> bool:
        """Validate audio data format"""
        try:
            if len(audio_data) == 0:
                return False
            
            # Check if data length is consistent with format
            expected_sample_size = self.bit_depth // 8
            if len(audio_data) % expected_sample_size != 0:
                return False
                
            return True
        except Exception:
            return False
    
    def convert_to_numpy(self, audio_data: bytes) -> np.ndarray:
        """Convert audio bytes to numpy array"""
        try:
            if self.bit_depth == 16:
                audio_array = np.frombuffer(audio_data, dtype=np.int16)
            elif self.bit_depth == 32:
                audio_array = np.frombuffer(audio_data, dtype=np.int32)
            else:
                raise AudioFormatError(f"Unsupported bit depth: {self.bit_depth}")
            
            # Reshape for multi-channel audio
            if self.channels > 1:
                audio_array = audio_array.reshape(-1, self.channels)
                
            return audio_array
        except Exception as e:
            raise AudioFormatError(f"Failed to convert audio data: {e}")
    
    def convert_from_numpy(self, audio_array: np.ndarray) -> bytes:
        """Convert numpy array to audio bytes"""
        try:
            if self.bit_depth == 16:
                return audio_array.astype(np.int16).tobytes()
            elif self.bit_depth == 32:
                return audio_array.astype(np.int32).tobytes()
            else:
                raise AudioFormatError(f"Unsupported bit depth: {self.bit_depth}")
        except Exception as e:
            raise AudioFormatError(f"Failed to convert numpy array: {e}")
    
    def normalize_audio(self, audio_data: bytes, target_level: float = 0.8) -> bytes:
        """Normalize audio levels"""
        try:
            audio_array = self.convert_to_numpy(audio_data)
            
            # Calculate current peak level
            peak_level = np.max(np.abs(audio_array))
            
            if peak_level > 0:
                # Calculate normalization factor
                normalization_factor = target_level * (2**(self.bit_depth-1) - 1) / peak_level
                audio_array = audio_array * normalization_factor
                
                # Clip to prevent overflow
                max_val = 2**(self.bit_depth-1) - 1
                audio_array = np.clip(audio_array, -max_val, max_val)
            
            return self.convert_from_numpy(audio_array)
        except Exception as e:
            print(f"Audio normalization error: {e}")
            return audio_data
    
    def apply_noise_reduction(self, audio_data: bytes, noise_level: float = 0.1) -> bytes:
        """Apply basic noise reduction"""
        try:
            audio_array = self.convert_to_numpy(audio_data)
            
            # Simple noise gate - zero out samples below threshold
            threshold = noise_level * np.max(np.abs(audio_array))
            audio_array[np.abs(audio_array) < threshold] = 0
            
            return self.convert_from_numpy(audio_array)
        except Exception as e:
            print(f"Noise reduction error: {e}")
            return audio_data
    
    def detect_silence(self, audio_data: bytes, silence_threshold: float = None) -> bool:
        """Detect if audio data contains mostly silence"""
        try:
            threshold = silence_threshold or settings.silence_threshold
            audio_array = self.convert_to_numpy(audio_data)
            
            # Calculate RMS (Root Mean Square) level
            rms = np.sqrt(np.mean(audio_array.astype(float) ** 2))
            max_possible_rms = 2**(self.bit_depth-1) - 1
            
            normalized_rms = rms / max_possible_rms
            return normalized_rms < threshold
        except Exception as e:
            print(f"Silence detection error: {e}")
            return False
    
    def create_wav_header(self, data_length: int) -> bytes:
        """Create WAV file header"""
        try:
            # WAV header format
            header = struct.pack('<4sI4s', b'RIFF', 36 + data_length, b'WAVE')
            header += struct.pack('<4sIHHIIHH',
                                b'fmt ', 16, 1, self.channels, self.sample_rate,
                                self.sample_rate * self.channels * (self.bit_depth // 8),
                                self.channels * (self.bit_depth // 8), self.bit_depth)
            header += struct.pack('<4sI', b'data', data_length)
            return header
        except Exception as e:
            raise AudioFormatError(f"Failed to create WAV header: {e}")
    
    def create_wav_file(self, audio_data: bytes) -> bytes:
        """Create complete WAV file from audio data"""
        try:
            print(f"Creating WAV file from {len(audio_data)} bytes of audio data")
            
            # Ensure we have proper 16-bit PCM data
            if len(audio_data) % 2 != 0:
                print("WARNING: Audio data length is odd, truncating")
                audio_data = audio_data[:-1]
            
            header = self.create_wav_header(len(audio_data))
            wav_file = header + audio_data
            
            print(f"Created WAV file, total size: {len(wav_file)} bytes")
            return wav_file
        except Exception as e:
            print(f"ERROR: Failed to create WAV file: {e}")
            raise AudioFormatError(f"Failed to create WAV file: {e}")


class VoiceActivityDetector:
    """Voice Activity Detection using WebRTC VAD"""
    
    def __init__(self, 
                 sample_rate: int = None, 
                 frame_duration_ms: int = None,
                 aggressiveness: int = None):
        self.sample_rate = sample_rate or settings.audio_sample_rate
        self.frame_duration_ms = frame_duration_ms or settings.audio_frame_duration_ms
        self.aggressiveness = aggressiveness or settings.vad_aggressiveness
        
        # Initialize WebRTC VAD
        self.vad = webrtcvad.Vad(self.aggressiveness)
        
        # Frame size in bytes
        self.frame_size = int(self.sample_rate * self.frame_duration_ms / 1000) * 2
        
        # Ring buffer for smoothing detection
        self.ring_buffer_size = 50
        self.ring_buffer = collections.deque(maxlen=self.ring_buffer_size)
        
        # State tracking
        self.is_speaking = False
        self.speech_start_threshold = 0.8
        self.speech_end_threshold = 0.2
    
    def is_speech_frame(self, frame_data: bytes) -> bool:
        """Check if a single frame contains speech"""
        try:
            if len(frame_data) != self.frame_size:
                return False
            return self.vad.is_speech(frame_data, self.sample_rate)
        except Exception as e:
            print(f"VAD error: {e}")
            return False
    
    def update_speech_state(self, frame_data: bytes) -> Tuple[bool, bool]:
        """
        Update speech detection state and return (is_speech_frame, state_changed)
        """
        is_speech = self.is_speech_frame(frame_data)
        self.ring_buffer.append(is_speech)
        
        if len(self.ring_buffer) < self.ring_buffer_size:
            return is_speech, False
        
        # Calculate speech ratio
        speech_ratio = sum(self.ring_buffer) / len(self.ring_buffer)
        
        state_changed = False
        
        # Detect speech start
        if not self.is_speaking and speech_ratio >= self.speech_start_threshold:
            self.is_speaking = True
            state_changed = True
        
        # Detect speech end
        elif self.is_speaking and speech_ratio <= self.speech_end_threshold:
            self.is_speaking = False
            state_changed = True
        
        return is_speech, state_changed
    
    def reset(self):
        """Reset VAD state"""
        self.ring_buffer.clear()
        self.is_speaking = False

class AudioBuffer:
    """Thread-safe circular audio buffer"""
    
    def __init__(self, max_duration_seconds: int = None):
        self.max_duration = max_duration_seconds or settings.max_audio_buffer_seconds
        self.sample_rate = settings.audio_sample_rate
        self.frame_duration_ms = settings.audio_frame_duration_ms
        
        # Calculate max frames
        self.max_frames = int(self.max_duration * 1000 / self.frame_duration_ms)
        
        self.buffer = collections.deque(maxlen=self.max_frames)
        self.lock = asyncio.Lock()
    
    async def add_frame(self, frame_data: bytes):
        """Add audio frame to buffer"""
        async with self.lock:
            self.buffer.append(frame_data)
    
    async def get_recent_audio(self, duration_seconds: float = 2.0) -> bytes:
        """Get recent audio data from buffer"""
        async with self.lock:
            frames_needed = int(duration_seconds * 1000 / self.frame_duration_ms)
            frames_needed = min(frames_needed, len(self.buffer))
            
            if frames_needed == 0:
                return b''
            
            recent_frames = list(self.buffer)[-frames_needed:]
            return b''.join(recent_frames)
    
    async def clear(self):
        """Clear the buffer"""
        async with self.lock:
            self.buffer.clear()
    
    async def get_buffer_size(self) -> int:
        """Get current buffer size"""
        async with self.lock:
            return len(self.buffer)

class AudioFileHandler:
    """Handle audio file operations"""
    
    def __init__(self):
        self.audio_processor = AudioProcessor()
        self.supported_formats = settings.allowed_file_types
    
    async def save_audio_to_file(self, audio_data: bytes, filename: str = None) -> str:
        """Save audio data to temporary file"""
        try:
            if filename is None:
                with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as temp_file:
                    filename = temp_file.name
            
            wav_data = self.audio_processor.create_wav_file(audio_data)
            
            with open(filename, 'wb') as f:
                f.write(wav_data)
            
            return filename
        except Exception as e:
            raise AudioFormatError(f"Failed to save audio file: {e}")
    
    async def load_audio_from_file(self, filename: str) -> bytes:
        """Load audio data from file"""
        try:
            with wave.open(filename, 'rb') as wav_file:
                frames = wav_file.readframes(wav_file.getnframes())
                return frames
        except Exception as e:
            raise AudioFormatError(f"Failed to load audio file: {e}")
    
    def cleanup_temp_file(self, filename: str):
        """Clean up temporary audio file"""
        try:
            if os.path.exists(filename):
                os.unlink(filename)
        except Exception as e:
            print(f"Failed to cleanup temp file {filename}: {e}")

# Utility functions
async def resample_audio(audio_data: bytes, 
                        source_rate: int, 
                        target_rate: int) -> bytes:
    """Resample audio data (basic implementation)"""
    if source_rate == target_rate:
        return audio_data
    
    try:
        # This is a simplified resampling - in production, use librosa or scipy
        processor = AudioProcessor(sample_rate=source_rate)
        audio_array = processor.convert_to_numpy(audio_data)
        
        # Calculate resampling ratio
        ratio = target_rate / source_rate
        new_length = int(len(audio_array) * ratio)
        
        # Simple linear interpolation
        resampled = np.interp(
            np.linspace(0, len(audio_array) - 1, new_length),
            np.arange(len(audio_array)),
            audio_array
        )
        
        target_processor = AudioProcessor(sample_rate=target_rate)
        return target_processor.convert_from_numpy(resampled.astype(np.int16))
    
    except Exception as e:
        print(f"Resampling error: {e}")
        return audio_data

def calculate_audio_duration(audio_data: bytes, sample_rate: int = None) -> float:
    """Calculate audio duration in seconds"""
    sample_rate = sample_rate or settings.audio_sample_rate
    bit_depth = settings.audio_bit_depth
    channels = settings.audio_channels
    
    bytes_per_sample = bit_depth // 8
    total_samples = len(audio_data) // (bytes_per_sample * channels)
    
    return total_samples / sample_rate

def get_audio_level(audio_data: bytes) -> float:
    """Get audio level (0.0 to 1.0)"""
    try:
        processor = AudioProcessor()
        audio_array = processor.convert_to_numpy(audio_data)
        
        rms = np.sqrt(np.mean(audio_array.astype(float) ** 2))
        max_possible = 2**(settings.audio_bit_depth - 1) - 1
        
        return min(1.0, rms / max_possible)
    except Exception:
        return 0.0
