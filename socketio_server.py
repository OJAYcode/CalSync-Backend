#!/usr/bin/env python3
"""
Socket.IO Signaling Server for CalSync Video Conferencing
Handles WebRTC signaling, participant tracking, and real-time chat
"""

from flask_socketio import SocketIO, emit, join_room, leave_room, rooms
from flask import request
from database import db
from bson import ObjectId
from datetime import datetime

# Initialize Socket.IO with eventlet for production WebSocket support
socketio = SocketIO(
    cors_allowed_origins="*",
    async_mode='eventlet',  # Use eventlet for better WebSocket support in production
    logger=True,
    engineio_logger=True,
    ping_timeout=60,
    ping_interval=25
)

# Store active peer connections: { meeting_code: { peer_id: { user_id, socket_id, display_name } } }
active_peers = {}


def get_active_peers():
    """Helper function to get active peers (for debugging)"""
    return active_peers


@socketio.on('connect')
def handle_connect():
    print(f"✅ [Socket.IO] Client connected: {request.sid}")
    print(f"   Origin: {request.headers.get('Origin', 'Unknown')}")
    print(f"   User-Agent: {request.headers.get('User-Agent', 'Unknown')[:50]}...")
    emit('connected', {'sid': request.sid})


@socketio.on('ping-test')
def handle_ping_test(data):
    """Test event to verify Socket.IO is working"""
    print(f"🏓 [Socket.IO] Received ping-test: {data}")
    emit('pong-test', {'message': 'Backend received your ping!', 'data': data})


@socketio.on_error_default
def default_error_handler(e):
    """Handle Socket.IO errors"""
    print(f"❌ [Socket.IO] Error: {str(e)}")
    print(f"   Request SID: {request.sid}")
    import traceback
    traceback.print_exc()
    return {'error': str(e)}


@socketio.on('disconnect')
def handle_disconnect():
    print(f"❌ [Socket.IO] Client disconnected: {request.sid}")
    meeting_participants = db.get_collection('meeting_participants')

    # Find and remove from active peers
    for meeting_code, peers in list(active_peers.items()):
        for peer_id, info in list(peers.items()):
            if info['socket_id'] == request.sid:
                # Update participant left_at time
                participant = meeting_participants.find_one({
                    "peer_id": peer_id,
                    "left_at": None
                })

                if participant:
                    joined_at = participant.get('joined_at')
                    left_at = datetime.utcnow()
                    duration = (left_at - joined_at).total_seconds() if joined_at else 0

                    meeting_participants.update_one(
                        {"_id": participant['_id']},
                        {"$set": {
                            "left_at": left_at,
                            "duration_seconds": int(duration)
                        }}
                    )

                del peers[peer_id]

                # Notify others
                emit('user-left', {'peer_id': peer_id}, room=meeting_code)

                # Clean up empty rooms
                if not peers:
                    del active_peers[meeting_code]
                break


@socketio.on('join-meeting')
def handle_join_meeting(data):
    """
    User joins a meeting room
    data = { meeting_code, user_id, peer_id, display_name }
    """
    try:
        meeting_code = data.get('meeting_code')
        peer_id = data.get('peer_id')
        user_id = data.get('user_id')
        display_name = data.get('display_name', 'Guest')
        
        print(f"🚪 [Socket.IO] join-meeting received:")
        print(f"   Meeting Code: {meeting_code}")
        print(f"   Peer ID: {peer_id}")
        print(f"   User ID: {user_id}")
        print(f"   Display Name: {display_name}")
        print(f"   Socket ID: {request.sid}")

        if not meeting_code or not peer_id:
            print(f"   ❌ Missing required fields: meeting_code={meeting_code}, peer_id={peer_id}")
            emit('error', {'message': 'Missing meeting_code or peer_id'})
            return

        meetings = db.get_collection('meetings')
        meeting_participants = db.get_collection('meeting_participants')

        # Validate meeting exists
        meeting = meetings.find_one({"meeting_code": meeting_code})
        if not meeting:
            print(f"   ❌ Meeting not found: {meeting_code}")
            emit('error', {'message': 'Meeting not found'})
            return
        
        print(f"   ✅ Meeting found: {meeting.get('title')}")

        # Create participant record
        participant_doc = {
            "meeting_id": meeting['_id'],
            "user_id": ObjectId(user_id) if user_id else None,
            "guest_name": display_name if not user_id else None,
            "peer_id": peer_id,
            "joined_at": datetime.utcnow(),
            "left_at": None,
            "duration_seconds": None,
            "is_host": (str(meeting['host_user_id']) == str(user_id)) if user_id else False,
            "is_moderator": False,
            "camera_enabled": True,
            "microphone_enabled": True,
            "screen_sharing_enabled": False
        }

        meeting_participants.insert_one(participant_doc)
        print(f"   ✅ Participant record created")

        # Join Socket.IO room
        join_room(meeting_code)
        print(f"   ✅ Joined Socket.IO room: {meeting_code}")

        # Store peer info
        if meeting_code not in active_peers:
            active_peers[meeting_code] = {}
        active_peers[meeting_code][peer_id] = {
            'user_id': user_id,
            'socket_id': request.sid,
            'display_name': display_name
        }
        print(f"   ✅ Stored peer info. Total in room: {len(active_peers[meeting_code])}")

        # Get existing participants BEFORE adding current user
        existing_peers = [
            {'peer_id': pid, 'user_id': info['user_id'], 'display_name': info['display_name']}
            for pid, info in active_peers[meeting_code].items()
            if pid != peer_id
        ]
        
        # Send list of existing participants to new user
        print(f"   → Sending {len(existing_peers)} existing participants to {display_name}")
        if existing_peers:
            print(f"   → Existing peers: {[p['display_name'] for p in existing_peers]}")
        emit('existing-participants', {'participants': existing_peers})

        # Notify existing participants about new user
        print(f"   → Broadcasting 'user-joined' to room {meeting_code} (excluding {request.sid})")
        emit('user-joined', {
            'peer_id': peer_id,
            'user_id': user_id,
            'display_name': display_name
        }, room=meeting_code, skip_sid=request.sid)
        
        print(f"   ✅ Join complete for {display_name}")
        
    except Exception as e:
        print(f"❌ [Socket.IO] Error in join-meeting: {str(e)}")
        import traceback
        traceback.print_exc()
        emit('error', {'message': f'Failed to join meeting: {str(e)}'})


