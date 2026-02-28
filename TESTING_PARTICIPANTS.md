# 🔍 Real-Time Meeting Participant Debugging Guide

## ✅ What I Just Fixed

### Enhanced Socket.IO Logging
Added detailed logging to track every step of the join-meeting process:
- When join-meeting event is received
- Meeting validation
- Participant creation  
- Room joining
- Active peer tracking
- Broadcasting to other participants

### Added Debugging Endpoint
New endpoint to check active Socket.IO connections:
```
GET /meetings/<meeting_code>/debug/active-peers
```

---

## 🧪 TESTING PROCEDURE

### Step 1: Wait for Render Deployment (2-3 minutes)
The backend is redeploying with enhanced logging. Check Render logs for:
```
✅ Socket.IO server loaded
✅ Socket.IO initialized with Flask app
🔌 Starting server with Socket.IO support for WebRTC signaling...
```

### Step 2: Test with Two Browser Windows

**Window 1 (First User):**
1. Open meeting: `http://localhost:3000/meetings/2J4EEPTSGE`
2. Check browser console for:
   ```
   [Socket] Connected: <socket-id>
   [Meeting] Emitting join-meeting with peer_id: <peer-id>
   [Meeting] Existing participants: []
   ```

**Window 2 (Second User):**
1. Open SAME meeting: `http://localhost:3000/meetings/2J4EEPTSGE`
2. Check browser console for:
   ```
   [Socket] Connected: <socket-id>
   [Meeting] Emitting join-meeting with peer_id: <peer-id>
   [Meeting] Existing participants: [{display_name: "..."}]
   ```

**Window 1 should NOW show:**
```
[Meeting] User joined: <display-name>
```

### Step 3: Check Backend Logs (Render Dashboard)

You should see in Render logs:
```
🚪 [Socket.IO] join-meeting received:
   Meeting Code: 2J4EEPTSGE
   Peer ID: peer-abc123
   User ID: None
   Display Name: Guest
   Socket ID: xyz789
   ✅ Meeting found: Daily Standup
   ✅ Participant record created
   ✅ Joined Socket.IO room: 2J4EEPTSGE
   ✅ Stored peer info. Total in room: 1
   → Sending 0 existing participants to Guest
   → Broadcasting 'user-joined' to room 2J4EEPTSGE
   ✅ Join complete for Guest
```

When second user joins:
```
🚪 [Socket.IO] join-meeting received:
   Meeting Code: 2J4EEPTSGE
   ...
   ✅ Stored peer info. Total in room: 2
   → Sending 1 existing participants to Guest2
   → Existing peers: ['Guest']
   → Broadcasting 'user-joined' to room 2J4EEPTSGE
```

### Step 4: Use Debug Endpoint to Verify Active Peers

Open in browser or use curl:
```bash
curl https://calsync-backend-nmxe.onrender.com/meetings/2J4EEPTSGE/debug/active-peers
```

Expected response:
```json
{
  "meeting_code": "2J4EEPTSGE",
  "active_peer_count": 2,
  "peers": [
    {
      "peer_id": "peer-abc123",
      "display_name": "Guest",
      "user_id": null,
      "socket_id": "xyz789"
    },
    {
      "peer_id": "peer-def456",
      "display_name": "Guest2", 
      "user_id": null,
      "socket_id": "uvw012"
    }
  ],
  "all_meetings": ["2J4EEPTSGE"],
  "total_meetings_with_peers": 1
}
```

---

## 🐛 Troubleshooting

### Issue: "Meeting not found" in backend logs

**Fix:** Create a new meeting first
```bash
# Use your frontend to create a meeting, or use REST API
curl -X POST https://calsync-backend-nmxe.onrender.com/meetings/create \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <your-jwt-token>" \
  -d '{
    "title": "Test Meeting",
    "scheduled_start": "2026-02-28T10:00:00",
    "scheduled_end": "2026-02-28T11:00:00"
  }'
```

### Issue: Active peer count shows 0

**Possible causes:**
1. Socket.IO not connecting (check frontend console)
2. join-meeting event not being emitted
3. Meeting code mismatch

