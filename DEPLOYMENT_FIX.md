# 🚨 URGENT: Fix Socket.IO Connection Timeout on Render

## Problem
Your frontend is getting Socket.IO timeout errors:
```
[Socket] Connect error: timeout
WebSocket connection to 'wss://calsync-backend-nmxe.onrender.com/socket.io/?EIO=4&transport=websocket' failed
```

## Root Cause
The backend on Render is likely:
1. **Not redeployed** with the Socket.IO fixes
2. **Missing eventlet** dependency  
3. **Still using old gunicorn config** (gthread worker instead of eventlet)

## 🔧 IMMEDIATE FIX - Deploy to Render

### Step 1: Verify Local Changes
```bash
# Check that requirements.txt has eventlet
grep eventlet requirements.txt
# Should show: eventlet==0.33.3

# Check that Procfile has eventlet worker
cat Procfile  
# Should show: gunicorn --worker-class eventlet -w 1 --bind 0.0.0.0:$PORT --timeout 120 app:app
```

### Step 2: Commit and Push to GitHub
```bash
git add .
git commit -m "Fix Socket.IO WebSocket support with eventlet worker"
git push origin main
```

### Step 3: Verify Render Deployment
1. Go to https://dashboard.render.com/
2. Find your `calsync-backend` service
3. Check the **Events** tab - should show "Deploy succeeded"
4. Check the **Logs** tab for these messages:
   ```
   ✅ Socket.IO server loaded
   ✅ Socket.IO initialized with Flask app
   🔌 Starting server with Socket.IO support for WebRTC signaling...
   [INFO] Using worker: eventlet
   ```

### Step 4: Test Backend Health
Open in browser:
```
https://calsync-backend-nmxe.onrender.com/health
```

Should return:
```json
{
  "status": "healthy",
  "socketio": "available",
  "socketio_async_mode": "eventlet",
  "message": "Calendar App API is running"
}
```

**If `socketio_async_mode` is `null` or `threading`, the deployment failed!**

## ⚠️ If Deployment Fails

### Check Render Build Logs
Look for errors like:
```
ERROR: Could not find a version that satisfies the requirement eventlet
```

### Manual Render Configuration

If auto-deploy doesn't work, manually update in Render dashboard:

1. Go to **Settings** → **Build & Deploy**
2. Set **Start Command**:
   ```bash
   gunicorn --worker-class eventlet -w 1 --bind 0.0.0.0:$PORT --timeout 120 app:app
   ```

3. Go to **Environment** → Add/Update:
   - `PYTHON_VERSION`: `3.11.9`
   - `FLASK_ENV`: `production`

4. Click **Manual Deploy** → **Deploy latest commit**

## 🧪 Test Socket.IO Connection

After successful deployment, test with curl:

```bash
# Test HTTP endpoint
curl https://calsync-backend-nmxe.onrender.com/health

# Should show socketio: "available" and socketio_async_mode: "eventlet"
```

## 🔍 Frontend Socket.IO Configuration

Your frontend should connect like this:

```javascript
import io from 'socket.io-client';

const socket = io('https://calsync-backend-nmxe.onrender.com', {
  transports: ['websocket', 'polling'],
  reconnection: true,
  reconnectionAttempts: 5,
  reconnectionDelay: 1000,
  timeout: 10000,
  autoConnect: true
});

socket.on('connect', () => {
  console.log('[Socket] Connected:', socket.id);
});

socket.on('connect_error', (error) => {
  console.error('[Socket] Connect error:', error.message);
});
```

## 🚀 Expected Results After Fix

### Backend Logs (Render)
```
✅ Socket.IO server loaded
✅ Socket.IO initialized with Flask app  
🔌 Starting server with Socket.IO support for WebRTC signaling...
[INFO] Booting worker with pid: 123
[INFO] Using worker: eventlet
✅ [Socket.IO] Client connected: abc123
🚪 [Socket.IO] join-meeting: John Doe (peer-123) joining ABC1234567
```

### Frontend Logs (Browser Console)
```
[Socket] Connected: abc123
[Socket] Received existing-participants: [...]
[WebRTC] Creating peer connection for: peer-456
[WebRTC] Sending offer to: peer-456
```

## 🐛 Still Not Working?

### Check 1: Verify Eventlet is Installed
In Render Shell (Dashboard → Shell):
```bash
pip list | grep eventlet
# Should show: eventlet    0.33.3
```

### Check 2: Verify gunicorn worker
In Render logs, search for:
```
[INFO] Using worker: 
```
Must show `eventlet`, not `sync`, `gthread`, or `gevent`

### Check 3: Force Rebuild on Render
1. Go to Render Dashboard
2. Click **Manual Deploy** → **Clear build cache & deploy**
3. Wait for rebuild
4. Check logs again

### Check 4: Test with Socket.IO Test Script
```bash
# Install python socketio client
pip install python-socketio[client]

# Run test script
python test_socketio_connection.py https://calsync-backend-nmxe.onrender.com

# Should show: ✅ Socket.IO test completed successfully!
```

## 📝 Checklist

- [ ] `requirements.txt` has `eventlet==0.33.3`
- [ ] `Procfile` uses `--worker-class eventlet`
- [ ] `render.yaml` uses `--worker-class eventlet`
- [ ] Changes committed and pushed to GitHub
- [ ] Render shows "Deploy succeeded"
- [ ] `/health` endpoint shows `"socketio": "available"`
- [ ] `/health` endpoint shows `"socketio_async_mode": "eventlet"`
- [ ] Render logs show `[INFO] Using worker: eventlet`
- [ ] Render logs show `🔌 Starting server with Socket.IO support`
- [ ] Frontend can connect (no timeout errors)
- [ ] Participants can see each other in meetings

## 🆘 Emergency Fallback

If eventlet doesn't work on Render, try `gevent`:

1. Update `requirements.txt`:
   ```
   gevent==23.9.1
   gevent-websocket==0.10.1
   ```

2. Update `Procfile` and `render.yaml`:
   ```
   gunicorn --worker-class gevent -w 1 --bind 0.0.0.0:$PORT --timeout 120 app:app
   ```

3. Update `socketio_server.py`:
   ```python
   socketio = SocketIO(
       cors_allowed_origins="*",
       async_mode='gevent',  # Changed from eventlet
       logger=True,
       engineio_logger=True
   )
   ```

4. Commit and push

## 📞 Next Steps

1. **Deploy immediately** - push to GitHub, wait for Render auto-deploy
2. **Verify deployment** - check `/health` endpoint
3. **Test frontend** - refresh browser, try joining meeting
4. **Monitor logs** - watch Render logs for Socket.IO messages
5. **Test with 2 users** - open meeting in 2 browser tabs/windows

---

**After successful deployment, you should see participants immediately upon joining!**
