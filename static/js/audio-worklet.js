class AudioProcessor extends AudioWorkletProcessor {
    constructor() {
        super();
        this.bufferSize = 480; // 30ms at 16kHz
        this.buffer = new Float32Array(this.bufferSize);
        this.bufferIndex = 0;
        this.frameCount = 0;
        
        console.log('AudioWorklet processor initialized with buffer size:', this.bufferSize);
    }
    
    process(inputs, outputs, parameters) {
        const input = inputs[0];
        
        if (input.length > 0) {
            const inputChannel = input[0];
            
            // Calculate audio level to avoid sending silent frames
            let maxLevel = 0;
            for (let i = 0; i < inputChannel.length; i++) {
                maxLevel = Math.max(maxLevel, Math.abs(inputChannel[i]));
                
                this.buffer[this.bufferIndex] = inputChannel[i];
                this.bufferIndex++;
                
                if (this.bufferIndex >= this.bufferSize) {
                    // Only send if audio level is above threshold
                    if (maxLevel > 0.01) {
                        // Convert float32 to int16 with proper scaling
                        const int16Array = new Int16Array(this.bufferSize);
                        for (let j = 0; j < this.bufferSize; j++) {
                            // Ensure proper scaling to int16 range
                            const sample = Math.max(-1, Math.min(1, this.buffer[j]));
                            int16Array[j] = sample * 32767;
                        }
                        
                        // Create proper byte array
                        const audioBytes = new Uint8Array(int16Array.buffer);
                        
                        console.log(`Sending audio frame: ${audioBytes.length} bytes, max level: ${maxLevel}`);
                        
                        // Send audio frame
                        this.port.postMessage({
                            type: 'audio-frame',
                            audioData: audioBytes,
                            audioLevel: maxLevel
                        });
                    }
                    
                    this.bufferIndex = 0;
                    maxLevel = 0;
                }
            }
        }
        
        return true;
    }
}

registerProcessor('audio-processor', AudioProcessor);