**Debug steps:**
1. Check frontend console: `[Socket] Connected: <id>` should appear
2. Check frontend console: `[Meeting] Emitting join-meeting` should appear
3. Check backend Render logs: `🚪 [Socket.IO] join-meeting received` should appear
4. Call debug endpoint to see active peers

### Issue: First user doesn't see second user join

**Check backend logs for:**
```
→ Broadcasting 'user-joined' to room <meeting_code>
```

**Check frontend for event listener:**
```typescript
socket.on('user-joined', (data) => {
  console.log('[Meeting] User joined:', data.display_name);
  // This MUST be present in your frontend code
});
```

### Issue: 500 Error on /meetings/<code>/join endpoint

**This REST endpoint is SEPARATE from Socket.IO join-meeting event.**

The enhanced logging will now show exactly what's failing:
```
❌ Error in join_meeting for 2J4EEPTSGE: <error-message>
<full-traceback>
```

Check Render logs for the specific error and traceback.

---

## 📋 Complete Frontend Event Checklist

Your frontend MUST have these Socket.IO event listeners:

```typescript
// ✅ Required events
socket.on('connect', () => { ... });
socket.on('disconnect', () => { ... });
socket.on('connect_error', (error) => { ... });

// ✅ Meeting events
socket.on('existing-participants', (data) => {
  console.log('Existing participants:', data.participants);
  setParticipants(data.participants); // Update state!
});

socket.on('user-joined', (data) => {
  console.log('User joined:', data.display_name);
  setParticipants(prev => [...prev, data]); // Add to state!
});

socket.on('user-left', (data) => {
  console.log('User left:', data.peer_id);
  setParticipants(prev => prev.filter(p => p.peer_id !== data.peer_id));
});

// ✅ WebRTC signaling events
socket.on('webrtc-offer', async (data) => { ... });
socket.on('webrtc-answer', async (data) => { ... });
socket.on('webrtc-ice-candidate', async (data) => { ... });
```

---

## 🎯 Expected Flow (After Fix)

1. **User 1 joins:**
   - Frontend: Socket connects
   - Frontend: Emits `join-meeting`
   - Backend: Receives event, creates participant, stores in `active_peers`
   - Backend: Sends `existing-participants` (empty array)
   - Frontend: Shows "Participants (1): You"

2. **User 2 joins:**
   - Frontend: Socket connects
   - Frontend: Emits `join-meeting`
   - Backend: Receives event, creates participant, stores in `active_peers`
   - Backend: Sends `existing-participants` to User 2 (array with User 1)
   - Backend: Broadcasts `user-joined` to User 1
   - Frontend User 2: Shows "Participants (2): You, User1"
   - Frontend User 1: Receives `user-joined`, shows "Participants (2): You, User2"

3. **WebRTC Connection:**
   - User 2 creates peer connection for User 1
   - User 2 sends offer via `webrtc-offer` event
   - Backend relays to User 1
   - User 1 sends answer via `webrtc-answer` event
   - ICE candidates exchanged
   - Video/audio streams connected!

---

## 📞 Next Steps After Deployment

1. **Wait 2-3 minutes** for Render to redeploy
2. **Open Render dashboard** → Logs tab
3. **Test with 2 browser windows** as described above
4. **Check backend logs** for the detailed Socket.IO messages
5. **Use debug endpoint** to verify active peers
6. **Report back** with:
   - Frontend console logs
   - Backend Render logs  
   - Debug endpoint response
   - What you're seeing in the UI

---

## 🔍 Quick Debug Commands

```bash
# Check backend health
curl https://calsync-backend-nmxe.onrender.com/health

# Check active peers in meeting
curl https://calsync-backend-nmxe.onrender.com/meetings/2J4EEPTSGE/debug/active-peers

# Test Socket.IO from command line (if python-socketio installed)
python test_socketio_connection.py https://calsync-backend-nmxe.onrender.com
```

---

**The backend now has COMPREHENSIVE logging. After redeployment, we'll be able to see EXACTLY where the participant tracking is failing!**
