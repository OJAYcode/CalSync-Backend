#!/usr/bin/env python3
"""
Meeting / Video Conferencing Routes for CalSync Backend
Google Meet-like functionality: video, voice, screen sharing, chat, recording
"""

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from database import db
from bson import ObjectId
from datetime import datetime, timedelta
from pymongo import DESCENDING, ASCENDING
import random
import string
import hashlib
import os

meeting_bp = Blueprint('meetings', __name__)


# ============================================================================
# HELPERS
# ============================================================================

def _create_meeting_notifications(event_id, start_datetime, reminders, invited_users=None):
    """Create reminder notifications for a meeting's linked calendar event."""
    try:
        from bson import ObjectId as _OID
        notifications_col = db.get_collection('notifications')
        events_col = db.get_collection('events')
        users_col = db.get_collection('users')

        eid = _OID(event_id) if isinstance(event_id, str) else event_id
        event = events_col.find_one({"_id": eid})
        if not event:
            return

        event_title = event.get('title', 'Meeting')

        # Resolve target users
        if invited_users and invited_users != 'all' and isinstance(invited_users, list):
            uids = []
            for uid in invited_users:
                try:
                    uids.append(_OID(uid))
                except Exception:
                    pass
            targets = list(users_col.find({"_id": {"$in": uids}, "is_active": True}, {"_id": 1}))
        else:
            targets = list(users_col.find({"is_active": True}, {"_id": 1}))

        for reminder in reminders:
            notify_at = (datetime.fromisoformat(start_datetime) - timedelta(minutes=reminder)).isoformat()
            for user in targets:
                notifications_col.insert_one({
                    "user_id": user['_id'],
                    "event_id": eid,
                    "title": f"Meeting Reminder: {event_title}",
                    "message": f"Your meeting '{event_title}' starts in {reminder} minutes.",
                    "notification_type": "event_reminder",
                    "is_read": False,
                    "is_sent": False,
                    "scheduled_for": notify_at,
                    "created_at": datetime.utcnow()
                })
        print(f"✅ Created {len(targets) * len(reminders)} meeting notifications")
    except Exception as e:
        print(f"⚠️ Error creating meeting notifications: {e}")

def generate_meeting_code():
    """Generate unique 10-character meeting code"""
    try:
        meetings = db.get_collection('meetings')
        max_attempts = 100
        for attempt in range(max_attempts):
            code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=10))
            if not meetings.find_one({"meeting_code": code}):
                print(f"✅ Generated unique meeting code: {code} (attempt {attempt + 1})")
                return code
        raise Exception(f"Failed to generate unique meeting code after {max_attempts} attempts")
    except Exception as e:
        print(f"❌ Error generating meeting code: {e}")
        raise


def serialize_meeting(meeting):
    """Convert meeting document for JSON serialization"""
    meeting['_id'] = str(meeting['_id'])
    meeting['host_user_id'] = str(meeting['host_user_id'])
    meeting.pop('password_hash', None)
    # Convert datetime fields
    for field in ['scheduled_start', 'scheduled_end', 'created_at', 'started_at', 'ended_at']:
        if meeting.get(field) and isinstance(meeting[field], datetime):
            meeting[field] = meeting[field].isoformat()
    return meeting


# ============================================================================
# MEETING CRUD
# ============================================================================

