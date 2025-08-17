import asyncio
import time
import uuid
from typing import Dict, Set, Optional, List, Any, Callable
from dataclasses import dataclass, field
from collections import defaultdict
import json
import logging
from fastapi import WebSocket
from config.settings import settings

logger = logging.getLogger(__name__)

@dataclass
class RoomUser:
    """Represents a user in a room"""
    user_id: str
    websocket: WebSocket
    language: str = "en"
    joined_at: float = field(default_factory=time.time)
    last_activity: float = field(default_factory=time.time)
    is_active: bool = True
    
    def update_activity(self):
        """Update last activity timestamp"""
        self.last_activity = time.time()
    
    def get_session_duration(self) -> float:
        """Get session duration in seconds"""
        return time.time() - self.joined_at
    
    def is_inactive(self, timeout_seconds: int = None) -> bool:
        """Check if user is inactive"""
        timeout = timeout_seconds or settings.inactive_room_timeout
        return time.time() - self.last_activity > timeout

@dataclass
class Room:
    """Represents a video call room"""
    room_id: str
    created_at: float = field(default_factory=time.time)
    last_activity: float = field(default_factory=time.time)
    users: Dict[str, RoomUser] = field(default_factory=dict)
    max_users: int = field(default=settings.max_connections_per_room)
    is_active: bool = True
    room_settings: Dict[str, Any] = field(default_factory=dict)
    
    def add_user(self, user: RoomUser) -> bool:
        """Add user to room"""
        if len(self.users) >= self.max_users:
            return False
        
        self.users[user.user_id] = user
        self.last_activity = time.time()
        return True
    
    def remove_user(self, user_id: str) -> bool:
        """Remove user from room"""
        if user_id in self.users:
            del self.users[user_id]
            self.last_activity = time.time()
            return True
        return False
    
    def get_user(self, user_id: str) -> Optional[RoomUser]:
        """Get user by ID"""
        return self.users.get(user_id)
    
    def get_active_users(self) -> List[RoomUser]:
        """Get list of active users"""
        return [user for user in self.users.values() if user.is_active]
    
    def get_user_count(self) -> int:
        """Get active user count"""
        return len(self.get_active_users())
    
    def is_empty(self) -> bool:
        """Check if room is empty"""
        return len(self.get_active_users()) == 0
    
    def is_inactive(self, timeout_seconds: int = None) -> bool:
        """Check if room is inactive"""
        timeout = timeout_seconds or settings.inactive_room_timeout
        return time.time() - self.last_activity > timeout
    
    def get_room_age(self) -> float:
        """Get room age in seconds"""
        return time.time() - self.created_at
    
    def update_activity(self):
        """Update room activity timestamp"""
        self.last_activity = time.time()

