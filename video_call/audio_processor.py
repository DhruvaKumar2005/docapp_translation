import asyncio
import json
import webrtcvad
import collections
import numpy as np
from typing import Optional, Callable, Dict, Any
import threading
import time

class AudioProcessor:
    def __init__(self, sample_rate: int = 16000, frame_duration_ms: int = 30):
        self.sample_rate = sample_rate
        self.frame_duration_ms = frame_duration_ms
        self.frame_bytes = int(sample_rate * frame_duration_ms / 1000) * 2  # 16-bit samples
        self.speech_start_time = None
        self.max_speech_duration = 10.0
        
        # Voice Activity Detection - try different aggressiveness levels
        try:
            self.vad = webrtcvad.Vad(1)  # Try level 1 (less aggressive) instead of 2
            print(f"VAD initialized with aggressiveness level 1")
        except Exception as e:
            print(f"VAD initialization error: {e}")
            self.vad = None
        
        # Audio buffering for speech detection
        self.ring_buffer_flags = collections.deque(maxlen=20)  # Smaller buffer for faster response
        self.triggered = False
        self.audio_buffer = []
        
        # Callbacks
        self.on_speech_detected: Optional[Callable] = None
        self.on_speech_ended: Optional[Callable] = None

        
    def process_audio_frame(self, frame_data: bytes) -> bool:
        """
        Process audio frame and detect speech
        Returns True if speech is detected in this frame
        """
        print(f"Processing frame: {len(frame_data)} bytes, expected: {self.frame_bytes}")
        
        if len(frame_data) != self.frame_bytes:
            print(f"⚠️ Frame size mismatch: got {len(frame_data)}, expected {self.frame_bytes}")
            return False
            
        try:
            is_speech = self.vad.is_speech(frame_data, self.sample_rate)
            print(f"VAD result: {is_speech}")
            
            self.ring_buffer_flags.append(is_speech)
            
            # Buffer audio frames
            self.audio_buffer.append(frame_data)
            
            # Keep buffer size manageable (max 10 seconds)
            max_frames = int(10 * 1000 / self.frame_duration_ms)
            if len(self.audio_buffer) > max_frames:
                self.audio_buffer.pop(0)
            
            # Speech detection logic
            if not self.triggered:
            # Look for speech start
                num_voiced = len([f for f in self.ring_buffer_flags if f])
                if num_voiced > 0.6 * len(self.ring_buffer_flags):  # Lowered threshold
                    self.triggered = True
                    self.speech_start_time = time.time()  # Record start time
                    print("🎤 SPEECH STARTED!")
                    if self.on_speech_detected:
                        self.on_speech_detected()
                    
            else:
                # Look for speech end OR timeout
                num_unvoiced = len([f for f in self.ring_buffer_flags if not f])
                current_time = time.time()
                speech_duration = current_time - (self.speech_start_time or current_time)
                
                # Trigger end if enough silence OR if speech duration exceeds maximum
                silence_threshold_met = num_unvoiced > 0.6 * len(self.ring_buffer_flags)
                timeout_reached = speech_duration > self.max_speech_duration
                
                if silence_threshold_met or timeout_reached:
                    self.triggered = False
                    self.speech_start_time = None
                    
                    if timeout_reached:
                        print("⏰ SPEECH ENDED (timeout)!")
                    else:
                        print("🔇 SPEECH ENDED (silence)!")
                        
                    # Get recent audio buffer for processing
                    if self.on_speech_ended and len(self.audio_buffer) > 10:
                        audio_data = b''.join(self.audio_buffer[-50:])
                        print(f"Sending {len(audio_data)} bytes for translation")
                        self.on_speech_ended(audio_data)
            
            return is_speech
        
        except Exception as e:
            print(f"Audio processing error: {e}")
            return False

    
    def reset_buffer(self):
        """Reset audio buffer and speech detection state"""
        self.audio_buffer.clear()
        self.ring_buffer_flags.clear()
        self.triggered = False