@meeting_bp.route('/meetings/create', methods=['POST'])
@jwt_required()
def create_meeting():
    """Create a new meeting
    ---
    tags:
      - Meetings
    security:
      - Bearer: []
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          required:
            - title
          properties:
            title:
              type: string
              example: "Team Standup"
            description:
              type: string
              example: "Daily team standup meeting"
            scheduled_start:
              type: string
              format: date-time
              example: "2026-02-14T09:00:00"
            scheduled_end:
              type: string
              format: date-time
              example: "2026-02-14T09:30:00"
            max_participants:
              type: integer
              example: 100
            password:
              type: string
              example: "optional-password"
            is_recurring:
              type: boolean
              example: false
            is_recording_enabled:
              type: boolean
              example: false
            waiting_room_enabled:
              type: boolean
              example: false
            create_calendar_event:
              type: boolean
              description: "If true, a calendar event is auto-created and linked"
              example: true
            invited_users:
              description: "List of user IDs to invite, or 'all'"
              example: ["607f1f77bcf86cd799439011"]
            department_id:
              type: string
              description: "Department ID this meeting is for"
              example: "507f1f77bcf86cd799439011"
    responses:
      201:
        description: Meeting created successfully
      401:
        description: Unauthorized
      500:
        description: Internal server error
    """
    try:
        user_id = get_jwt_identity()
        data = request.get_json()

        # Generate meeting code with explicit logging
        meeting_code = generate_meeting_code()
        print(f"✅ Generated meeting code: {meeting_code}")
        
        # Ensure meeting_code is not None
        if not meeting_code:
            raise ValueError("Failed to generate meeting code")

        # Hash password if provided
        password_hash = None
        if data.get('password'):
            password_hash = hashlib.sha256(data['password'].encode()).hexdigest()

        meeting = {
            "meeting_code": meeting_code,
            "title": data.get('title', 'Untitled Meeting'),
            "description": data.get('description', ''),
            "host_user_id": ObjectId(user_id),
            "department_id": data.get('department_id'),
            "scheduled_start": datetime.fromisoformat(data['scheduled_start']) if data.get('scheduled_start') else None,
            "scheduled_end": datetime.fromisoformat(data['scheduled_end']) if data.get('scheduled_end') else None,
            "status": "scheduled",
            "is_recurring": data.get('is_recurring', False),
            "recurrence_rule": data.get('recurrence_rule', {}),
            "max_participants": data.get('max_participants', 100),
            "is_recording_enabled": data.get('is_recording_enabled', False),
            "waiting_room_enabled": data.get('waiting_room_enabled', False),
            "require_password": bool(password_hash),
            "password_hash": password_hash,
            "created_at": datetime.utcnow(),
            "started_at": None,
            "ended_at": None
        }

        meetings = db.get_collection('meetings')
        result = meetings.insert_one(meeting)
        meeting_id_str = str(result.inserted_id)
        print(f"✅ Meeting inserted with ID: {meeting_id_str}, code: {meeting_code}")

        frontend_url = os.getenv('FRONTEND_URL', 'http://localhost:3000')
        join_url = f"{frontend_url}/meeting/{meeting_code}"

        calendar_event_id = None

        # ── Auto-create linked calendar event ────────────────────────
        if data.get('create_calendar_event') and data.get('scheduled_start') and data.get('scheduled_end'):
            try:
                from events import event_model
                invited = data.get('invited_users')
                ev_result = event_model.create_event(
                    title=f"📹 {data.get('title', 'Meeting')}",
                    description=f"{data.get('description', '')}\n\nJoin: {join_url}",
                    start_datetime=data['scheduled_start'],
                    end_datetime=data['scheduled_end'],
                    created_by=user_id,
                    timezone=data.get('timezone', 'UTC'),
                    invited_users=invited,
                    meeting_id=meeting_id_str,
                    location=join_url,
                    event_type='meeting'
                )
                if ev_result.get('success'):
                    calendar_event_id = ev_result['event_id']
                    # Create 30 & 15 min reminder notifications for invited users
                    _create_meeting_notifications(
                        calendar_event_id,
                        data['scheduled_start'],
                        [30, 15],
                        invited
                    )
            except Exception as e:
                print(f"⚠️ Could not create linked calendar event: {e}")

        resp = {
            'message': 'Meeting created successfully',
            'meeting_id': meeting_id_str,
            'meeting_code': meeting_code,
            'join_url': join_url
        }
        if calendar_event_id:
            resp['calendar_event_id'] = calendar_event_id
        
        print(f"✅ Returning response with meeting_code: {meeting_code}")
        return jsonify(resp), 201

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@meeting_bp.route('/meetings/<meeting_code>', methods=['GET'])
def get_meeting_details(meeting_code):
    """Get meeting details (public info only)
    ---
    tags:
      - Meetings
    parameters:
      - in: path
        name: meeting_code
        type: string
        required: true
        description: Unique meeting code
    responses:
      200:
        description: Meeting details
      404:
        description: Meeting not found
      500:
        description: Internal server error
    """
    try:
        meetings = db.get_collection('meetings')
        users = db.get_collection('users')

        meeting = meetings.find_one({"meeting_code": meeting_code})
        if not meeting:
            return jsonify({'error': 'Meeting not found'}), 404

        meeting = serialize_meeting(meeting)

        # Get host info
        try:
            host = users.find_one(
                {"_id": ObjectId(meeting['host_user_id'])},
                {"first_name": 1, "last_name": 1, "email": 1}
            )
            if host:
                meeting['host_name'] = f"{host.get('first_name', '')} {host.get('last_name', '')}".strip()
                meeting['host_email'] = host.get('email')
        except Exception:
            pass

        return jsonify(meeting), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@meeting_bp.route('/meetings/<meeting_code>/join', methods=['POST'])
