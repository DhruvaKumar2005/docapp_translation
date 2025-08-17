import speech_recognition as sr
from googletrans import Translator
from gtts import gTTS
import io
import tempfile
import os
from typing import Optional, Tuple
import asyncio
import concurrent.futures
import traceback

class RealTimeTranslator:
    def __init__(self):
        self.recognizer = sr.Recognizer()
        self.translator = Translator()
        self.recognizer.pause_threshold = 0.8
        self.recognizer.energy_threshold = 300
        
    async def transcribe_audio_chunk(self, audio_data: bytes) -> Optional[str]:
        """Transcribe audio data to text"""
        print(f"=== TRANSCRIPTION START ===")
        print(f"Audio data size: {len(audio_data)} bytes")
        
        try:
            # Convert bytes to AudioData format for speech_recognition
            with tempfile.NamedTemporaryFile(delete=False, suffix='.wav') as temp_file:
                temp_file.write(audio_data)
                temp_file.flush()
                print(f"Created temp audio file: {temp_file.name}")
                
                with sr.AudioFile(temp_file.name) as source:
                    audio = self.recognizer.record(source)
                    print(f"Audio recorded from file, duration: {len(audio.frame_data)} frames")
                
                # Perform speech recognition in thread pool to avoid blocking
                loop = asyncio.get_event_loop()
                with concurrent.futures.ThreadPoolExecutor() as executor:
                    print("Calling Google Speech Recognition API...")
                    text = await loop.run_in_executor(
                        executor, 
                        self.recognizer.recognize_google, 
                        audio
                    )
                
                print(f"Speech recognition successful: '{text}'")
                os.unlink(temp_file.name)
                return text
                
        except sr.UnknownValueError:
            print("ERROR: Speech Recognition could not understand audio")
            return await self.transcribe_audio_chunk_offline(audio_data)
        except sr.RequestError as e:
            print(f"ERROR: Speech Recognition service error: {e}")
            print("Trying offline transcription as fallback...")
            return await self.transcribe_audio_chunk_offline(audio_data)
        except Exception as e:
            print(f"ERROR: Transcription failed with exception: {e}")
            traceback.print_exc()
            return await self.transcribe_audio_chunk_offline(audio_data)
        finally:
            print("=== TRANSCRIPTION END ===")
    
    async def transcribe_audio_chunk_offline(self, audio_data: bytes) -> Optional[str]:
        """Fallback offline transcription using Vosk"""
        try:
            import vosk
            import json
            
            print("Using offline speech recognition (Vosk)")
            
            # You'll need to download a Vosk model first
            # wget https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip
            model = vosk.Model("models/vosk-model-small-en-us-0.15")
            rec = vosk.KaldiRecognizer(model, 16000)
            
            if rec.AcceptWaveform(audio_data):
                result = json.loads(rec.Result())
                return result.get('text', '')
            else:
                result = json.loads(rec.PartialResult())
                return result.get('partial', '')
                
        except ImportError:
            print("Vosk not available, skipping offline transcription")
            return None
        except Exception as e:
            print(f"Offline transcription error: {e}")
            return None
    
    async def translate_text(self, text: str, target_language: str) -> Optional[str]:
        """Translate text to target language"""
        print(f"=== TRANSLATION START ===")
        print(f"Text: '{text}' -> Language: {target_language}")
        
        try:
            # SIMPLE SYNCHRONOUS APPROACH - no executor needed
            translation = self.translator.translate(text, dest=target_language)
            print(f"Translation successful: '{translation.text}'")
            return translation.text
        except Exception as e:
            print(f"ERROR: Translation failed: {e}")
            import traceback
            traceback.print_exc()
            return None
        finally:
            print("=== TRANSLATION END ===")

    
    async def text_to_speech(self, text: str, language: str) -> Optional[bytes]:
        """Convert text to speech audio bytes"""
        print(f"=== TEXT-TO-SPEECH START ===")
        print(f"Text: '{text}' -> Language: {language}")
        
        try:
            loop = asyncio.get_event_loop()
            with concurrent.futures.ThreadPoolExecutor() as executor:
                print("Calling Google Text-to-Speech...")
                # FIX: Use lambda to properly create gTTS object
                tts = await loop.run_in_executor(
                    executor,
                    lambda: gTTS(text=text, lang=language, slow=False)
                )
                
                audio_buffer = io.BytesIO()
                await loop.run_in_executor(
                    executor,
                    lambda: tts.write_to_fp(audio_buffer)
                )
                audio_buffer.seek(0)
                
                audio_bytes = audio_buffer.read()
                print(f"TTS successful, audio size: {len(audio_bytes)} bytes")
                return audio_bytes
        except Exception as e:
            print(f"ERROR: Text-to-Speech failed: {e}")
            import traceback
            traceback.print_exc()
            return None
        finally:
            print("=== TEXT-TO-SPEECH END ===")

    async def process_audio_for_translation(
        self, 
        audio_data: bytes, 
        target_language: str
    ) -> Tuple[Optional[str], Optional[str], Optional[bytes]]:
        """Complete pipeline: audio -> text -> translation -> speech"""
        
        print(f"\n🎯 STARTING TRANSLATION PIPELINE")
        print(f"Audio size: {len(audio_data)}, Target language: {target_language}")
        
        # Step 1: Transcribe audio
        original_text = await self.transcribe_audio_chunk(audio_data)
        if not original_text:
            print("❌ Pipeline stopped: Transcription failed")
            return None, None, None
        
        # Step 2: Translate text
        translated_text = await self.translate_text(original_text, target_language)
        if not translated_text:
            print("❌ Pipeline stopped: Translation failed")
            return original_text, None, None
        
        # Step 3: Convert translation to speech
        audio_output = await self.text_to_speech(translated_text, target_language)
        
        success_status = "✅ SUCCESS" if audio_output else "⚠️ PARTIAL SUCCESS"
        print(f"{success_status}: Pipeline complete")
        print(f"Original: '{original_text}'")
        print(f"Translated: '{translated_text}'")
        print(f"Audio: {'Generated' if audio_output else 'Failed'}")
        
        return original_text, translated_text, audio_output
    
    # Add this method inside the RealTimeTranslator class, at the end of the class

    async def test_translation_pipeline(self):
        """Test the translation pipeline with mock data"""
        print("🧪 TESTING TRANSLATION PIPELINE")
        
        test_text = "Hello, how are you today?"
        target_lang = "es"  # Spanish
        
        # Test translation
        translated = await self.translate_text(test_text, target_lang)
        if translated:
            print(f"✅ Translation test passed: '{test_text}' -> '{translated}'")
            
            # Test TTS
            audio = await self.text_to_speech(translated, target_lang)
            if audio:
                print(f"✅ TTS test passed: {len(audio)} bytes generated")
                return True
            else:
                print("❌ TTS test failed")
        else:
            print("❌ Translation test failed")
        
        return False