class RoomManager:
    """Manages video call rooms and user connections"""
    
    def __init__(self):
        self.rooms: Dict[str, Room] = {}
        self.user_to_room: Dict[str, str] = {}  # user_id -> room_id
        self.websocket_to_user: Dict[WebSocket, str] = {}  # websocket -> user_id
        
        # Event callbacks
        self.on_room_created: Optional[Callable] = None
        self.on_room_destroyed: Optional[Callable] = None
        self.on_user_joined: Optional[Callable] = None
        self.on_user_left: Optional[Callable] = None
        
        # Start cleanup task
        self.cleanup_task = asyncio.create_task(self._periodic_cleanup())
        
        # Statistics
        self.stats = {
            'total_rooms_created': 0,
            'total_users_connected': 0,
            'current_active_rooms': 0,
            'current_active_users': 0
        }
    
    def create_room(self, room_id: str = None, max_users: int = None) -> Room:
        """Create a new room"""
        if room_id is None:
            room_id = self._generate_room_id()
        
        if room_id in self.rooms:
            raise ValueError(f"Room {room_id} already exists")
        
        max_users = max_users or settings.max_connections_per_room
        room = Room(room_id=room_id, max_users=max_users)
        
        self.rooms[room_id] = room
        self.stats['total_rooms_created'] += 1
        self.stats['current_active_rooms'] += 1
        
        logger.info(f"Created room: {room_id}")
        
        if self.on_room_created:
            asyncio.create_task(self.on_room_created(room))
        
        return room
    
    def get_room(self, room_id: str) -> Optional[Room]:
        """Get room by ID"""
        return self.rooms.get(room_id)
    
    def get_or_create_room(self, room_id: str) -> Room:
        """Get existing room or create new one"""
        room = self.get_room(room_id)
        if room is None:
            room = self.create_room(room_id)
        return room
    
    async def join_room(self, 
                       room_id: str, 
                       websocket: WebSocket, 
                       user_id: str = None,
                       language: str = "en") -> RoomUser:
        """Add user to room"""
        if user_id is None:
            user_id = str(uuid.uuid4())
        
        # Get or create room
        room = self.get_or_create_room(room_id)
        
        # Check if room is full
        if room.get_user_count() >= room.max_users:
            raise ValueError(f"Room {room_id} is full")
        
        # Create user
        user = RoomUser(
            user_id=user_id,
            websocket=websocket,
            language=language
        )
        
        # Add user to room
        if not room.add_user(user):
            raise ValueError(f"Failed to add user to room {room_id}")
        
        # Update mappings
        self.user_to_room[user_id] = room_id
        self.websocket_to_user[websocket] = user_id
        
        # Update statistics
        self.stats['total_users_connected'] += 1
        self.stats['current_active_users'] += 1
        
        logger.info(f"User {user_id} joined room {room_id}")
        
        # Notify other users
        await self._broadcast_to_room(room_id, {
            "type": "user_joined",
            "user_id": user_id,
            "language": language,
            "user_count": room.get_user_count(),
            "timestamp": time.time()
        }, exclude_user=user_id)
        
        if self.on_user_joined:
            asyncio.create_task(self.on_user_joined(room, user))
        
        return user
    
    async def leave_room(self, user_id: str) -> bool:
        """Remove user from room"""
        room_id = self.user_to_room.get(user_id)
        if not room_id:
            return False
        
        room = self.get_room(room_id)
        if not room:
            return False
        
        user = room.get_user(user_id)
        if not user:
            return False
        
        # Remove user from room
        room.remove_user(user_id)
        
        # Clean up mappings
        del self.user_to_room[user_id]
        if user.websocket in self.websocket_to_user:
            del self.websocket_to_user[user.websocket]
        
        # Update statistics
        self.stats['current_active_users'] -= 1
        
        logger.info(f"User {user_id} left room {room_id}")
        
        # Notify other users
        await self._broadcast_to_room(room_id, {
            "type": "user_left",
            "user_id": user_id,
            "user_count": room.get_user_count(),
            "timestamp": time.time()
        }, exclude_user=user_id)
        
        # Remove empty room
        if room.is_empty():
            await self._destroy_room(room_id)
        
        if self.on_user_left:
            asyncio.create_task(self.on_user_left(room, user))
        
        return True
    
    async def disconnect_websocket(self, websocket: WebSocket):
        """Handle websocket disconnection"""
        user_id = self.websocket_to_user.get(websocket)
        if user_id:
            await self.leave_room(user_id)
    
    async def send_to_user(self, user_id: str, message: dict):
        """Send message to specific user"""
        room_id = self.user_to_room.get(user_id)
        if not room_id:
            return False
        
        room = self.get_room(room_id)
        if not room:
            return False
        
        user = room.get_user(user_id)
        if not user or not user.is_active:
            return False
        
        try:
            await user.websocket.send_text(json.dumps(message))
            user.update_activity()
            room.update_activity()
            return True
        except Exception as e:
            logger.error(f"Failed to send message to user {user_id}: {e}")
            user.is_active = False
            return False
    
    async def broadcast_to_room(self, room_id: str, message: dict, exclude_user: str = None):
        """Broadcast message to all users in room"""
        await self._broadcast_to_room(room_id, message, exclude_user)
    
    async def _broadcast_to_room(self, room_id: str, message: dict, exclude_user: str = None):
        """Internal broadcast method"""
        room = self.get_room(room_id)
        if not room:
            return
        
        active_users = room.get_active_users()
        if not active_users:
            return
        
        # Send to all users except excluded
        for user in active_users:
            if user.user_id != exclude_user:
                await self.send_to_user(user.user_id, message)
    
    def get_room_users(self, room_id: str) -> List[str]:
        """Get list of user IDs in room"""
        room = self.get_room(room_id)
        if not room:
            return []
        
        return [user.user_id for user in room.get_active_users()]
    
    def get_user_room(self, user_id: str) -> Optional[str]:
        """Get room ID for user"""
        return self.user_to_room.get(user_id)
    
    def set_user_language(self, user_id: str, language: str) -> bool:
        """Set user's preferred language"""
        room_id = self.user_to_room.get(user_id)
        if not room_id:
            return False
        
        room = self.get_room(room_id)
        if not room:
            return False
        
        user = room.get_user(user_id)
        if not user:
            return False
        
        user.language = language
        user.update_activity()
        room.update_activity()
        
        return True
    
    def get_user_language(self, user_id: str) -> str:
        """Get user's preferred language"""
        room_id = self.user_to_room.get(user_id)
        if not room_id:
            return "en"
        
        room = self.get_room(room_id)
        if not room:
            return "en"
        
        user = room.get_user(user_id)
        if not user:
            return "en"
        
        return user.language
    
    async def _destroy_room(self, room_id: str):
        """Destroy empty room"""
        room = self.rooms.get(room_id)
        if not room:
            return
        
        # Remove all users (should be empty)
        for user_id in list(room.users.keys()):
            await self.leave_room(user_id)
        
        # Remove room
        del self.rooms[room_id]
        self.stats['current_active_rooms'] -= 1
        
        logger.info(f"Destroyed room: {room_id}")
        
        if self.on_room_destroyed:
            asyncio.create_task(self.on_room_destroyed(room))
    
    async def _periodic_cleanup(self):
        """Periodic cleanup of inactive rooms and users"""
        while True:
            try:
                await asyncio.sleep(settings.room_cleanup_interval)
                await self._cleanup_inactive_entities()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Cleanup error: {e}")
    
    async def _cleanup_inactive_entities(self):
        """Clean up inactive rooms and users"""
        current_time = time.time()
        rooms_to_destroy = []
        
        for room_id, room in self.rooms.items():
            # Clean up inactive users
            inactive_users = []
            for user_id, user in room.users.items():
                if user.is_inactive():
                    inactive_users.append(user_id)
                    user.is_active = False
            
            # Remove inactive users
            for user_id in inactive_users:
                await self.leave_room(user_id)
            
            # Mark empty or inactive rooms for destruction
            if room.is_empty() or room.is_inactive():
                rooms_to_destroy.append(room_id)
        
        # Destroy inactive rooms
        for room_id in rooms_to_destroy:
            await self._destroy_room(room_id)
        
        if rooms_to_destroy or any(inactive_users for room in self.rooms.values() 
                                  for inactive_users in [[]]):
            logger.info(f"Cleanup: destroyed {len(rooms_to_destroy)} rooms")
    
    def _generate_room_id(self) -> str:
        """Generate unique room ID"""
        import random
        import string
        
        adjectives = ["amazing", "bright", "creative", "dynamic", "elegant", "fantastic"]
        nouns = ["meeting", "chat", "session", "room", "space", "hub"]
        
        adjective = random.choice(adjectives)
        noun = random.choice(nouns)
        number = random.randint(100, 999)
        
        return f"{adjective}-{noun}-{number}"
    
    def get_statistics(self) -> dict:
        """Get room manager statistics"""
        self.stats['current_active_rooms'] = len(self.rooms)
        self.stats['current_active_users'] = sum(
            room.get_user_count() for room in self.rooms.values()
        )
        
        return self.stats.copy()
    
    async def shutdown(self):
        """Shutdown room manager"""
        if self.cleanup_task:
            self.cleanup_task.cancel()
            try:
                await self.cleanup_task
            except asyncio.CancelledError:
                pass
        
        # Disconnect all users
        for room_id in list(self.rooms.keys()):
            await self._destroy_room(room_id)
        
        logger.info("Room manager shutdown complete")

# Global room manager instance
room_manager = RoomManager()
