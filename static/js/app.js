class VideoCallApp {
    constructor() {
        this.supportedLanguages = {};
        this.init();
    }

    async init() {
        await this.loadSupportedLanguages();
        this.setupEventListeners();
        this.checkPermissions();
    }

    async loadSupportedLanguages() {
        try {
            const response = await fetch('/api/languages');
            const data = await response.json();
            this.supportedLanguages = data.languages;
        } catch (error) {
            console.error('Failed to load supported languages:', error);
        }
    }

    setupEventListeners() {
        // Create room button
        document.getElementById('createRoomBtn').addEventListener('click', () => {
            this.createRoom();
        });

        // Join room button
        document.getElementById('joinRoomBtn').addEventListener('click', () => {
            this.joinRoom();
        });

        // Copy room ID button
        document.getElementById('copyRoomId').addEventListener('click', () => {
            this.copyRoomId();
        });

        // Enter key handlers
        document.getElementById('roomNameInput').addEventListener('keypress', (e) => {
            if (e.key === 'Enter') this.createRoom();
        });

        document.getElementById('joinRoomInput').addEventListener('keypress', (e) => {
            if (e.key === 'Enter') this.joinRoom();
        });

        // Language selection change handlers
        document.getElementById('defaultLanguage').addEventListener('change', (e) => {
            this.updateLanguageSelection(e.target.value);
        });

        document.getElementById('joinLanguage').addEventListener('change', (e) => {
            this.updateLanguageSelection(e.target.value);
        });
    }

    async createRoom() {
    const roomNameInput = document.getElementById('roomNameInput');
    const defaultLanguageSelect = document.getElementById('defaultLanguage');
    
    let roomName = roomNameInput.value.trim();
    const language = defaultLanguageSelect.value;

    // FIXED: Allow English and check for proper selection
    if (!language || language === '' || defaultLanguageSelect.selectedIndex === 0) {
        this.showError('Please select your preferred language');
        return;
    }

    // Generate room ID if no name provided
    if (!roomName) {
        roomName = this.generateRoomId();
    }

    // Validate room name
    if (!this.validateRoomName(roomName)) {
        this.showError('Room name can only contain letters, numbers, and hyphens');
        return;
    }

    // Store language preference
    sessionStorage.setItem('preferredLanguage', language);
    sessionStorage.setItem('roomRole', 'creator');

    // Show generated room ID
    document.getElementById('generatedRoomId').textContent = roomName;
    document.getElementById('roomIdDisplay').style.display = 'block';

    // Show loading and redirect
    this.showLoading();
    
    setTimeout(() => {
        window.location.href = `/room/${roomName}`;
    }, 1500);
}


    joinRoom() {
    const joinRoomInput = document.getElementById('joinRoomInput');
    const joinLanguageSelect = document.getElementById('joinLanguage');
    
    const roomId = joinRoomInput.value.trim();
    const language = joinLanguageSelect.value;

    if (!roomId) {
        this.showError('Please enter a room ID');
        return;
    }

    // FIXED: Allow English and check for proper selection
    if (!language || language === '' || joinLanguageSelect.selectedIndex === 0) {
        this.showError('Please select your preferred language');
        return;
    }

    if (!this.validateRoomName(roomId)) {
        this.showError('Invalid room ID format');
        return;
    }

    // Store language preference
    sessionStorage.setItem('preferredLanguage', language);
    sessionStorage.setItem('roomRole', 'joiner');

    // Show loading and redirect
    this.showLoading();
    
    setTimeout(() => {
        window.location.href = `/room/${roomId}`;
    }, 1500);
}


    generateRoomId() {
        const adjectives = ['amazing', 'bright', 'creative', 'dynamic', 'elegant', 'fantastic', 'great', 'happy'];
        const nouns = ['meeting', 'chat', 'talk', 'conference', 'discussion', 'session', 'room', 'space'];
        
        const adjective = adjectives[Math.floor(Math.random() * adjectives.length)];
        const noun = nouns[Math.floor(Math.random() * nouns.length)];
        const number = Math.floor(Math.random() * 1000);
        
        return `${adjective}-${noun}-${number}`;
    }

    validateRoomName(roomName) {
        // Allow alphanumeric characters and hyphens
        const regex = /^[a-zA-Z0-9-]+$/;
        return regex.test(roomName) && roomName.length >= 3 && roomName.length <= 50;
    }

    copyRoomId() {
        const roomId = document.getElementById('generatedRoomId').textContent;
        
        if (navigator.clipboard) {
            navigator.clipboard.writeText(roomId).then(() => {
                this.showSuccess('Room ID copied to clipboard!');
            }).catch(() => {
                this.fallbackCopyToClipboard(roomId);
            });
        } else {
            this.fallbackCopyToClipboard(roomId);
        }
    }

    fallbackCopyToClipboard(text) {
        const textArea = document.createElement('textarea');
        textArea.value = text;
        textArea.style.position = 'fixed';
        textArea.style.left = '-999999px';
        textArea.style.top = '-999999px';
        document.body.appendChild(textArea);
        textArea.focus();
        textArea.select();
        
        try {
            document.execCommand('copy');
            this.showSuccess('Room ID copied to clipboard!');
        } catch (err) {
            this.showError('Failed to copy room ID');
        }
        
        document.body.removeChild(textArea);
    }

    async checkPermissions() {
        try {
            // Check if media permissions are available
            const stream = await navigator.mediaDevices.getUserMedia({ 
                video: true, 
                audio: true 
            });
            
            // Stop the test stream
            stream.getTracks().forEach(track => track.stop());
            
            this.showPermissionStatus('granted');
        } catch (error) {
            console.error('Media permissions not granted:', error);
            this.showPermissionStatus('denied');
        }
    }

    showPermissionStatus(status) {
        const existingAlert = document.querySelector('.permission-alert');
        if (existingAlert) existingAlert.remove();

        const alert = document.createElement('div');
        alert.className = `permission-alert ${status === 'granted' ? 'success' : 'warning'}`;
        
        if (status === 'granted') {
            alert.innerHTML = `
                <span class="alert-icon">✅</span>
                <span>Camera and microphone permissions granted</span>
            `;
        } else {
            alert.innerHTML = `
                <span class="alert-icon">⚠️</span>
                <span>Camera and microphone access is required for video calls</span>
                <button onclick="this.parentElement.remove()" class="alert-dismiss">×</button>
            `;
        }

        document.querySelector('.hero-section').appendChild(alert);
        
        // Auto-remove success alerts
        if (status === 'granted') {
            setTimeout(() => {
                if (alert.parentElement) alert.remove();
            }, 3000);
        }
    }

    updateLanguageSelection(language) {
        if (language && language !== 'en') {
            const languageName = Object.keys(this.supportedLanguages).find(
                key => this.supportedLanguages[key] === language
            );
            
            if (languageName) {
                console.log(`Selected language: ${languageName} (${language})`);
            }
        }
    }

    showLoading() {
        document.getElementById('loadingModal').style.display = 'flex';
    }

    hideLoading() {
        document.getElementById('loadingModal').style.display = 'none';
    }

    showError(message) {
        this.showNotification(message, 'error');
    }

    showSuccess(message) {
        this.showNotification(message, 'success');
    }

    showNotification(message, type = 'info') {
        // Remove existing notifications
        const existing = document.querySelectorAll('.notification');
        existing.forEach(n => n.remove());

        const notification = document.createElement('div');
        notification.className = `notification ${type}`;
        notification.innerHTML = `
            <span class="notification-message">${message}</span>
            <button onclick="this.parentElement.remove()" class="notification-close">×</button>
        `;

        document.body.appendChild(notification);

        // Auto-remove after 5 seconds
        setTimeout(() => {
            if (notification.parentElement) {
                notification.remove();
            }
        }, 5000);
    }

    // Utility method to get language name from code
    getLanguageName(code) {
        return Object.keys(this.supportedLanguages).find(
            key => this.supportedLanguages[key] === code
        ) || code;
    }
}

// Initialize app when DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
    window.videoCallApp = new VideoCallApp();
});

// Handle page visibility changes
document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
        console.log('Page hidden - pausing features');
    } else {
        console.log('Page visible - resuming features');
    }
});

// Handle online/offline status
window.addEventListener('online', () => {
    console.log('Connection restored');
    document.body.classList.remove('offline');
});

window.addEventListener('offline', () => {
    console.log('Connection lost');
    document.body.classList.add('offline');
});
