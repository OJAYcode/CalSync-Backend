# 🔧 Frontend Socket.IO Connection Fix

## ⚠️ CRITICAL ISSUE

Your **backend is properly configured** (eventlet worker is running), but your **frontend Socket.IO client is timing out**.

## 🎯 Root Cause

The frontend Socket.IO client needs specific configuration to connect to your Render backend.

## ✅ SOLUTION - Update Frontend Socket.IO Configuration

### **1. Correct Socket.IO Client Setup**

Update your frontend Socket.IO connection code:

```typescript
// socket.ts or wherever you initialize Socket.IO
import io from 'socket.io-client';

const BACKEND_URL = 'https://calsync-backend-nmxe.onrender.com';

export const socket = io(BACKEND_URL, {
  // CRITICAL: Set these options
  transports: ['polling', 'websocket'], // Try polling FIRST, then upgrade to websocket
  reconnection: true,
  reconnectionAttempts: 10,
  reconnectionDelay: 500,
  reconnectionDelayMax: 2000,
  timeout: 20000, // 20 seconds timeout (not 10 seconds)
  autoConnect: true,
  
  // Additional options for Render
  path: '/socket.io/', // Default path
  withCredentials: false, // Set to true if using cookies
  forceNew: false,
  
  // Polling options for better compatibility
  upgrade: true,
  rememberUpgrade: true,
});

// Connection event handlers
socket.on('connect', () => {
  console.log('[Socket] Connected:', socket.id);
  console.log('[Socket] Transport:', socket.io.engine.transport.name);
});

socket.on('connect_error', (error) => {
  console.error('[Socket] Connect error:', error.message);
  console.error('[Socket] Error details:', error);
});

socket.on('disconnect', (reason) => {
  console.log('[Socket] Disconnected:', reason);
});

socket.on('error', (error) => {
  console.error('[Socket] Socket error:', error);
});

export default socket;
```

### **2. Key Changes Explained**

#### a) Transport Order
```typescript
transports: ['polling', 'websocket']
```
- **Start with polling** (HTTP long-polling) which is more reliable
- Then **upgrade to websocket** if stable
- Render sometimes has issues with direct WebSocket connections

#### b) Longer Timeout
```typescript
timeout: 20000  // 20 seconds instead of 10
```
- Render's free tier can be slow to wake up
- Longer timeout prevents premature connection failures

#### c) More Reconnection Attempts
```typescript
reconnectionAttempts: 10
reconnectionDelay: 500
```
- Retry more times in case of transient failures
- Faster initial retry (500ms instead of 1000ms)

### **3. Meeting Page Socket Setup**

In your meeting page component:

```typescript
// pages/meetings/[meetingCode]/page.tsx
'use client';

import { useEffect, useState } from 'react';
import { socket } from '@/lib/socket'; // Import the socket instance

export default function MeetingPage({ params }: { params: { meetingCode: string } }) {
  const [isConnected, setIsConnected] = useState(false);
  const [participants, setParticipants] = useState([]);

  useEffect(() => {
    // Connect socket if not already connected
    if (!socket.connected) {
      socket.connect();
    }

    // Socket event handlers
    const onConnect = () => {
      console.log('[Meeting] Socket connected');
      setIsConnected(true);
      
      // Join meeting room after connection
      socket.emit('join-meeting', {
        meeting_code: params.meetingCode,
        peer_id: generatePeerId(), // Your peer ID generation
        user_id: currentUser?.id || null,
        display_name: currentUser?.name || guestName
      });
    };

    const onDisconnect = () => {
      console.log('[Meeting] Socket disconnected');
      setIsConnected(false);
    };

    const onConnectError = (error: Error) => {
      console.error('[Meeting] Connection error:', error.message);
      setIsConnected(false);
    };

    const onExistingParticipants = (data: { participants: any[] }) => {
      console.log('[Meeting] Existing participants:', data.participants);
      setParticipants(data.participants);
      
      // Create peer connections for each existing participant
      data.participants.forEach(participant => {
        createPeerConnection(participant.peer_id);
      });
    };

    const onUserJoined = (data: { peer_id: string; display_name: string }) => {
      console.log('[Meeting] User joined:', data.display_name);
      setParticipants(prev => [...prev, data]);
      
      // Create peer connection and send offer
      createPeerConnection(data.peer_id);
    };

    const onUserLeft = (data: { peer_id: string }) => {
      console.log('[Meeting] User left:', data.peer_id);
      setParticipants(prev => prev.filter(p => p.peer_id !== data.peer_id));
      
      // Close peer connection
      closePeerConnection(data.peer_id);
    };

    // Attach event listeners
    socket.on('connect', onConnect);
    socket.on('disconnect', onDisconnect);
    socket.on('connect_error', onConnectError);
    socket.on('existing-participants', onExistingParticipants);
    socket.on('user-joined', onUserJoined);
    socket.on('user-left', onUserLeft);

    // If already connected, join immediately
    if (socket.connected) {
      onConnect();
    }

    // Cleanup on unmount
    return () => {
      socket.off('connect', onConnect);
      socket.off('disconnect', onDisconnect);
      socket.off('connect_error', onConnectError);
      socket.off('existing-participants', onExistingParticipants);
      socket.off('user-joined', onUserJoined);
      socket.off('user-left', onUserLeft);
      
      // Leave meeting
      socket.emit('leave-meeting', {
        meeting_code: params.meetingCode,
        peer_id: myPeerId
      });
    };
  }, [params.meetingCode]);

  return (
    <div>
      {/* Connection status indicator */}
      <div className="status">
        {isConnected ? '🟢 Connected' : '🔴 Connecting...'}
      </div>
      
      {/* Participants list */}
      <div className="participants">
        <h3>Participants ({participants.length})</h3>
        {participants.map(p => (
          <div key={p.peer_id}>
            {p.display_name}
          </div>
        ))}
      </div>
      
      {/* Video grid */}
      <div className="video-grid">
        {/* Your video and participant videos */}
      </div>
    </div>
  );
}
```

