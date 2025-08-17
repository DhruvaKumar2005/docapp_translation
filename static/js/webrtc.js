class VideoCallTranslator {
    constructor(roomId) {
        this.roomId = roomId;
        this.socket = null;
        this.localStream = null;
        this.peerConnections = {};
        this.currentLanguage = 'en';
        this.isRecording = false;
        this.mediaRecorder = null;
        
        this.init();
    }
    
    async init() {
        await this.setupWebSocket();
        await this.setupMediaDevices();
        this.setupUI();
    }
    
    async setupWebSocket() {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        this.socket = new WebSocket(`${protocol}//${window.location.host}/ws/${this.roomId}`);
        
        this.socket.onmessage = (event) => {
            const message = JSON.parse(event.data);
            this.handleSocketMessage(message);
        };
        
        this.socket.onopen = () => {
            console.log('WebSocket connected');
        };
        
        this.socket.onclose = () => {
            console.log('WebSocket disconnected');
        };
    }
    
    async setupMediaDevices() {
        try {
            this.localStream = await navigator.mediaDevices.getUserMedia({
                video: true,
                audio: {
                    echoCancellation: true,
                    noiseSuppression: true,
                    sampleRate: 16000
                }
            });
            
            document.getElementById('localVideo').srcObject = this.localStream;
            
            // Setup audio processing for translation
            this.setupAudioProcessing();
            
        } catch (error) {
            console.error('Error accessing media devices:', error);
        }
    }
    
    setupAudioProcessing() {
    if (!this.localStream) return;
    
    console.log('Setting up audio processing...');
    
    const audioContext = new AudioContext({ sampleRate: 16000 });
    const source = audioContext.createMediaStreamSource(this.localStream);
    
    // Create audio worklet for real-time processing
    audioContext.audioWorklet.addModule('/static/js/audio-worklet.js').then(() => {
        console.log('Audio worklet loaded successfully');
        const workletNode = new AudioWorkletNode(audioContext, 'audio-processor');
        
        workletNode.port.onmessage = (event) => {
            if (event.data.type === 'audio-frame') {
                // Only log occasionally and when audio level is significant
                if (event.data.audioLevel > 0.05) {
                    console.log('Significant audio detected, level:', event.data.audioLevel);
                }
                this.sendAudioFrame(event.data.audioData);
            }
        };
        
        source.connect(workletNode);
        workletNode.connect(audioContext.destination);
    }).catch(error => {
        console.error('Failed to load audio worklet:', error);
    });
}

sendAudioFrame(audioData) {
    if (this.socket && this.socket.readyState === WebSocket.OPEN) {
        // Reduce frequency of audio frame sending
        if (!this.lastAudioSent || Date.now() - this.lastAudioSent > 100) { // Throttle to 10fps
            this.socket.send(JSON.stringify({
                type: 'audio_frame',
                audio_data: Array.from(audioData).map(b => b.toString(16).padStart(2, '0')).join('')
            }));
            this.lastAudioSent = Date.now();
        }
    }
}

    
    setupUI() {
        document.addEventListener('click', () => {
        this.userInteracted = true;
        if (!this.audioContext) {
            this.audioContext = new (window.AudioContext || window.webkitAudioContext)();
        }
        if (this.audioContext.state === 'suspended') {
            this.audioContext.resume();
        }
        }, { once: true });
        // Language selector
        const languageSelect = document.getElementById('languageSelect');
        languageSelect.addEventListener('change', (e) => {
            this.setLanguage(e.target.value);
        });
        
        // Chat functionality
        const chatInput = document.getElementById('chatInput');
        const sendButton = document.getElementById('sendMessage');
        
        const sendMessage = () => {
            const message = chatInput.value.trim();
            if (message) {
                this.sendChatMessage(message);
                chatInput.value = '';
            }
        };
        
        sendButton.addEventListener('click', sendMessage);
        chatInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') sendMessage();
        });
    }
    
    handleSocketMessage(message) {
        switch (message.type) {
            case 'connected':
                this.userId = message.user_id;
                break;
                
            case 'user_joined':
                this.handleUserJoined(message);
                break;
                
            case 'user_left':
                this.handleUserLeft(message);
                break;
                
            case 'translation':
                this.displayTranslation(message);
                break;
                
            case 'speech_start':
                this.showSpeechIndicator(message.user_id);
                break;
                
            case 'chat_message':
                this.displayChatMessage(message);
                break;
                
            case 'offer':
            case 'answer':
            case 'ice_candidate':
                this.handleWebRTCMessage(message);
                break;
        }
    }
    
    setLanguage(language) {
        this.currentLanguage = language;
        this.socket.send(JSON.stringify({
            type: 'set_language',
            language: language
        }));
    }
    
    displayTranslation(message) {
    console.log('Received translation:', message);
    
    const translationDiv = document.createElement('div');
    translationDiv.className = 'translation-message';
    translationDiv.innerHTML = `
        <div class="translation-header">
            <span class="source-user">User ${message.source_user}</span>
            <span class="timestamp">${new Date(message.timestamp * 1000).toLocaleTimeString()}</span>
        </div>
        <div class="original-text">${message.original_text}</div>
        <div class="translated-text">${message.translated_text}</div>
    `;
    
    document.getElementById('translationFeed').appendChild(translationDiv);
    document.getElementById('translationFeed').scrollTop = document.getElementById('translationFeed').scrollHeight;
    
    // Play audio if available
    if (message.audio_data) {
        console.log('Playing translated audio, size:', message.audio_data.length);
        this.playTranslatedAudio(message.audio_data);
    } else {
        console.log('No audio data received');
    }
}

