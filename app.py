from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
import json
import uuid
import asyncio
from translation.translator_core import RealTimeTranslator
from translation.language_mapper import get_supported_languages
from video_call.webrtc_handler import WebSocketManager, WebRTCHandler
from video_call.audio_processor import RealTimeAudioTranslator

app = FastAPI(title="Real-Time Video Call Translator")

# Setup static files and templates
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# Initialize components
translator = RealTimeTranslator()
websocket_manager = WebSocketManager()
webrtc_handler = WebRTCHandler(websocket_manager)
audio_translator = RealTimeAudioTranslator(translator, websocket_manager)

async def startup_event():
    """Run startup tasks"""
    print("🚀 Starting application...")
    await translator.test_translation_pipeline()

@app.get("/")
async def index(request: Request):
    """Main page"""
    return templates.TemplateResponse("index.html", {
        "request": request,
        "supported_languages": get_supported_languages()
    })

@app.get("/room/{room_id}")
async def room(request: Request, room_id: str):
    """Video call room"""
    return templates.TemplateResponse("room.html", {
        "request": request,
        "room_id": room_id,
        "supported_languages": get_supported_languages()
    })

@app.websocket("/ws/{room_id}")
async def websocket_endpoint(websocket: WebSocket, room_id: str):
    """WebSocket endpoint for video call and translation"""
    await websocket.accept()
    
    user_id = str(uuid.uuid4())
    
    try:
        # Register user
        await websocket_manager.connect_user(websocket, user_id)
        await websocket_manager.join_room(user_id, room_id)  # Use actual room_id here
        
        # Add user to audio translator with the correct room context
        audio_translator.add_user(user_id, 'en')  # Default to English
        
        # Send initial connection info
        await websocket.send_text(json.dumps({
            "type": "connected",
            "user_id": user_id,
            "room_id": room_id
        }))
        
        while True:
            # Receive message
            data = await websocket.receive_text()
            message = json.loads(data)
            
            message_type = message.get("type")
            
            if message_type == "set_language":
                language = message.get("language", "en")
                audio_translator.set_user_language(user_id, language)
                await websocket.send_text(json.dumps({
                    "type": "language_set",
                    "language": language
                }))
                
            elif message_type == "audio_frame":
                # Process audio frame for translation
                audio_data = bytes.fromhex(message.get("audio_data", ""))
                if len(audio_data) > 0:  # Only process non-empty audio
                    audio_translator.process_audio_frame(user_id, audio_data)
                
            elif message_type == "chat_message":
                # Broadcast chat message to room
                await websocket_manager.broadcast_to_room(room_id, {
                    "type": "chat_message",
                    "user_id": user_id,
                    "message": message.get("message", ""),
                    "timestamp": message.get("timestamp", 0)
                }, exclude_user=user_id)
    
    except WebSocketDisconnect:
        pass
    except Exception as e:
        print(f"WebSocket error for user {user_id}: {e}")
        import traceback
        traceback.print_exc()
    finally:
        # Cleanup
        await websocket_manager.leave_room(user_id, room_id)
        await websocket_manager.disconnect_user(user_id)
        audio_translator.remove_user(user_id)


@app.get("/api/languages")
async def get_languages():
    """API endpoint to get supported languages"""
    return {"languages": get_supported_languages()}

@app.on_event("startup")
async def startup():
    await startup_event()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