class RealTimeAudioTranslator:
    def __init__(self, translator, websocket_manager):
        self.translator = translator
        self.websocket_manager = websocket_manager
        self.audio_processors: Dict[str, AudioProcessor] = {}
        self.user_languages: Dict[str, str] = {}
        
    def add_user(self, user_id: str, target_language: str = 'en'):
        """Add a user with their preferred language"""
        processor = AudioProcessor()
        # FIXED: Pass user_id as argument to lambdas
        processor.on_speech_detected = lambda uid=user_id: self._on_speech_start(uid)
        processor.on_speech_ended = lambda audio_data, uid=user_id: self._on_speech_end(uid, audio_data)
        
        self.audio_processors[user_id] = processor
        self.user_languages[user_id] = target_language
        
    def remove_user(self, user_id: str):
        """Remove a user"""
        if user_id in self.audio_processors:
            del self.audio_processors[user_id]
        if user_id in self.user_languages:
            del self.user_languages[user_id]
    
    def process_audio_frame(self, user_id: str, audio_frame: bytes):
        """Process audio frame from a user"""
        print(f"Processing audio frame for user {user_id}, size: {len(audio_frame)} bytes")
        
        if user_id in self.audio_processors:
            return self.audio_processors[user_id].process_audio_frame(audio_frame)
        return False
    
    def _on_speech_start(self, user_id: str):
        """Handle speech detection start"""
        print(f"Speech started for user: {user_id}")
        asyncio.create_task(
            self.websocket_manager.broadcast_to_room(
                f"room_{user_id}",  # FIXED: This should be the actual room_id
                {
                    "type": "speech_start",
                    "user_id": user_id,
                    "timestamp": time.time()
                }
            )
        )
    
    def _on_speech_end(self, user_id: str, audio_data: bytes):
        """Handle speech detection end and process translation"""
        print(f"Speech ended for user: {user_id}, audio data size: {len(audio_data)} bytes")
        asyncio.create_task(self._process_translation(user_id, audio_data))
    
    async def _process_translation(self, user_id: str, audio_data: bytes):
        """Process translation for detected speech"""
        try:
            print(f"🎯 Processing translation for user: {user_id}, audio size: {len(audio_data)}")
            
            # Convert raw PCM to WAV format for speech recognition
            from utils.audio_utils import AudioProcessor
            audio_processor = AudioProcessor()
            wav_data = audio_processor.create_wav_file(audio_data)
            print(f"Created WAV file: {len(wav_data)} bytes")
            
            # Get the actual room_id for the user
            room_id = None
            for rid, users in self.websocket_manager.rooms.items():
                if user_id in users:
                    room_id = rid
                    break
            
            if not room_id:
                print(f"No room found for user {user_id}")
                return
            
            print(f"Found user {user_id} in room {room_id}")
            
            # Get other users in the room and their languages
            room_users = list(self.websocket_manager.rooms[room_id])
            print(f"Users in room {room_id}: {room_users}")
            
            for target_user_id in room_users:
                if target_user_id == user_id:
                    continue
                    
                target_language = self.user_languages.get(target_user_id, 'en')
                print(f"🌍 Translating for user {target_user_id} to language: {target_language}")
                
                # Process translation with WAV data
                original_text, translated_text, audio_output = await self.translator.process_audio_for_translation(
                    wav_data, target_language  # Use WAV data instead of raw PCM
                )
                
                if original_text and translated_text:
                    print(f"✅ Translation successful: '{original_text}' -> '{translated_text}'")
                    
                    # Send translation to target user
                    message = {
                        "type": "translation",
                        "original_text": original_text,
                        "translated_text": translated_text,
                        "audio_data": audio_output.hex() if audio_output else None,
                        "source_user": user_id,
                        "target_language": target_language,
                        "timestamp": time.time()
                    }
                    
                    success = await self.websocket_manager.send_to_user(target_user_id, message)
                    print(f"📤 Message sent to {target_user_id}: {success}")
                else:
                    print("❌ Translation failed - no text generated")
                    
        except Exception as e:
            print(f"💥 Translation processing error: {e}")
            import traceback
            traceback.print_exc()

    
    def set_user_language(self, user_id: str, language: str):
        """Update user's preferred language"""
        if user_id in self.user_languages:
            self.user_languages[user_id] = language
            print(f"Updated language for user {user_id} to {language}")
