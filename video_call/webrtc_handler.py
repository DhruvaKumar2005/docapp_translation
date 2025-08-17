from aiortc import RTCPeerConnection, RTCSessionDescription, RTCIceCandidate
from aiortc.contrib.media import MediaPlayer, MediaRelay
import asyncio
import json
import uuid
from typing import Dict, Set, Optional
import logging

logger = logging.getLogger(__name__)

class WebSocketManager:
    def __init__(self):
        self.connections: Dict[str, any] = {}  # user_id -> websocket
        self.rooms: Dict[str, Set[str]] = {}   # room_id -> set of user_ids
        self.peer_connections: Dict[str, RTCPeerConnection] = {}
        
    async def connect_user(self, websocket, user_id: str):
        """Add a user connection"""
        self.connections[user_id] = websocket
        logger.info(f"User {user_id} connected")
        
    async def disconnect_user(self, user_id: str):
        """Remove a user connection"""
        if user_id in self.connections:
            del self.connections[user_id]
            
        # Remove from all rooms
        for room_id, users in self.rooms.items():
            users.discard(user_id)
            
        # Close peer connection
        if user_id in self.peer_connections:
            await self.peer_connections[user_id].close()
            del self.peer_connections[user_id]
            
        logger.info(f"User {user_id} disconnected")
    
    async def join_room(self, user_id: str, room_id: str):
        """Add user to a room"""
        if room_id not in self.rooms:
            self.rooms[room_id] = set()
            
        self.rooms[room_id].add(user_id)
        
        # Notify other users in room
        await self.broadcast_to_room(room_id, {
            "type": "user_joined",
            "user_id": user_id,
            "users_in_room": list(self.rooms[room_id])
        }, exclude_user=user_id)
        
        logger.info(f"User {user_id} joined room {room_id}")
        
    async def leave_room(self, user_id: str, room_id: str):
        """Remove user from room"""
        if room_id in self.rooms:
            self.rooms[room_id].discard(user_id)
            
            if not self.rooms[room_id]:  # Room is empty
                del self.rooms[room_id]
            else:
                # Notify remaining users
                await self.broadcast_to_room(room_id, {
                    "type": "user_left",
                    "user_id": user_id,
                    "users_in_room": list(self.rooms[room_id])
                })
                
        logger.info(f"User {user_id} left room {room_id}")
    
    async def send_to_user(self, user_id: str, message: dict):
        """Send message to specific user"""
        if user_id in self.connections:
            try:
                await self.connections[user_id].send_text(json.dumps(message))
            except Exception as e:
                logger.error(f"Error sending to user {user_id}: {e}")
                
    async def broadcast_to_room(self, room_id: str, message: dict, exclude_user: Optional[str] = None):
        """Broadcast message to all users in room"""
        if room_id in self.rooms:
            for user_id in self.rooms[room_id]:
                if user_id != exclude_user:
                    await self.send_to_user(user_id, message)
                    
    async def get_room_users(self, room_id: str) -> Set[str]:
        """Get all users in a room"""
        return self.rooms.get(room_id, set()).copy()
    
    async def get_user_room(self, user_id: str) -> Optional[str]:
        """Get the room ID that a user is currently in"""
        for room_id, users in self.rooms.items():
            if user_id in users:
                return room_id
        return None

class WebRTCHandler:
    def __init__(self, websocket_manager: WebSocketManager):
        self.websocket_manager = websocket_manager
        self.relay = MediaRelay()
        
    async def handle_offer(self, user_id: str, offer_data: dict):
        """Handle WebRTC offer"""
        try:
            pc = RTCPeerConnection()
            self.websocket_manager.peer_connections[user_id] = pc
            
            # Set remote description
            await pc.setRemoteDescription(
                RTCSessionDescription(
                    sdp=offer_data["sdp"],
                    type=offer_data["type"]
                )
            )
            
            # Create answer
            answer = await pc.createAnswer()
            await pc.setLocalDescription(answer)
            
            # Send answer back
            await self.websocket_manager.send_to_user(user_id, {
                "type": "answer",
                "sdp": pc.localDescription.sdp,
                "sdp_type": pc.localDescription.type
            })
            
        except Exception as e:
            logger.error(f"Error handling offer from {user_id}: {e}")
            
    async def handle_answer(self, user_id: str, answer_data: dict):
        """Handle WebRTC answer"""
        try:
            if user_id in self.websocket_manager.peer_connections:
                pc = self.websocket_manager.peer_connections[user_id]
                await pc.setRemoteDescription(
                    RTCSessionDescription(
                        sdp=answer_data["sdp"],
                        type=answer_data["type"]
                    )
                )
        except Exception as e:
            logger.error(f"Error handling answer from {user_id}: {e}")
            
    async def handle_ice_candidate(self, user_id: str, candidate_data: dict):
        """Handle ICE candidate"""
        try:
            if user_id in self.websocket_manager.peer_connections:
                pc = self.websocket_manager.peer_connections[user_id]
                await pc.addIceCandidate(
                    RTCIceCandidate(
                        candidate=candidate_data["candidate"],
                        sdpMLineIndex=candidate_data["sdpMLineIndex"],
                        sdpMid=candidate_data["sdpMid"]
                    )
                )
        except Exception as e:
            logger.error(f"Error handling ICE candidate from {user_id}: {e}")