@socketio.on('leave-meeting')
def handle_leave_meeting(data):
    """User leaves meeting"""
    meeting_code = data.get('meeting_code')
    peer_id = data.get('peer_id')

    meeting_participants = db.get_collection('meeting_participants')

    # Update participant record
    participant = meeting_participants.find_one({
        "peer_id": peer_id,
        "left_at": None
    })

    if participant:
        joined_at = participant.get('joined_at')
        left_at = datetime.utcnow()
        duration = (left_at - joined_at).total_seconds() if joined_at else 0

        meeting_participants.update_one(
            {"_id": participant['_id']},
            {"$set": {
                "left_at": left_at,
                "duration_seconds": int(duration)
            }}
        )

    # Remove from active_peers
    if meeting_code in active_peers and peer_id in active_peers[meeting_code]:
        del active_peers[meeting_code][peer_id]
        if not active_peers[meeting_code]:
            del active_peers[meeting_code]

    # Leave Socket.IO room
    leave_room(meeting_code)

    # Notify others
    emit('user-left', {'peer_id': peer_id}, room=meeting_code)


@socketio.on('webrtc-offer')
def handle_webrtc_offer(data):
    """Forward WebRTC offer to specific peer"""
    target_peer_id = data.get('target_peer_id')
    offer = data.get('offer')
    sender_peer_id = data.get('sender_peer_id')
    meeting_code = data.get('meeting_code')
    
    print(f"📞 [WebRTC] Offer from {sender_peer_id} → {target_peer_id} in {meeting_code}")

    if meeting_code in active_peers and target_peer_id in active_peers[meeting_code]:
        target_sid = active_peers[meeting_code][target_peer_id]['socket_id']
        print(f"   ✅ Forwarding offer to socket {target_sid}")
        emit('webrtc-offer', {
            'offer': offer,
            'sender_peer_id': sender_peer_id
        }, room=target_sid)
    else:
        print(f"   ❌ Target peer {target_peer_id} not found in meeting {meeting_code}")


@socketio.on('webrtc-answer')
def handle_webrtc_answer(data):
    """Forward WebRTC answer"""
    target_peer_id = data.get('target_peer_id')
    answer = data.get('answer')
    sender_peer_id = data.get('sender_peer_id')
    meeting_code = data.get('meeting_code')
    
    print(f"📞 [WebRTC] Answer from {sender_peer_id} → {target_peer_id} in {meeting_code}")

    if meeting_code in active_peers and target_peer_id in active_peers[meeting_code]:
        target_sid = active_peers[meeting_code][target_peer_id]['socket_id']
        print(f"   ✅ Forwarding answer to socket {target_sid}")
        emit('webrtc-answer', {
            'answer': answer,
            'sender_peer_id': sender_peer_id
        }, room=target_sid)
    else:
        print(f"   ❌ Target peer {target_peer_id} not found in meeting {meeting_code}")


@socketio.on('webrtc-ice-candidate')
def handle_ice_candidate(data):
    """Forward ICE candidate"""
    target_peer_id = data.get('target_peer_id')
    candidate = data.get('candidate')
    sender_peer_id = data.get('sender_peer_id')
    meeting_code = data.get('meeting_code')
    
    print(f"🧊 [WebRTC] ICE candidate from {sender_peer_id} → {target_peer_id}")

    if meeting_code in active_peers and target_peer_id in active_peers[meeting_code]:
        target_sid = active_peers[meeting_code][target_peer_id]['socket_id']
        emit('webrtc-ice-candidate', {
            'candidate': candidate,
            'sender_peer_id': sender_peer_id
        }, room=target_sid)
    else:
        print(f"   ❌ Target peer {target_peer_id} not found")