playTranslatedAudio(audioHex) {
    try {
        console.log('Converting audio hex to playable format...');
        
        // Convert hex string to bytes
        const audioBytes = new Uint8Array(
            audioHex.match(/.{1,2}/g).map(byte => parseInt(byte, 16))
        );
        
        console.log('Audio bytes length:', audioBytes.length);
        
        // Create blob with proper MIME type for MP3
        const audioBlob = new Blob([audioBytes], { type: 'audio/mpeg' });
        const audioUrl = URL.createObjectURL(audioBlob);
        
        console.log('Created audio URL:', audioUrl);
        
        const audio = new Audio(audioUrl);
        
        // Add event listeners for debugging
        audio.addEventListener('loadstart', () => console.log('Audio loading started'));
        audio.addEventListener('canplay', () => console.log('Audio can play'));
        audio.addEventListener('play', () => console.log('Audio started playing'));
        audio.addEventListener('ended', () => {
            console.log('Audio finished playing');
            URL.revokeObjectURL(audioUrl);
        });
        audio.addEventListener('error', (e) => {
            console.error('Audio playback error:', e);
            URL.revokeObjectURL(audioUrl);
        });
        
        // Try to play
        audio.play().then(() => {
            console.log('Audio play() promise resolved');
        }).catch(error => {
            console.error('Audio play() failed:', error);
            URL.revokeObjectURL(audioUrl);
            
            // Fallback: try with audio/wav MIME type
            this.playTranslatedAudioFallback(audioBytes);
        });
        
    } catch (error) {
        console.error('Error processing translated audio:', error);
    }
}

playTranslatedAudioFallback(audioBytes) {
    try {
        console.log('Trying fallback audio playback...');
        
        // Try with audio/wav MIME type
        const audioBlob = new Blob([audioBytes], { type: 'audio/wav' });
        const audioUrl = URL.createObjectURL(audioBlob);
        const audio = new Audio(audioUrl);
        
        audio.play().then(() => {
            console.log('Fallback audio playback successful');
            setTimeout(() => URL.revokeObjectURL(audioUrl), 5000);
        }).catch(error => {
            console.error('Fallback audio playback also failed:', error);
            URL.revokeObjectURL(audioUrl);
        });
        
    } catch (error) {
        console.error('Fallback audio processing failed:', error);
    }
}

    
    sendChatMessage(message) {
        this.socket.send(JSON.stringify({
            type: 'chat_message',
            message: message,
            timestamp: Date.now() / 1000
        }));
        
        // Display own message
        this.displayChatMessage({
            user_id: this.userId,
            message: message,
            timestamp: Date.now() / 1000
        });
    }
    
    displayChatMessage(message) {
        const chatDiv = document.createElement('div');
        chatDiv.className = 'chat-message';
        chatDiv.innerHTML = `
            <span class="chat-user">User ${message.user_id}:</span>
            <span class="chat-text">${message.message}</span>
            <span class="chat-time">${new Date(message.timestamp * 1000).toLocaleTimeString()}</span>
        `;
        
        document.getElementById('chatMessages').appendChild(chatDiv);
        document.getElementById('chatMessages').scrollTop = document.getElementById('chatMessages').scrollHeight;
    }
    
    showSpeechIndicator(userId) {
        // Show visual indicator that user is speaking
        const indicator = document.createElement('div');
        indicator.className = 'speech-indicator';
        indicator.textContent = `User ${userId} is speaking...`;
        indicator.id = `speech-${userId}`;
        
        document.getElementById('speechIndicators').appendChild(indicator);
        
        // Remove after 3 seconds
        setTimeout(() => {
            const element = document.getElementById(`speech-${userId}`);
            if (element) element.remove();
        }, 3000);
    }
    
    // WebRTC methods would be implemented here for video calling
    // This is a simplified version focusing on the translation integration
    
    handleUserJoined(message) {
        console.log(`User ${message.user_id} joined`);
        // Update UI to show new user
    }
    
    handleUserLeft(message) {
        console.log(`User ${message.user_id} left`);
        // Update UI to remove user
    }
    
    handleWebRTCMessage(message) {
        // Handle WebRTC signaling for video calls
        console.log('WebRTC message:', message);
    }
}

// Initialize when page loads
document.addEventListener('DOMContentLoaded', () => {
    const roomId = window.location.pathname.split('/').pop();
    window.translator = new VideoCallTranslator(roomId);
});
