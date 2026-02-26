# Socket.IO WebRTC Signaling - Debugging Guide

## What Was Fixed

### 1. **Critical: Changed `app.run()` to `socketio.run()`**
- **Problem**: Using `app.run()` doesn't start the Socket.IO server
- **Fix**: Now using `socketio.run(app)` in [app.py](app.py#L2463)
- **Impact**: Socket.IO server now actually runs and can handle WebSocket connections

### 2. **Production Deployment Fix** 
- **Problem**: Gunicorn was using `gthread` worker which doesn't support WebSockets
- **Fix**: Changed to `eventlet` worker in [Procfile](Procfile) and [render.yaml](render.yaml)
- **Dependencies**: Added `eventlet==0.33.3` to [requirements.txt](requirements.txt)

### 3. **Enhanced Logging**
Added detailed logging to all Socket.IO handlers in [socketio_server.py](socketio_server.py):
- ✅ Connection events with origin and user-agent
- 📞 WebRTC signaling (offer/answer/ICE)
- 🚪 Join/leave meeting events
- ❌ Error handling

### 4. **Configuration Improvements**
- Added `logger=True` and `engineio_logger=True` for better debugging
- Increased `ping_timeout=60` and `ping_interval=25` for stability
- Explicit `async_mode='eventlet'` configuration

## How to Test

### Frontend Console Debugging

When users join a meeting, they'll see these console logs:

**✅ Successful Connection:**
```
[Socket] Connected: <socket-id>
[WebRTC] Creating peer connection for: <peer-id>
[WebRTC] Sending offer to: <peer-id>
[WebRTC] Received answer from: <peer-id>
[WebRTC] Adding ICE candidate
```

**❌ Connection Failure:**
```
[Socket] Connect error: <error-message>
```

### Backend Console Logs

You should see these in your server logs:

**When a user joins:**
```
✅ [Socket.IO] Client connected: <socket-id>
   Origin: http://localhost:3000
   User-Agent: Mozilla/5.0...
🚪 [Socket.IO] join-meeting: John Doe (peer-123) joining ABC1234567
   → Sending 2 existing participants to John Doe
```

**When WebRTC signaling happens:**
```
📞 [WebRTC] Offer from peer-123 → peer-456 in ABC1234567
   ✅ Forwarding offer to socket def456
📞 [WebRTC] Answer from peer-456 → peer-123 in ABC1234567
   ✅ Forwarding answer to socket abc123
🧊 [WebRTC] ICE candidate from peer-123 → peer-456
```

**If signaling fails:**
```
   ❌ Target peer peer-456 not found in meeting ABC1234567
```

## Deployment Steps

### For Render

1. **Push changes to GitHub**
   ```bash
   git add .
   git commit -m "Fix Socket.IO WebRTC signaling for video meetings"
   git push
   ```

2. **Render will automatically redeploy** with the new configurations

3. **Verify deployment**
   - Check Render logs for: `🔌 Starting server with Socket.IO support for WebRTC signaling...`
   - Look for: `✅ Socket.IO initialized with Flask app`

### Local Testing

1. **Install new dependencies**
   ```bash
   pip install -r requirements.txt
   ```

2. **Run the server**
   ```bash
   python app.py
   ```

3. **Look for startup message**
   ```
   🔌 Starting server with Socket.IO support for WebRTC signaling...
   ✅ Socket.IO server loaded
   ✅ Socket.IO initialized with Flask app
   ```

## Common Issues

### Issue: "Can't see other participants"

**Possible Causes:**
1. Socket.IO not connecting (check browser console for `[Socket] Connected`)
2. WebRTC offer not reaching target peer (check backend logs)
3. Firewall blocking WebSocket connections
4. CORS issues (origins not allowed)

**Debug Steps:**
1. Open browser DevTools → Console
2. Look for `[Socket] Connected: <id>` message
3. If you see `[Socket] Connect error`, check:
   - Backend is running
   - CORS allows your frontend origin
   - No firewall blocking WebSocket (port 5000)

### Issue: "Socket.IO connects but no video"

**Possible Causes:**
1. WebRTC signaling not being relayed
2. ICE candidates not being exchanged
3. Peer IDs don't match

**Debug Steps:**
1. Check backend logs for WebRTC signaling messages
2. Verify you see: `📞 [WebRTC] Offer from X → Y`
3. Check if target peer exists: should NOT see `❌ Target peer not found`

### Issue: "Works locally but not in production"

**Fixed by using eventlet worker!**

Previously this was caused by:
- Gunicorn using wrong worker class
- Now uses `eventlet` which supports WebSockets

If still failing:
1. Check Render logs for eventlet worker: `[INFO] Using worker: eventlet`
2. Verify Socket.IO is initialized: `✅ Socket.IO initialized with Flask app`
3. Check for runtime errors in Render logs

## WebSocket Connection Flow

```
Frontend                     Backend                      Peer
   |                            |                           |
   |--[socket.connect()]------->|                           |
   |<---[connected event]-------|                           |
   |                            |                           |
   |--[join-meeting]----------->|                           |
   |<--[existing-participants]--|                           |
   |                            |----[user-joined]--------->|
   |                            |                           |
   |--[webrtc-offer]----------->|----[webrtc-offer]-------->|
   |<--[webrtc-answer]----------|<---[webrtc-answer]--------|
   |--[ice-candidate]---------->|----[ice-candidate]------->|
   |<--[ice-candidate]----------|<---[ice-candidate]--------|
   |                            |                           |
   [VIDEO CONNECTION ESTABLISHED]
```

## Frontend Socket.IO Client Code Example

Your frontend should look something like this:

```javascript
import io from 'socket.io-client';

const socket = io('https://your-backend.onrender.com', {
  transports: ['websocket', 'polling'],
  reconnection: true,
  reconnectionAttempts: 5,
  reconnectionDelay: 1000
});

socket.on('connect', () => {
  console.log('[Socket] Connected:', socket.id);
});

socket.on('connect_error', (error) => {
  console.error('[Socket] Connect error:', error.message);
});

socket.on('existing-participants', (data) => {
  console.log('[Socket] Existing participants:', data.participants);
  // Create peer connections for each existing participant
  data.participants.forEach(participant => {
    createPeerConnection(participant.peer_id);
  });
});

socket.on('user-joined', (data) => {
  console.log('[Socket] User joined:', data.display_name);
  // Create peer connection and send offer
  createPeerConnection(data.peer_id);
});

socket.on('webrtc-offer', async (data) => {
  console.log('[WebRTC] Received offer from:', data.sender_peer_id);
  // Handle offer and send answer
});

socket.on('webrtc-answer', async (data) => {
  console.log('[WebRTC] Received answer from:', data.sender_peer_id);
  // Handle answer
});

socket.on('webrtc-ice-candidate', async (data) => {
  console.log('[WebRTC] Received ICE candidate from:', data.sender_peer_id);
  // Add ICE candidate
});
```

## Testing Checklist

- [ ] Backend starts with "🔌 Starting server with Socket.IO support"
- [ ] Browser console shows "[Socket] Connected: <id>"
- [ ] Backend logs show "✅ [Socket.IO] Client connected"
- [ ] Joining meeting triggers "🚪 [Socket.IO] join-meeting" log
- [ ] Second user joining triggers "user-joined" event
- [ ] WebRTC offers are being sent: "📞 [WebRTC] Offer from X → Y"
- [ ] WebRTC answers are received: "📞 [WebRTC] Answer from Y → X"
- [ ] ICE candidates are exchanged: "🧊 [WebRTC] ICE candidate"
- [ ] Video/audio streams appear for both participants

## Additional Resources

- [Flask-SocketIO Documentation](https://flask-socketio.readthedocs.io/)
- [WebRTC Signaling](https://developer.mozilla.org/en-US/docs/Web/API/WebRTC_API/Signaling_and_video_calling)
- [Socket.IO Client API](https://socket.io/docs/v4/client-api/)