@socketio.on('toggle-camera')
def handle_toggle_camera(data):
    """Notify others about camera state change"""
    meeting_code = data.get('meeting_code')
    peer_id = data.get('peer_id')
    camera_enabled = data.get('camera_enabled')

    meeting_participants = db.get_collection('meeting_participants')
    meeting_participants.update_one(
        {"peer_id": peer_id, "left_at": None},
        {"$set": {"camera_enabled": camera_enabled}}
    )

    emit('camera-toggled', {
        'peer_id': peer_id,
        'camera_enabled': camera_enabled
    }, room=meeting_code, skip_sid=request.sid)


@socketio.on('toggle-microphone')
def handle_toggle_microphone(data):
    """Notify others about microphone state change"""
    meeting_code = data.get('meeting_code')
    peer_id = data.get('peer_id')
    microphone_enabled = data.get('microphone_enabled')

    meeting_participants = db.get_collection('meeting_participants')
    meeting_participants.update_one(
        {"peer_id": peer_id, "left_at": None},
        {"$set": {"microphone_enabled": microphone_enabled}}
    )

    emit('microphone-toggled', {
        'peer_id': peer_id,
        'microphone_enabled': microphone_enabled
    }, room=meeting_code, skip_sid=request.sid)


@socketio.on('start-screen-share')
def handle_start_screen_share(data):
    """User started screen sharing"""
    meeting_code = data.get('meeting_code')
    peer_id = data.get('peer_id')

    meeting_participants = db.get_collection('meeting_participants')
    meeting_participants.update_one(
        {"peer_id": peer_id, "left_at": None},
        {"$set": {"screen_sharing_enabled": True}}
    )

    emit('screen-share-started', {
        'peer_id': peer_id
    }, room=meeting_code, skip_sid=request.sid)


@socketio.on('stop-screen-share')
def handle_stop_screen_share(data):
    """User stopped screen sharing"""
    meeting_code = data.get('meeting_code')
    peer_id = data.get('peer_id')

    meeting_participants = db.get_collection('meeting_participants')
    meeting_participants.update_one(
        {"peer_id": peer_id, "left_at": None},
        {"$set": {"screen_sharing_enabled": False}}
    )

    emit('screen-share-stopped', {
        'peer_id': peer_id
    }, room=meeting_code, skip_sid=request.sid)


@socketio.on('chat-message')
def handle_chat_message(data):
    """Send chat message to all participants"""
    meeting_code = data.get('meeting_code')
    message = data.get('message')
    peer_id = data.get('peer_id')
    sender_name = data.get('sender_name')

    meeting_participants = db.get_collection('meeting_participants')
    meeting_chat = db.get_collection('meeting_chat')

    participant = meeting_participants.find_one({"peer_id": peer_id})

    if participant:
        # Save to database
        chat_msg = {
            "meeting_id": participant['meeting_id'],
            "participant_id": participant['_id'],
            "message": message,
            "message_type": "text",
            "file_url": None,
            "sent_at": datetime.utcnow()
        }
        meeting_chat.insert_one(chat_msg)

        # Broadcast to room
        emit('chat-message', {
            'participant_id': str(participant['_id']),
            'sender_name': sender_name,
            'message': message,
            'timestamp': datetime.utcnow().isoformat()
        }, room=meeting_code)


@socketio.on('raise-hand')
def handle_raise_hand(data):
    """Participant raises hand"""
    meeting_code = data.get('meeting_code')
    peer_id = data.get('peer_id')
    display_name = data.get('display_name')

    emit('hand-raised', {
        'peer_id': peer_id,
        'display_name': display_name
    }, room=meeting_code, skip_sid=request.sid)


@socketio.on('lower-hand')
def handle_lower_hand(data):
    """Participant lowers hand"""
    meeting_code = data.get('meeting_code')
    peer_id = data.get('peer_id')

    emit('hand-lowered', {
        'peer_id': peer_id
    }, room=meeting_code, skip_sid=request.sid)


@socketio.on('reaction')
def handle_reaction(data):
    """Participant sends emoji reaction"""
    meeting_code = data.get('meeting_code')
    peer_id = data.get('peer_id')
    emoji = data.get('emoji')
    display_name = data.get('display_name')

    emit('reaction', {
        'peer_id': peer_id,
        'emoji': emoji,
        'display_name': display_name
    }, room=meeting_code, skip_sid=request.sid)


@socketio.on('end-meeting-broadcast')
def handle_end_meeting_broadcast(data):
    """Host ends meeting - notify all participants"""
    meeting_code = data.get('meeting_code')

    emit('meeting-ended', {
        'message': 'The host has ended the meeting'
    }, room=meeting_code)

    # Clean up active peers
    if meeting_code in active_peers:
        del active_peers[meeting_code]