### **4. Common Issues & Solutions**

#### Issue: "Connect error: timeout"

**Solution 1: Check CORS**
Backend CORS is set to `*` so this should work, but verify:
```python
# In socketio_server.py - already configured
socketio = SocketIO(cors_allowed_origins="*", ...)
```

**Solution 2: Use Polling First**
```typescript
transports: ['polling', 'websocket']  // Polling FIRST
```

**Solution 3: Increase Timeout**
```typescript
timeout: 20000  // 20 seconds
```

#### Issue: "WebSocket connection failed"

This is normal! The client will fallback to polling automatically if websocket fails.

**Expected behavior:**
1. Try WebSocket → Fails
2. Fallback to polling → Succeeds
3. Upgrade to WebSocket → Succeeds

#### Issue: No participants showing

**Check sequence:**
1. Socket connects ✓
2. `join-meeting` event sent ✓
3. `existing-participants` event received ✓
4. `user-joined` event received when others join ✓

**Debug in console:**
```typescript
socket.onAny((event, ...args) => {
  console.log('[Socket Event]', event, args);
});
```

### **5. Environment Variables**

Make sure your frontend `.env` has:

```env
NEXT_PUBLIC_BACKEND_URL=https://calsync-backend-nmxe.onrender.com
# Or whatever your backend URL is
```

Then use it:
```typescript
const BACKEND_URL = process.env.NEXT_PUBLIC_BACKEND_URL || 'http://localhost:5000';
const socket = io(BACKEND_URL, { ... });
```

### **6. Test Connection**

Add this test component to verify Socket.IO:

```typescript
// components/SocketTest.tsx
'use client';

import { useEffect, useState } from 'react';
import { socket } from '@/lib/socket';

export default function SocketTest() {
  const [status, setStatus] = useState('disconnected');
  const [events, setEvents] = useState<string[]>([]);

  useEffect(() => {
    socket.on('connect', () => {
      setStatus('connected');
      setEvents(prev => [...prev, `Connected: ${socket.id}`]);
    });

    socket.on('disconnect', () => {
      setStatus('disconnected');
      setEvents(prev => [...prev, 'Disconnected']);
    });

    socket.on('connect_error', (error) => {
      setStatus('error');
      setEvents(prev => [...prev, `Error: ${error.message}`]);
    });

    if (!socket.connected) {
      socket.connect();
    }

    return () => {
      socket.off('connect');
      socket.off('disconnect');
      socket.off('connect_error');
    };
  }, []);

  return (
    <div style={{ padding: '20px', border: '1px solid #ccc' }}>
      <h3>Socket.IO Test</h3>
      <p>Status: <strong>{status}</strong></p>
      <div>
        <h4>Events:</h4>
        {events.map((event, i) => (
          <div key={i}>{event}</div>
        ))}
      </div>
    </div>
  );
}
```

### **7. Backend is Ready!**

Your backend already has:
- ✅ Socket.IO with eventlet worker
- ✅ Proper CORS configuration
- ✅ WebRTC signaling handlers
- ✅ Meeting room management

**Just fix the frontend client configuration!**

---

## 📋 Checklist

- [ ] Update socket.io client with `transports: ['polling', 'websocket']`
- [ ] Increase timeout to `20000` (20 seconds)
- [ ] Add connection event handlers
- [ ] Join meeting AFTER socket connects
- [ ] Listen for `existing-participants` event
- [ ] Listen for `user-joined` event
- [ ] Display participants in UI
- [ ] Test with 2 browser windows/tabs

---

## 🎯 Expected Flow

1. **User opens meeting page**
   - Socket tries to connect
   - Console: `[Socket] Connected: <id>`

2. **Socket emits `join-meeting`**
   - Backend adds to room
   - Backend sends `existing-participants`
   - Console: `[Meeting] Existing participants: [...]`

3. **Second user joins**
   - First user receives `user-joined` event
   - Console: `[Meeting] User joined: John Doe`
   - Participant appears in list

4. **WebRTC connection established**
   - Offer/answer exchange via Socket.IO
   - ICE candidates exchanged
   - Video/audio streams connected

---

## 🔍 Debugging Commands

**Test backend Socket.IO:**
```bash
python test_socketio_connection.py
```

**Check backend status:**
```bash
curl https://calsync-backend-nmxe.onrender.com/health
```

**Monitor all socket events in browser console:**
```javascript
socket.onAny((event, ...args) => {
  console.log('[📡 Socket Event]', event, args);
});
```

---

**The backend is ready - just update your frontend Socket.IO client configuration!**