def join_meeting(meeting_code):
    """Join a meeting (verify password if required)
    ---
    tags:
      - Meetings
    parameters:
      - in: path
        name: meeting_code
        type: string
        required: true
      - in: body
        name: body
        schema:
          type: object
          properties:
            user_id:
              type: string
            guest_name:
              type: string
            password:
              type: string
    responses:
      200:
        description: Authorized to join
      400:
        description: Meeting full or ended
      403:
        description: Password required or incorrect
      404:
        description: Meeting not found
    """
    try:
        print(f"\n🔐 [REST API] Join meeting request for: {meeting_code}")
        data = request.get_json() or {}
        user_id = data.get('user_id')
        guest_name = data.get('guest_name')
        password = data.get('password')
        
        print(f"   User ID: {user_id}")
        print(f"   Guest Name: {guest_name}")

        meetings = db.get_collection('meetings')
        meeting_participants = db.get_collection('meeting_participants')

        meeting = meetings.find_one({"meeting_code": meeting_code})
        if not meeting:
            return jsonify({'error': 'Meeting not found'}), 404

        if meeting.get('status') == 'ended':
            return jsonify({'error': 'Meeting has ended'}), 400

        if meeting.get('status') == 'cancelled':
            return jsonify({'error': 'Meeting has been cancelled'}), 400

        # Verify password if required
        if meeting.get('require_password'):
            if not password:
                return jsonify({'error': 'Meeting password required'}), 403
            password_hash = hashlib.sha256(password.encode()).hexdigest()
            if password_hash != meeting.get('password_hash'):
                return jsonify({'error': 'Incorrect password'}), 403

        # Check max participants
        current_participants = meeting_participants.count_documents({
            "meeting_id": meeting['_id'],
            "left_at": None
        })

        if current_participants >= meeting.get('max_participants', 100):
            return jsonify({'error': 'Meeting is full'}), 400

        # Update meeting status to ongoing if first participant
        if meeting.get('status') == 'scheduled':
            meetings.update_one(
                {"_id": meeting['_id']},
                {"$set": {"status": "ongoing", "started_at": datetime.utcnow()}}
            )

        is_host = False
        if user_id:
            is_host = str(user_id) == str(meeting['host_user_id'])

        return jsonify({
            'message': 'Authorized to join meeting',
            'meeting_id': str(meeting['_id']),
            'meeting_code': meeting_code,
            'title': meeting.get('title'),
            'host_user_id': str(meeting['host_user_id']),
            'is_host': is_host
        }), 200

    except Exception as e:
        print(f"❌ Error in join_meeting for {meeting_code}: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


@meeting_bp.route('/meetings/<meeting_code>/participants', methods=['GET'])
@jwt_required()
def get_meeting_participants(meeting_code):
    """Get current and past participants
    ---
    tags:
      - Meetings
    security:
      - Bearer: []
    parameters:
      - in: path
        name: meeting_code
        type: string
        required: true
    responses:
      200:
        description: List of participants
      401:
        description: Unauthorized
      404:
        description: Meeting not found
    """
    try:
        meetings = db.get_collection('meetings')
        meeting_participants = db.get_collection('meeting_participants')
        users = db.get_collection('users')

        meeting = meetings.find_one({"meeting_code": meeting_code})
        if not meeting:
            return jsonify({'error': 'Meeting not found'}), 404

        participants = list(meeting_participants.find({"meeting_id": meeting['_id']}))

        for participant in participants:
            participant['_id'] = str(participant['_id'])
            participant['meeting_id'] = str(participant['meeting_id'])

            if participant.get('user_id'):
                participant['user_id'] = str(participant['user_id'])
                user = users.find_one(
                    {"_id": ObjectId(participant['user_id'])},
                    {"first_name": 1, "last_name": 1, "email": 1}
                )
                if user:
                    participant['user_name'] = f"{user.get('first_name', '')} {user.get('last_name', '')}".strip()
                    participant['user_email'] = user.get('email')

            # Convert datetime fields
            for field in ['joined_at', 'left_at']:
                if participant.get(field) and isinstance(participant[field], datetime):
                    participant[field] = participant[field].isoformat()

        return jsonify({'participants': participants}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@meeting_bp.route('/meetings/<meeting_code>/end', methods=['POST'])
@jwt_required()
def end_meeting(meeting_code):
    """End meeting (host only)
    ---
    tags:
      - Meetings
    security:
      - Bearer: []
    parameters:
      - in: path
        name: meeting_code
        type: string
        required: true
    responses:
      200:
        description: Meeting ended successfully
      401:
        description: Unauthorized
      403:
        description: Only host can end meeting
      404:
        description: Meeting not found
    """
    try:
        user_id = get_jwt_identity()

        meetings = db.get_collection('meetings')
        meeting_participants = db.get_collection('meeting_participants')

        meeting = meetings.find_one({"meeting_code": meeting_code})
        if not meeting:
            return jsonify({'error': 'Meeting not found'}), 404

        if str(meeting['host_user_id']) != str(user_id):
            return jsonify({'error': 'Only host can end meeting'}), 403

        # Update meeting status
        meetings.update_one(
            {"_id": meeting['_id']},
            {"$set": {"status": "ended", "ended_at": datetime.utcnow()}}
        )

        # Update all participants who haven't left
        now = datetime.utcnow()
        meeting_participants.update_many(
            {"meeting_id": meeting['_id'], "left_at": None},
            {"$set": {"left_at": now}}
        )

        return jsonify({'message': 'Meeting ended successfully'}), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@meeting_bp.route('/meetings/<meeting_id>/update', methods=['PUT'])
@jwt_required()
def update_meeting(meeting_id):
    """Update meeting details (host only)
    ---
    tags:
      - Meetings
    security:
      - Bearer: []
    parameters:
      - in: path
        name: meeting_id
        type: string
        required: true
      - in: body
        name: body
        schema:
          type: object
          properties:
            title:
              type: string
            description:
              type: string
            scheduled_start:
              type: string
              format: date-time
            scheduled_end:
              type: string
              format: date-time
            max_participants:
              type: integer
            waiting_room_enabled:
              type: boolean
    responses:
      200:
        description: Meeting updated
      403:
        description: Only host can update
      404:
        description: Meeting not found
    """
    try:
        user_id = get_jwt_identity()
        data = request.get_json()

        meetings = db.get_collection('meetings')
        meeting = meetings.find_one({"_id": ObjectId(meeting_id)})

        if not meeting:
            return jsonify({'error': 'Meeting not found'}), 404

        if str(meeting['host_user_id']) != str(user_id):
            return jsonify({'error': 'Only host can update meeting'}), 403

        update_fields = {}
        if 'title' in data:
            update_fields['title'] = data['title']
        if 'description' in data:
            update_fields['description'] = data['description']
        if 'scheduled_start' in data:
            update_fields['scheduled_start'] = datetime.fromisoformat(data['scheduled_start'])
        if 'scheduled_end' in data:
            update_fields['scheduled_end'] = datetime.fromisoformat(data['scheduled_end'])
        if 'max_participants' in data:
            update_fields['max_participants'] = data['max_participants']
        if 'waiting_room_enabled' in data:
            update_fields['waiting_room_enabled'] = data['waiting_room_enabled']

        if update_fields:
            meetings.update_one(
                {"_id": ObjectId(meeting_id)},
                {"$set": update_fields}
            )

        return jsonify({'message': 'Meeting updated successfully'}), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@meeting_bp.route('/meetings/<meeting_code>/cancel', methods=['POST'])
@jwt_required()
def cancel_meeting(meeting_code):
    """Cancel a scheduled meeting (host only)
    ---
    tags:
      - Meetings
    security:
      - Bearer: []
    parameters:
      - in: path
        name: meeting_code
        type: string
        required: true
    responses:
      200:
        description: Meeting cancelled
      400:
        description: Cannot cancel ongoing meeting
      403:
        description: Only host can cancel
      404:
        description: Meeting not found
    """
    try:
        user_id = get_jwt_identity()

        meetings = db.get_collection('meetings')
        meeting = meetings.find_one({"meeting_code": meeting_code})

        if not meeting:
            return jsonify({'error': 'Meeting not found'}), 404

        if str(meeting['host_user_id']) != str(user_id):
            return jsonify({'error': 'Only host can cancel meeting'}), 403

        if meeting.get('status') == 'ongoing':
            return jsonify({'error': 'Cannot cancel an ongoing meeting. End it instead.'}), 400

        meetings.update_one(
            {"_id": meeting['_id']},
            {"$set": {"status": "cancelled", "ended_at": datetime.utcnow()}}
        )

        return jsonify({'message': 'Meeting cancelled successfully'}), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============================================================================
# MY MEETINGS
# ============================================================================

@meeting_bp.route('/meetings/my-meetings', methods=['GET'])
@jwt_required()
def get_user_meetings():
    """Get all meetings for current user (hosted and participated)
    ---
    tags:
      - Meetings
    security:
      - Bearer: []
    responses:
      200:
        description: User's hosted and participated meetings
      401:
        description: Unauthorized
    """
    try:
        user_id = get_jwt_identity()

        meetings = db.get_collection('meetings')
        meeting_participants = db.get_collection('meeting_participants')

        # Get meetings where user is host
        hosted = list(meetings.find(
            {"host_user_id": ObjectId(user_id)}
        ).sort('created_at', DESCENDING))

        # Get meetings where user is participant
        participated_ids = meeting_participants.distinct("meeting_id", {
            "user_id": ObjectId(user_id)
        })

        participated = list(meetings.find(
            {"_id": {"$in": participated_ids}, "host_user_id": {"$ne": ObjectId(user_id)}}
        ).sort('created_at', DESCENDING))

        hosted_serialized = [serialize_meeting(m) for m in hosted]
        participated_serialized = [serialize_meeting(m) for m in participated]

        return jsonify({
            'hosted_meetings': hosted_serialized,
            'participated_meetings': participated_serialized
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============================================================================
# RECORDING
# ============================================================================

@meeting_bp.route('/meetings/<meeting_code>/recording/start', methods=['POST'])
@jwt_required()
def start_recording(meeting_code):
    """Start recording (host/moderator only)
    ---
    tags:
      - Meetings
    security:
      - Bearer: []
    parameters:
      - in: path
        name: meeting_code
        type: string
        required: true
    responses:
      200:
        description: Recording started
      403:
        description: Only host/moderator can start recording
      404:
        description: Meeting not found
    """
    try:
        user_id = get_jwt_identity()

        meetings = db.get_collection('meetings')
        meeting_participants = db.get_collection('meeting_participants')
        meeting_recordings = db.get_collection('meeting_recordings')

        meeting = meetings.find_one({"meeting_code": meeting_code})
        if not meeting:
            return jsonify({'error': 'Meeting not found'}), 404

        # Verify host or moderator
        participant = meeting_participants.find_one({
            "meeting_id": meeting['_id'],
            "user_id": ObjectId(user_id),
            "left_at": None
        })

        is_host = str(meeting['host_user_id']) == str(user_id)
        is_moderator = participant.get('is_moderator', False) if participant else False

        if not is_host and not is_moderator:
            return jsonify({'error': 'Only host/moderator can start recording'}), 403

        recording = {
            "meeting_id": meeting['_id'],
            "recording_url": "",
            "file_size_mb": None,
            "duration_seconds": None,
            "started_at": datetime.utcnow(),
            "stopped_at": None,
            "initiated_by": ObjectId(user_id),
            "is_available": False,
            "created_at": datetime.utcnow()
        }

        result = meeting_recordings.insert_one(recording)

        return jsonify({
            'message': 'Recording started',
            'recording_id': str(result.inserted_id)
        }), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@meeting_bp.route('/meetings/<meeting_code>/recording/stop', methods=['POST'])
@jwt_required()
def stop_recording(meeting_code):
    """Stop recording
    ---
    tags:
      - Meetings
    security:
      - Bearer: []
    parameters:
      - in: path
        name: meeting_code
        type: string
        required: true
      - in: body
        name: body
        required: true
        schema:
          type: object
          required:
            - recording_id
          properties:
            recording_id:
              type: string
            recording_url:
              type: string
            file_size_mb:
              type: number
    responses:
      200:
        description: Recording stopped and saved
      404:
        description: Meeting or recording not found
    """
    try:
        user_id = get_jwt_identity()
        data = request.get_json()
        recording_id = data.get('recording_id')
        recording_url = data.get('recording_url', '')
        file_size_mb = data.get('file_size_mb')

        meetings = db.get_collection('meetings')
        meeting_recordings = db.get_collection('meeting_recordings')

        meeting = meetings.find_one({"meeting_code": meeting_code})
        if not meeting:
            return jsonify({'error': 'Meeting not found'}), 404

        recording = meeting_recordings.find_one({"_id": ObjectId(recording_id)})
        if not recording:
            return jsonify({'error': 'Recording not found'}), 404

        stopped_at = datetime.utcnow()
        duration = (stopped_at - recording['started_at']).total_seconds()

        meeting_recordings.update_one(
            {"_id": ObjectId(recording_id)},
            {"$set": {
                "recording_url": recording_url,
                "file_size_mb": file_size_mb,
                "duration_seconds": int(duration),
                "stopped_at": stopped_at,
                "is_available": bool(recording_url)
            }}
        )

        return jsonify({'message': 'Recording stopped and saved'}), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@meeting_bp.route('/meetings/<meeting_code>/recordings', methods=['GET'])
@jwt_required()
def get_meeting_recordings(meeting_code):
    """Get all recordings for a meeting
    ---
    tags:
      - Meetings
    security:
      - Bearer: []
    parameters:
      - in: path
        name: meeting_code
        type: string
        required: true
    responses:
      200:
        description: List of recordings
      404:
        description: Meeting not found
    """
    try:
        meetings = db.get_collection('meetings')
        meeting_recordings = db.get_collection('meeting_recordings')

        meeting = meetings.find_one({"meeting_code": meeting_code})
        if not meeting:
            return jsonify({'error': 'Meeting not found'}), 404

        recordings = list(meeting_recordings.find({
            "meeting_id": meeting['_id'],
            "is_available": True
        }))

        for recording in recordings:
            recording['_id'] = str(recording['_id'])
            recording['meeting_id'] = str(recording['meeting_id'])
            if recording.get('initiated_by'):
                recording['initiated_by'] = str(recording['initiated_by'])
            for field in ['started_at', 'stopped_at', 'created_at']:
                if recording.get(field) and isinstance(recording[field], datetime):
                    recording[field] = recording[field].isoformat()

        return jsonify({'recordings': recordings}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============================================================================
# CHAT
# ============================================================================

@meeting_bp.route('/meetings/<meeting_code>/chat', methods=['GET'])
@jwt_required()
def get_meeting_chat_history(meeting_code):
    """Get chat history for a meeting
    ---
    tags:
      - Meetings
    security:
      - Bearer: []
    parameters:
      - in: path
        name: meeting_code
        type: string
        required: true
    responses:
      200:
        description: Chat messages
      404:
        description: Meeting not found
    """
    try:
        meetings = db.get_collection('meetings')
        meeting_chat = db.get_collection('meeting_chat')

        meeting = meetings.find_one({"meeting_code": meeting_code})
        if not meeting:
            return jsonify({'error': 'Meeting not found'}), 404

        messages = list(meeting_chat.find(
            {"meeting_id": meeting['_id']}
        ).sort('sent_at', ASCENDING))

        for message in messages:
            message['_id'] = str(message['_id'])
            message['meeting_id'] = str(message['meeting_id'])
            if message.get('participant_id'):
                message['participant_id'] = str(message['participant_id'])
            if message.get('sent_at') and isinstance(message['sent_at'], datetime):
                message['sent_at'] = message['sent_at'].isoformat()

        return jsonify({'messages': messages}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============================================================================
# POLLS
# ============================================================================

@meeting_bp.route('/meetings/<meeting_code>/poll/create', methods=['POST'])
@jwt_required()
def create_poll(meeting_code):
    """Create live poll in meeting (host only)
    ---
    tags:
      - Meetings
    security:
      - Bearer: []
    parameters:
      - in: path
        name: meeting_code
        type: string
        required: true
      - in: body
        name: body
        required: true
        schema:
          type: object
          required:
            - question
            - options
          properties:
            question:
              type: string
              example: "What time works best?"
            options:
              type: array
              items:
                type: string
              example: ["9 AM", "10 AM", "11 AM"]
            duration_seconds:
              type: integer
              example: 60
    responses:
      201:
        description: Poll created
      403:
        description: Only host can create polls
      404:
        description: Meeting not found
    """
    try:
        user_id = get_jwt_identity()
        data = request.get_json()

        meetings = db.get_collection('meetings')
        meeting = meetings.find_one({"meeting_code": meeting_code})
        if not meeting:
            return jsonify({'error': 'Meeting not found'}), 404

        # Only host can create poll
        if str(meeting['host_user_id']) != str(user_id):
            return jsonify({'error': 'Only host can create polls'}), 403

        meeting_polls = db.get_collection('meeting_polls')

        poll = {
            "meeting_id": meeting['_id'],
            "question": data.get('question'),
            "options": [{"text": opt, "votes": 0, "voters": []} for opt in data.get('options', [])],
            "duration_seconds": data.get('duration_seconds', 60),
            "is_active": True,
            "created_by": ObjectId(user_id),
            "created_at": datetime.utcnow()
        }

        result = meeting_polls.insert_one(poll)

        return jsonify({
            'message': 'Poll created',
            'poll_id': str(result.inserted_id)
        }), 201

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@meeting_bp.route('/meetings/<meeting_code>/poll/<poll_id>/vote', methods=['POST'])
@jwt_required()
def vote_on_poll(meeting_code, poll_id):
    """Vote on a poll
    ---
    tags:
      - Meetings
    security:
      - Bearer: []
    parameters:
      - in: path
        name: meeting_code
        type: string
        required: true
      - in: path
        name: poll_id
        type: string
        required: true
      - in: body
        name: body
        required: true
        schema:
          type: object
          required:
            - option_index
          properties:
            option_index:
              type: integer
              example: 0
    responses:
      200:
        description: Vote recorded
      400:
        description: Already voted or poll inactive
      404:
        description: Poll not found
    """
    try:
        user_id = get_jwt_identity()
        data = request.get_json()
        option_index = data.get('option_index')

        meeting_polls = db.get_collection('meeting_polls')
        poll = meeting_polls.find_one({"_id": ObjectId(poll_id)})

        if not poll:
            return jsonify({'error': 'Poll not found'}), 404

        if not poll.get('is_active'):
            return jsonify({'error': 'Poll is no longer active'}), 400

        # Check if user already voted
        for opt in poll.get('options', []):
            if user_id in [str(v) for v in opt.get('voters', [])]:
                return jsonify({'error': 'You already voted'}), 400

        # Add vote
        meeting_polls.update_one(
            {"_id": ObjectId(poll_id)},
            {
                "$inc": {f"options.{option_index}.votes": 1},
                "$push": {f"options.{option_index}.voters": ObjectId(user_id)}
            }
        )

        return jsonify({'message': 'Vote recorded'}), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@meeting_bp.route('/meetings/<meeting_code>/polls', methods=['GET'])
@jwt_required()
def get_meeting_polls(meeting_code):
    """Get all polls for a meeting
    ---
    tags:
      - Meetings
    security:
      - Bearer: []
    parameters:
      - in: path
        name: meeting_code
        type: string
        required: true
    responses:
      200:
        description: List of polls
      404:
        description: Meeting not found
    """
    try:
        meetings = db.get_collection('meetings')
        meeting = meetings.find_one({"meeting_code": meeting_code})
        if not meeting:
            return jsonify({'error': 'Meeting not found'}), 404

        meeting_polls = db.get_collection('meeting_polls')
        polls = list(meeting_polls.find({"meeting_id": meeting['_id']}).sort('created_at', DESCENDING))

        for poll in polls:
            poll['_id'] = str(poll['_id'])
            poll['meeting_id'] = str(poll['meeting_id'])
            if poll.get('created_by'):
                poll['created_by'] = str(poll['created_by'])
            # Convert voters ObjectIds
            for opt in poll.get('options', []):
                opt['voters'] = [str(v) for v in opt.get('voters', [])]
            if poll.get('created_at') and isinstance(poll['created_at'], datetime):
                poll['created_at'] = poll['created_at'].isoformat()

        return jsonify({'polls': polls}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============================================================================
# BREAKOUT ROOMS
# ============================================================================

@meeting_bp.route('/meetings/<meeting_code>/breakout-rooms/create', methods=['POST'])
@jwt_required()
def create_breakout_rooms(meeting_code):
    """Create breakout rooms (host only)
    ---
    tags:
      - Meetings
    security:
      - Bearer: []
    parameters:
      - in: path
        name: meeting_code
        type: string
        required: true
      - in: body
        name: body
        schema:
          type: object
          properties:
            room_count:
              type: integer
              example: 3
            room_names:
              type: array
              items:
                type: string
              example: ["Team A", "Team B", "Team C"]
    responses:
      201:
        description: Breakout rooms created
      403:
        description: Only host can create rooms
      404:
        description: Meeting not found
    """
    try:
        user_id = get_jwt_identity()
        data = request.get_json()

        meetings = db.get_collection('meetings')
        meeting = meetings.find_one({"meeting_code": meeting_code})
        if not meeting:
            return jsonify({'error': 'Meeting not found'}), 404

        if str(meeting['host_user_id']) != str(user_id):
            return jsonify({'error': 'Only host can create breakout rooms'}), 403

        room_count = data.get('room_count', 2)
        room_names = data.get('room_names', [f"Room {i+1}" for i in range(room_count)])

        breakout_rooms = db.get_collection('breakout_rooms')

        rooms = []
        for i in range(room_count):
            room_code = generate_meeting_code()
            room = {
                "parent_meeting_id": meeting['_id'],
                "room_code": room_code,
                "room_name": room_names[i] if i < len(room_names) else f"Room {i+1}",
                "participants": [],
                "is_active": True,
                "created_at": datetime.utcnow()
            }
            result = breakout_rooms.insert_one(room)
            rooms.append({
                'room_id': str(result.inserted_id),
                'room_code': room_code,
                'room_name': room['room_name']
            })

        return jsonify({
            'message': f'{room_count} breakout rooms created',
            'rooms': rooms
        }), 201

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@meeting_bp.route('/meetings/<meeting_code>/breakout-rooms/assign', methods=['POST'])
@jwt_required()
def assign_breakout_rooms(meeting_code):
    """Assign participants to breakout rooms (host only)
    ---
    tags:
      - Meetings
    security:
      - Bearer: []
    parameters:
      - in: path
        name: meeting_code
        type: string
        required: true
      - in: body
        name: body
        required: true
        schema:
          type: object
          properties:
            assignments:
              type: object
              description: "Map of room_id to array of peer_ids"
              example: {"room_id_1": ["peer1", "peer2"]}
    responses:
      200:
        description: Participants assigned
      403:
        description: Only host can assign
      404:
        description: Meeting not found
    """
    try:
        user_id = get_jwt_identity()
        data = request.get_json()

        meetings = db.get_collection('meetings')
        meeting = meetings.find_one({"meeting_code": meeting_code})
        if not meeting:
            return jsonify({'error': 'Meeting not found'}), 404

        if str(meeting['host_user_id']) != str(user_id):
            return jsonify({'error': 'Only host can assign breakout rooms'}), 403

        breakout_rooms = db.get_collection('breakout_rooms')
        assignments = data.get('assignments', {})  # { room_id: [peer_id1, peer_id2] }

        for room_id, peer_ids in assignments.items():
            breakout_rooms.update_one(
                {"_id": ObjectId(room_id)},
                {"$set": {"participants": peer_ids}}
            )

        return jsonify({'message': 'Participants assigned to breakout rooms'}), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@meeting_bp.route('/meetings/<meeting_code>/breakout-rooms', methods=['GET'])
@jwt_required()
def get_breakout_rooms(meeting_code):
    """Get breakout rooms for a meeting
    ---
    tags:
      - Meetings
    security:
      - Bearer: []
    parameters:
      - in: path
        name: meeting_code
        type: string
        required: true
    responses:
      200:
        description: List of breakout rooms
      404:
        description: Meeting not found
    """
    try:
        meetings = db.get_collection('meetings')
        meeting = meetings.find_one({"meeting_code": meeting_code})
        if not meeting:
            return jsonify({'error': 'Meeting not found'}), 404

        breakout_rooms = db.get_collection('breakout_rooms')
        rooms = list(breakout_rooms.find({"parent_meeting_id": meeting['_id']}))

        for room in rooms:
            room['_id'] = str(room['_id'])
            room['parent_meeting_id'] = str(room['parent_meeting_id'])
            if room.get('created_at') and isinstance(room['created_at'], datetime):
                room['created_at'] = room['created_at'].isoformat()

        return jsonify({'rooms': rooms}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============================================================================
# WEBRTC CONFIG
# ============================================================================

@meeting_bp.route('/webrtc/config', methods=['GET'])
def get_webrtc_config():
    """Get STUN/TURN server configuration for WebRTC
    ---
    tags:
      - Meetings
    responses:
      200:
        description: ICE server configuration
    """
    return jsonify({
        'iceServers': [
            {'urls': 'stun:stun.l.google.com:19302'},
            {'urls': 'stun:stun1.l.google.com:19302'},
            {'urls': 'stun:stun2.l.google.com:19302'},
            {'urls': 'stun:stun3.l.google.com:19302'},
            # Add TURN servers for production:
            # {
            #     'urls': 'turn:your-turn-server.com:3478',
            #     'username': os.getenv('TURN_USERNAME', ''),
            #     'credential': os.getenv('TURN_CREDENTIAL', '')
            # }
        ]
    }), 200


# ============================================================================
# REACTIONS
# ============================================================================

@meeting_bp.route('/meetings/<meeting_code>/reaction', methods=['POST'])
def send_reaction(meeting_code):
    """Send emoji reaction in meeting
    ---
    tags:
      - Meetings
    parameters:
      - in: path
        name: meeting_code
        type: string
        required: true
      - in: body
        name: body
        required: true
        schema:
          type: object
          required:
            - emoji
          properties:
            emoji:
              type: string
              example: "👍"
            participant_id:
              type: string
    responses:
      200:
        description: Reaction sent
      400:
        description: Emoji required
    """
    try:
        data = request.get_json()
        emoji = data.get('emoji')
        participant_id = data.get('participant_id')

        if not emoji:
            return jsonify({'error': 'Emoji is required'}), 400

        return jsonify({
            'message': 'Reaction sent',
            'emoji': emoji,
            'participant_id': participant_id
        }), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============================================================================
# DEBUGGING ENDPOINTS
# ============================================================================

@meeting_bp.route('/meetings/<meeting_code>/debug/active-peers', methods=['GET'])
def debug_active_peers(meeting_code):
    """Debug endpoint to see active Socket.IO peers in a meeting
    ---
    tags:
      - Meetings
    parameters:
      - in: path
        name: meeting_code
        type: string
        required: true
    responses:
      200:
        description: Active peers information
    """
    try:
        # Import the active_peers from socketio_server
        from socketio_server import get_active_peers
        
        active_peers = get_active_peers()
        meeting_peers = active_peers.get(meeting_code, {})
        
        return jsonify({
            'meeting_code': meeting_code,
            'active_peer_count': len(meeting_peers),
            'peers': [
                {
                    'peer_id': peer_id,
                    'display_name': info.get('display_name'),
                    'user_id': info.get('user_id'),
                    'socket_id': info.get('socket_id')
                }
                for peer_id, info in meeting_peers.items()
            ],
            'all_meetings': list(active_peers.keys()),
            'total_meetings_with_peers': len(active_peers)
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500
