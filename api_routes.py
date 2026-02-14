#!/usr/bin/env python3
"""
CalSync Extra API Routes
All missing endpoints required by the Next.js frontend.
"""

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity, create_access_token
from database import db
from bson import ObjectId
from datetime import datetime, timedelta
import secrets
import bcrypt
import os

api_bp = Blueprint('api_extra', __name__)


# ─── HELPERS ──────────────────────────────────────────────────────────────────

def _oid(val):
    """Safely convert value to ObjectId."""
    if isinstance(val, ObjectId):
        return val
    try:
        return ObjectId(str(val))
    except Exception:
        return val


def _get_current_user():
    """Return formatted user dict for the JWT identity, or None."""
    user_id = get_jwt_identity()
    users = db.get_collection('users')
    user = users.find_one({"_id": _oid(user_id)})
    if not user:
        return None
    return _format_user(user)


def _format_user(u):
    """Normalise a raw MongoDB user document to the API shape."""
    created = u.get('created_at')
    last_login = u.get('last_login')
    return {
        "id": str(u['_id']),
        "email": u.get('email', ''),
        "first_name": u.get('first_name', ''),
        "last_name": u.get('last_name', ''),
        "full_name": f"{u.get('first_name', '')} {u.get('last_name', '')}".strip(),
        "role": u.get('role', 'employee'),
        "is_active": u.get('is_active', True),
        "department": u.get('department'),
        "department_id": str(u['department_id']) if u.get('department_id') else u.get('department'),
        "avatar_url": u.get('avatar_url'),
        "phone": u.get('phone'),
        "timezone": u.get('timezone'),
        "created_at": created.isoformat() if isinstance(created, datetime) else created,
        "last_login": last_login.isoformat() if isinstance(last_login, datetime) else last_login,
        "is_admin": u.get('role') in ('admin', 'super_admin'),
        "is_super_admin": u.get('role') == 'super_admin',
    }


def _format_event(event, current_user_id=None):
    """Normalise a raw MongoDB event document to the API shape."""
    creator = event.get('creator', {})
    # Resolve department name
    dept_name = None
    if event.get('department_id'):
        try:
            dept = db.get_collection('departments').find_one({"_id": _oid(event['department_id'])})
            if dept:
                dept_name = dept.get('name')
        except Exception:
            pass

    # RSVP counts + current user status
    rsvp_counts = {"attending": 0, "declined": 0, "maybe": 0}
    rsvp_status = "pending"
    try:
        rsvps_coll = db.get_collection('rsvps')
        eid = _oid(event['_id'])
        for status_key in ('attending', 'declined', 'maybe'):
            rsvp_counts[status_key] = rsvps_coll.count_documents({"event_id": eid, "status": status_key})
        if current_user_id:
            my_rsvp = rsvps_coll.find_one({"event_id": eid, "user_id": _oid(current_user_id)})
            if my_rsvp:
                rsvp_status = my_rsvp.get('status', 'pending')
    except Exception:
        pass

    start_dt = event.get('start_datetime')
    end_dt = event.get('end_datetime')

    return {
        "id": str(event['_id']),
        "title": event.get('title', ''),
        "description": event.get('description', ''),
        "start_datetime": start_dt,
        "end_datetime": end_dt,
        "start_time": start_dt,
        "end_time": end_dt,
        "timezone": event.get('timezone', 'UTC'),
        "location": event.get('location', ''),
        "category": event.get('category', 'other'),
        "is_all_day": event.get('is_all_day', False),
        "recurrence": event.get('recurrence', 'none'),
        "recurrence_end": event.get('recurrence_end'),
        "color": event.get('color'),
        "is_private": event.get('is_private', False),
        "meeting_link": event.get('meeting_link'),
        "created_by": str(event['created_by']) if event.get('created_by') else None,
        "creator_name": (
            f"{creator.get('first_name', '')} {creator.get('last_name', '')}".strip()
            if creator else None
        ),
        "creator_email": creator.get('email') if creator else None,
        "attendees": event.get('invited_users', 'all'),
        "invited_users": event.get('invited_users', 'all'),
        "department_id": event.get('department_id'),
        "department_name": dept_name,
        "meeting_id": event.get('meeting_id'),
        "event_type": event.get('event_type', 'event'),
        "approval_status": event.get('approval_status', 'approved'),
        "rejection_reason": event.get('rejection_reason'),
        "rsvp_status": rsvp_status,
        "rsvp_counts": rsvp_counts,
        "created_at": event.get('created_at'),
        "updated_at": event.get('updated_at'),
    }


def _require_admin():
    user = _get_current_user()
    if not user:
        return None, (jsonify({'error': 'User not found'}), 404)
    if user['role'] not in ('admin', 'super_admin'):
        return None, (jsonify({'error': 'Admin access required'}), 403)
    return user, None


def _require_super_admin():
    user = _get_current_user()
    if not user:
        return None, (jsonify({'error': 'User not found'}), 404)
    if user['role'] != 'super_admin':
        return None, (jsonify({'error': 'Super admin access required'}), 403)
    return user, None


# ═══════════════════════════════════════════════════════════════════════════════
#  AUTH
# ═══════════════════════════════════════════════════════════════════════════════

@api_bp.route('/auth/me', methods=['GET'])
@jwt_required()
def auth_me():
    """Get currently authenticated user (alias for /users/me wrapped in {user})."""
    user = _get_current_user()
    if not user:
        return jsonify({'error': 'User not found'}), 404
    return jsonify({'user': user}), 200


@api_bp.route('/auth/forgot-password', methods=['POST'])
def forgot_password():
    """Generate a password-reset token (email delivery is a TODO)."""
    data = request.get_json() or {}
    email = (data.get('email') or '').lower().strip()
    if not email:
        return jsonify({'error': 'Email is required'}), 400

    users = db.get_collection('users')
    user = users.find_one({"email": email})
    if user:
        token = secrets.token_urlsafe(32)
        db.get_collection('password_reset_tokens').insert_one({
            "user_id": user['_id'],
            "token": token,
            "expires_at": datetime.utcnow() + timedelta(hours=1),
            "used": False,
            "created_at": datetime.utcnow()
        })
        # TODO: wire up email service to send the token
        print(f"🔑 Password reset token for {email}: {token}")

    # Always 200 to prevent email enumeration
    return jsonify({'message': 'If an account with that email exists, a password reset link has been sent.'}), 200


@api_bp.route('/auth/reset-password', methods=['POST'])
def reset_password():
    """Reset password using a token from /auth/forgot-password."""
    data = request.get_json() or {}
    token = data.get('token')
    new_password = data.get('new_password')
    if not token or not new_password:
        return jsonify({'error': 'Token and new_password are required'}), 400

    tokens_coll = db.get_collection('password_reset_tokens')
    record = tokens_coll.find_one({"token": token, "used": False})
    if not record or record.get('expires_at', datetime.min) < datetime.utcnow():
        return jsonify({'error': 'Invalid or expired token'}), 400

    password_hash = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt())
    db.get_collection('users').update_one(
        {"_id": record['user_id']},
        {"$set": {"password_hash": password_hash, "updated_at": datetime.utcnow()}}
    )
    tokens_coll.update_one({"_id": record['_id']}, {"$set": {"used": True}})
    return jsonify({'message': 'Password has been reset successfully'}), 200


@api_bp.route('/auth/refresh-token', methods=['POST'])
@jwt_required()
def refresh_token():
    """Re-issue a fresh JWT access token."""
    new_token = create_access_token(identity=get_jwt_identity())
    return jsonify({'token': new_token}), 200


# ═══════════════════════════════════════════════════════════════════════════════
#  USERS
# ═══════════════════════════════════════════════════════════════════════════════

@api_bp.route('/users/admins', methods=['GET'])
@jwt_required()
def list_admins():
    """Return users where role is admin or super_admin."""
    user, err = _require_admin()
    if err:
        return err
    users_coll = db.get_collection('users')
    admins = list(users_coll.find({"role": {"$in": ["admin", "super_admin"]}}))
    return jsonify({'users': [_format_user(a) for a in admins]}), 200


@api_bp.route('/users/by-department/<dept_id>', methods=['GET'])
@jwt_required()
def list_users_by_department(dept_id):
    """Return users belonging to a department."""
    users_coll = db.get_collection('users')
    query = {"$or": [
        {"department": dept_id},
        {"department_id": dept_id},
    ]}
    # Also try matching by department name
    dept = db.get_collection('departments').find_one({"_id": _oid(dept_id)})
    if dept:
        query["$or"].append({"department": dept.get('name')})

    matched = list(users_coll.find(query))
    return jsonify({'users': [_format_user(u) for u in matched]}), 200


@api_bp.route('/users/profile', methods=['PUT'])
@jwt_required()
def update_own_profile():
    """Update the logged-in user's own profile."""
    user = _get_current_user()
    if not user:
        return jsonify({'error': 'User not found'}), 404
    data = request.get_json() or {}
    allowed = ['first_name', 'last_name', 'phone', 'timezone', 'department', 'department_id', 'avatar_url']
    updates = {k: v for k, v in data.items() if k in allowed and v is not None}
    if not updates:
        return jsonify({'error': 'No valid fields to update'}), 400
    updates['updated_at'] = datetime.utcnow()
    db.get_collection('users').update_one({"_id": _oid(user['id'])}, {"$set": updates})
    updated = db.get_collection('users').find_one({"_id": _oid(user['id'])})
    return jsonify({'user': _format_user(updated)}), 200


@api_bp.route('/users/profile/avatar', methods=['POST'])
@jwt_required()
def upload_avatar():
    """Upload avatar image (stores as base64 data-URI for simplicity)."""
    user = _get_current_user()
    if not user:
        return jsonify({'error': 'User not found'}), 404
    if 'avatar' not in request.files:
        return jsonify({'error': 'No avatar file provided'}), 400
    file = request.files['avatar']
    import base64
    encoded = base64.b64encode(file.read()).decode('utf-8')
    mime = file.content_type or 'image/png'
    avatar_url = f"data:{mime};base64,{encoded}"
    db.get_collection('users').update_one(
        {"_id": _oid(user['id'])},
        {"$set": {"avatar_url": avatar_url, "updated_at": datetime.utcnow()}}
    )
    return jsonify({'avatar_url': avatar_url}), 200


@api_bp.route('/users/<user_id>', methods=['GET'])
@jwt_required()
def get_user_detail(user_id):
    """Get a single user by ID."""
    u = db.get_collection('users').find_one({"_id": _oid(user_id)})
    if not u:
        return jsonify({'error': 'User not found'}), 404
    return jsonify({'user': _format_user(u)}), 200


@api_bp.route('/users/<user_id>', methods=['PUT'])
@jwt_required()
def update_user(user_id):
    """Update a user (admin or self)."""
    current = _get_current_user()
    if not current:
        return jsonify({'error': 'User not found'}), 404
    if current['id'] != user_id and current['role'] not in ('admin', 'super_admin'):
        return jsonify({'error': 'Permission denied'}), 403
    data = request.get_json() or {}
    allowed = ['first_name', 'last_name', 'email', 'phone', 'timezone', 'department', 'department_id', 'avatar_url']
    if current['role'] in ('admin', 'super_admin'):
        allowed += ['role', 'is_active']
    updates = {k: v for k, v in data.items() if k in allowed}
    if not updates:
        return jsonify({'error': 'No valid fields'}), 400
    updates['updated_at'] = datetime.utcnow()
    db.get_collection('users').update_one({"_id": _oid(user_id)}, {"$set": updates})
    u = db.get_collection('users').find_one({"_id": _oid(user_id)})
    return jsonify({'user': _format_user(u)}), 200


@api_bp.route('/users/<user_id>', methods=['DELETE'])
@jwt_required()
def delete_user(user_id):
    """Delete a user (admin only)."""
    _, err = _require_admin()
    if err:
        return err
    result = db.get_collection('users').delete_one({"_id": _oid(user_id)})
    if result.deleted_count:
        return jsonify({'message': 'User deleted successfully'}), 200
    return jsonify({'error': 'User not found'}), 404


@api_bp.route('/users/<user_id>/role', methods=['PUT'])
@jwt_required()
def change_user_role(user_id):
    """Change a user's role (admin/super_admin only)."""
    current, err = _require_admin()
    if err:
        return err
    data = request.get_json() or {}
    new_role = data.get('role')
    if new_role not in ('employee', 'admin', 'super_admin'):
        return jsonify({'error': 'Role must be employee, admin, or super_admin'}), 400
    if new_role == 'super_admin' and current['role'] != 'super_admin':
        return jsonify({'error': 'Only super_admin can grant super_admin role'}), 403
    db.get_collection('users').update_one(
        {"_id": _oid(user_id)},
        {"$set": {"role": new_role, "updated_at": datetime.utcnow()}}
    )
    u = db.get_collection('users').find_one({"_id": _oid(user_id)})
    if not u:
        return jsonify({'error': 'User not found'}), 404
    return jsonify({'user': _format_user(u), 'message': f'Role changed to {new_role}'}), 200


@api_bp.route('/users/<user_id>/activate', methods=['PUT'])
@jwt_required()
def activate_user(user_id):
    """Activate a user account."""
    _, err = _require_admin()
    if err:
        return err
    db.get_collection('users').update_one(
        {"_id": _oid(user_id)},
        {"$set": {"is_active": True, "updated_at": datetime.utcnow()}}
    )
    u = db.get_collection('users').find_one({"_id": _oid(user_id)})
    if not u:
        return jsonify({'error': 'User not found'}), 404
    return jsonify({'user': _format_user(u), 'message': 'User activated'}), 200


@api_bp.route('/users/<user_id>/deactivate', methods=['PUT'])
@jwt_required()
def deactivate_user_put(user_id):
    """Deactivate a user account."""
    _, err = _require_admin()
    if err:
        return err
    db.get_collection('users').update_one(
        {"_id": _oid(user_id)},
        {"$set": {"is_active": False, "updated_at": datetime.utcnow()}}
    )
    u = db.get_collection('users').find_one({"_id": _oid(user_id)})
    if not u:
        return jsonify({'error': 'User not found'}), 404
    return jsonify({'user': _format_user(u), 'message': 'User deactivated'}), 200


# ═══════════════════════════════════════════════════════════════════════════════
#  EVENTS — extra endpoints
# ═══════════════════════════════════════════════════════════════════════════════

def _event_pipeline(match=None, current_user_id=None):
    """Shared aggregation pipeline for events (with creator lookup)."""
    pipeline = []
    if match:
        pipeline.append({"$match": match})
    pipeline += [
        {"$lookup": {"from": "users", "localField": "created_by",
                      "foreignField": "_id", "as": "creator"}},
        {"$unwind": {"path": "$creator", "preserveNullAndEmptyArrays": True}},
        {"$sort": {"start_datetime": 1}},
    ]
    events = list(db.get_collection('events').aggregate(pipeline))
    return [_format_event(e, current_user_id) for e in events]


@api_bp.route('/events/upcoming', methods=['GET'])
@jwt_required(optional=True)
def get_upcoming_events():
    """Future approved events sorted by start_time."""
    now = datetime.utcnow().isoformat()
    user_id = None
    try:
        from flask_jwt_extended import verify_jwt_in_request
        verify_jwt_in_request(optional=True)
        user_id = get_jwt_identity()
    except Exception:
        pass
    match = {"start_datetime": {"$gte": now}, "approval_status": {"$ne": "pending"}}
    events = _event_pipeline(match, user_id)
    return jsonify({'events': events}), 200


@api_bp.route('/events/calendar', methods=['GET'])
@jwt_required(optional=True)
def get_calendar_events():
    """Events for a given month & year."""
    month = request.args.get('month', datetime.utcnow().month, type=int)
    year = request.args.get('year', datetime.utcnow().year, type=int)
    start = datetime(year, month, 1).isoformat()
    if month == 12:
        end = datetime(year + 1, 1, 1).isoformat()
    else:
        end = datetime(year, month + 1, 1).isoformat()

    user_id = None
    try:
        from flask_jwt_extended import verify_jwt_in_request
        verify_jwt_in_request(optional=True)
        user_id = get_jwt_identity()
    except Exception:
        pass

    match = {
        "start_datetime": {"$gte": start, "$lt": end},
        "approval_status": {"$ne": "pending"},
    }
    events = _event_pipeline(match, user_id)
    return jsonify({'events': events}), 200


@api_bp.route('/events/date/<date>', methods=['GET'])
@jwt_required(optional=True)
def get_events_by_date(date):
    """Events on a specific date (YYYY-MM-DD)."""
    try:
        day = datetime.strptime(date, '%Y-%m-%d')
    except ValueError:
        return jsonify({'error': 'Invalid date format. Use YYYY-MM-DD'}), 400

    start = day.isoformat()
    end = (day + timedelta(days=1)).isoformat()

    user_id = None
    try:
        from flask_jwt_extended import verify_jwt_in_request
        verify_jwt_in_request(optional=True)
        user_id = get_jwt_identity()
    except Exception:
        pass

    match = {
        "start_datetime": {"$gte": start, "$lt": end},
        "approval_status": {"$ne": "pending"},
    }
    events = _event_pipeline(match, user_id)
    return jsonify({'events': events}), 200


@api_bp.route('/events/search', methods=['GET'])
@jwt_required(optional=True)
def search_events():
    """Full-text search on event title and description."""
    q = request.args.get('q', '').strip()
    if not q:
        return jsonify({'events': []}), 200

    user_id = None
    try:
        from flask_jwt_extended import verify_jwt_in_request
        verify_jwt_in_request(optional=True)
        user_id = get_jwt_identity()
    except Exception:
        pass

    match = {
        "$or": [
            {"title": {"$regex": q, "$options": "i"}},
            {"description": {"$regex": q, "$options": "i"}},
        ],
        "approval_status": {"$ne": "pending"},
    }
    events = _event_pipeline(match, user_id)
    return jsonify({'events': events}), 200


@api_bp.route('/events/recurring', methods=['GET'])
@jwt_required(optional=True)
def get_recurring_events():
    """Events with a recurrence other than 'none'."""
    user_id = None
    try:
        from flask_jwt_extended import verify_jwt_in_request
        verify_jwt_in_request(optional=True)
        user_id = get_jwt_identity()
    except Exception:
        pass

    match = {
        "recurrence": {"$exists": True, "$ne": "none"},
        "approval_status": {"$ne": "pending"},
    }
    events = _event_pipeline(match, user_id)
    return jsonify({'events': events}), 200


@api_bp.route('/events/<event_id>/rsvp', methods=['POST'])
@jwt_required()
def rsvp_event(event_id):
    """Set RSVP status for an event."""
    user = _get_current_user()
    if not user:
        return jsonify({'error': 'User not found'}), 404
    data = request.get_json() or {}
    status = data.get('status')
    if status not in ('attending', 'declined', 'maybe'):
        return jsonify({'error': "status must be 'attending', 'declined', or 'maybe'"}), 400

    rsvps = db.get_collection('rsvps')
    eid = _oid(event_id)
    uid = _oid(user['id'])

    rsvps.update_one(
        {"event_id": eid, "user_id": uid},
        {"$set": {"status": status, "updated_at": datetime.utcnow()},
         "$setOnInsert": {"created_at": datetime.utcnow()}},
        upsert=True
    )
    # Return updated counts
    counts = {}
    for s in ('attending', 'declined', 'maybe'):
        counts[s] = rsvps.count_documents({"event_id": eid, "status": s})
    return jsonify({'rsvp_status': status, 'rsvp_counts': counts}), 200


@api_bp.route('/events/<event_id>/rsvps', methods=['GET'])
@jwt_required()
def get_event_rsvps(event_id):
    """Get all RSVPs for an event."""
    rsvps = db.get_collection('rsvps')
    eid = _oid(event_id)
    docs = list(rsvps.aggregate([
        {"$match": {"event_id": eid}},
        {"$lookup": {"from": "users", "localField": "user_id",
                      "foreignField": "_id", "as": "user"}},
        {"$unwind": {"path": "$user", "preserveNullAndEmptyArrays": True}},
    ]))
    result = []
    for d in docs:
        u = d.get('user', {})
        result.append({
            "user_id": str(d['user_id']),
            "user_name": f"{u.get('first_name', '')} {u.get('last_name', '')}".strip(),
            "email": u.get('email'),
            "status": d.get('status'),
            "updated_at": d.get('updated_at'),
        })
    return jsonify({'rsvps': result}), 200


@api_bp.route('/events/<event_id>', methods=['PUT'])
@jwt_required()
def update_event(event_id):
    """Update an existing event (creator or admin)."""
    user = _get_current_user()
    if not user:
        return jsonify({'error': 'User not found'}), 404
    events_coll = db.get_collection('events')
    event = events_coll.find_one({"_id": _oid(event_id)})
    if not event:
        return jsonify({'error': 'Event not found'}), 404
    creator_id = str(event.get('created_by', ''))
    if user['id'] != creator_id and user['role'] not in ('admin', 'super_admin'):
        return jsonify({'error': 'Permission denied'}), 403

    data = request.get_json() or {}
    allowed = [
        'title', 'description', 'start_datetime', 'end_datetime', 'start_time', 'end_time',
        'location', 'category', 'is_all_day', 'recurrence', 'recurrence_end',
        'color', 'is_private', 'meeting_link', 'invited_users', 'attendees',
        'department_id', 'timezone', 'event_type',
    ]
    updates = {}
    for k, v in data.items():
        if k in allowed:
            # Map frontend field names to backend
            if k == 'start_time':
                updates['start_datetime'] = v
            elif k == 'end_time':
                updates['end_datetime'] = v
            elif k == 'attendees':
                updates['invited_users'] = v
            else:
                updates[k] = v
    if not updates:
        return jsonify({'error': 'No valid fields'}), 400
    updates['updated_at'] = datetime.utcnow()
    events_coll.update_one({"_id": _oid(event_id)}, {"$set": updates})
    updated = events_coll.find_one({"_id": _oid(event_id)})
    return jsonify({'event': _format_event(updated, user['id'])}), 200


# ═══════════════════════════════════════════════════════════════════════════════
#  DEPARTMENTS
# ═══════════════════════════════════════════════════════════════════════════════

@api_bp.route('/departments/<dept_id>', methods=['GET'])
def get_department(dept_id):
    """Get a single department by ID."""
    dept = db.get_collection('departments').find_one({"_id": _oid(dept_id)})
    if not dept:
        return jsonify({'error': 'Department not found'}), 404

    users_coll = db.get_collection('users')
    member_count = users_coll.count_documents({
        "$or": [{"department": dept.get('name')}, {"department_id": str(dept['_id'])}]
    })
    head = None
    if dept.get('head_id'):
        h = users_coll.find_one({"_id": _oid(dept['head_id'])})
        if h:
            head = _format_user(h)

    return jsonify({
        "id": str(dept['_id']),
        "name": dept.get('name', ''),
        "description": dept.get('description', ''),
        "head_id": str(dept['head_id']) if dept.get('head_id') else None,
        "head_name": head['full_name'] if head else None,
        "member_count": member_count,
        "created_at": dept.get('created_at'),
    }), 200


@api_bp.route('/departments/<dept_id>', methods=['PUT'])
@jwt_required()
def update_department(dept_id):
    """Update department details (admin only)."""
    _, err = _require_admin()
    if err:
        return err
    data = request.get_json() or {}
    allowed = ['name', 'description', 'head_id']
    updates = {k: v for k, v in data.items() if k in allowed}
    if not updates:
        return jsonify({'error': 'No valid fields'}), 400
    updates['updated_at'] = datetime.utcnow()
    result = db.get_collection('departments').update_one({"_id": _oid(dept_id)}, {"$set": updates})
    if result.matched_count == 0:
        return jsonify({'error': 'Department not found'}), 404
    dept = db.get_collection('departments').find_one({"_id": _oid(dept_id)})
    return jsonify({
        'department': {
            "id": str(dept['_id']),
            "name": dept.get('name', ''),
            "description": dept.get('description', ''),
            "head_id": str(dept.get('head_id')) if dept.get('head_id') else None,
        }
    }), 200


@api_bp.route('/departments/<dept_id>', methods=['DELETE'])
@jwt_required()
def delete_department_oid(dept_id):
    """Delete a department (admin only) — accepts ObjectId string."""
    _, err = _require_admin()
    if err:
        return err
    result = db.get_collection('departments').delete_one({"_id": _oid(dept_id)})
    if result.deleted_count:
        return jsonify({'message': 'Department deleted successfully'}), 200
    return jsonify({'error': 'Department not found'}), 404


@api_bp.route('/departments/<dept_id>/members', methods=['GET'])
@jwt_required()
def get_department_members(dept_id):
    """List users belonging to a department."""
    dept = db.get_collection('departments').find_one({"_id": _oid(dept_id)})
    dept_name = dept.get('name') if dept else dept_id

    users_coll = db.get_collection('users')
    query = {"$or": [
        {"department": dept_name},
        {"department_id": dept_id},
    ]}
    members = list(users_coll.find(query))
    return jsonify({'members': [
        {
            "id": str(m['_id']),
            "user_id": str(m['_id']),
            "user_name": f"{m.get('first_name', '')} {m.get('last_name', '')}".strip(),
            "email": m.get('email', ''),
            "role": m.get('role', 'employee'),
        } for m in members
    ]}), 200


@api_bp.route('/departments/<dept_id>/members', methods=['POST'])
@jwt_required()
def add_department_member(dept_id):
    """Add a user to a department."""
    _, err = _require_admin()
    if err:
        return err
    data = request.get_json() or {}
    uid = data.get('user_id')
    if not uid:
        return jsonify({'error': 'user_id is required'}), 400

    dept = db.get_collection('departments').find_one({"_id": _oid(dept_id)})
    if not dept:
        return jsonify({'error': 'Department not found'}), 404

    db.get_collection('users').update_one(
        {"_id": _oid(uid)},
        {"$set": {"department": dept.get('name'), "department_id": dept_id, "updated_at": datetime.utcnow()}}
    )
    return jsonify({'message': 'User added to department'}), 200


@api_bp.route('/departments/<dept_id>/members/<user_id>', methods=['DELETE'])
@jwt_required()
def remove_department_member(dept_id, user_id):
    """Remove a user from a department."""
    _, err = _require_admin()
    if err:
        return err
    db.get_collection('users').update_one(
        {"_id": _oid(user_id)},
        {"$set": {"department": None, "department_id": None, "updated_at": datetime.utcnow()}}
    )
    return jsonify({'message': 'User removed from department'}), 200


# ═══════════════════════════════════════════════════════════════════════════════
#  NOTIFICATIONS — extras
# ═══════════════════════════════════════════════════════════════════════════════

@api_bp.route('/notifications/unread', methods=['GET'])
@jwt_required()
def get_unread_notifications():
    """Get unread notifications for the current user."""
    user = _get_current_user()
    if not user:
        return jsonify({'error': 'User not found'}), 404
    notifications = db.get_collection('notifications')
    pipeline = [
        {"$match": {"user_id": _oid(user['id']), "is_read": False}},
        {"$lookup": {"from": "events", "localField": "event_id",
                      "foreignField": "_id", "as": "event"}},
        {"$unwind": {"path": "$event", "preserveNullAndEmptyArrays": True}},
        {"$sort": {"created_at": -1}},
        {"$limit": 50},
    ]
    docs = list(notifications.aggregate(pipeline))
    result = []
    for n in docs:
        ev = n.get('event', {})
        result.append({
            'id': str(n['_id']),
            'event_id': str(n['event_id']) if n.get('event_id') else None,
            'title': n.get('title'),
            'message': n.get('message'),
            'type': n.get('notification_type'),
            'is_read': False,
            'created_at': n.get('created_at'),
            'event_title': ev.get('title'),
        })
    return jsonify({'notifications': result}), 200


@api_bp.route('/notifications/<notif_id>', methods=['DELETE'])
@jwt_required()
def delete_notification(notif_id):
    """Delete a single notification."""
    user = _get_current_user()
    if not user:
        return jsonify({'error': 'User not found'}), 404
    result = db.get_collection('notifications').delete_one(
        {"_id": _oid(notif_id), "user_id": _oid(user['id'])}
    )
    if result.deleted_count:
        return jsonify({'message': 'Notification deleted'}), 200
    return jsonify({'error': 'Notification not found'}), 404


@api_bp.route('/notifications/subscribe', methods=['POST'])
@jwt_required()
def subscribe_push():
    """Save a Web Push subscription (alias for /users/push-subscription)."""
    user = _get_current_user()
    if not user:
        return jsonify({'error': 'User not found'}), 404
    data = request.get_json() or {}
    subscription = data.get('subscription')
    if not subscription:
        return jsonify({'error': 'subscription is required'}), 400
    uid = _oid(user['id'])
    db.get_collection('users').update_one(
        {"_id": uid}, {"$set": {"push_subscription": subscription}}
    )
    endpoint = subscription.get('endpoint', '') if isinstance(subscription, dict) else ''
    db.get_collection('user_device_tokens').update_one(
        {"user_id": uid, "endpoint": endpoint},
        {"$set": {"subscription": subscription, "updated_at": datetime.utcnow()},
         "$setOnInsert": {"created_at": datetime.utcnow()}},
        upsert=True
    )
    return jsonify({'message': 'Push subscription saved'}), 200


@api_bp.route('/notifications/unsubscribe', methods=['POST'])
@jwt_required()
def unsubscribe_push():
    """Remove push subscription for current user."""
    user = _get_current_user()
    if not user:
        return jsonify({'error': 'User not found'}), 404
    uid = _oid(user['id'])
    db.get_collection('users').update_one({"_id": uid}, {"$set": {"push_subscription": None}})
    db.get_collection('user_device_tokens').delete_many({"user_id": uid})
    return jsonify({'message': 'Push subscription removed'}), 200


@api_bp.route('/notifications/vapid-public-key', methods=['GET'])
def notifications_vapid_key():
    """Alias — return VAPID public key at /notifications/ path."""
    try:
        from push_service import get_vapid_public_key
        return jsonify({'public_key': get_vapid_public_key()}), 200
    except Exception:
        return jsonify({'public_key': ''}), 200


# ═══════════════════════════════════════════════════════════════════════════════
#  DEPARTMENT FEEDS — full CRUD + social
# ═══════════════════════════════════════════════════════════════════════════════

def _format_feed(feed, current_user_id=None):
    """Format a feed document for the API."""
    fid = feed['_id']
    likes = db.get_collection('feed_likes')
    comments = db.get_collection('feed_comments')
    likes_count = likes.count_documents({"feed_id": fid})
    comments_count = comments.count_documents({"feed_id": fid})
    is_liked = False
    if current_user_id:
        is_liked = likes.count_documents({"feed_id": fid, "user_id": _oid(current_user_id)}) > 0

    # Resolve creator
    creator = None
    if feed.get('created_by'):
        u = db.get_collection('users').find_one({"_id": _oid(feed['created_by'])})
        if u:
            creator = _format_user(u)

    return {
        "id": str(fid),
        "title": feed.get('title', ''),
        "content": feed.get('content', ''),
        "department": feed.get('department'),
        "department_id": feed.get('department_id') or feed.get('department'),
        "created_by": str(feed['created_by']) if feed.get('created_by') else None,
        "author": creator,
        "likes_count": likes_count,
        "comments_count": comments_count,
        "is_liked": is_liked,
        "created_at": feed.get('created_at'),
        "updated_at": feed.get('updated_at'),
    }


@api_bp.route('/department-feeds/<feed_id>', methods=['GET'])
def get_feed_detail(feed_id):
    """Get a single feed post."""
    feed = db.get_collection('department_feeds').find_one({"_id": _oid(feed_id)})
    if not feed:
        return jsonify({'error': 'Feed not found'}), 404
    uid = None
    try:
        from flask_jwt_extended import verify_jwt_in_request
        verify_jwt_in_request(optional=True)
        uid = get_jwt_identity()
    except Exception:
        pass
    return jsonify({'feed': _format_feed(feed, uid)}), 200


@api_bp.route('/department-feeds/<feed_id>', methods=['PUT'])
@jwt_required()
def update_feed(feed_id):
    """Update a feed post (author or admin)."""
    user = _get_current_user()
    if not user:
        return jsonify({'error': 'User not found'}), 404
    feeds = db.get_collection('department_feeds')
    feed = feeds.find_one({"_id": _oid(feed_id)})
    if not feed:
        return jsonify({'error': 'Feed not found'}), 404
    if str(feed.get('created_by', '')) != user['id'] and user['role'] not in ('admin', 'super_admin'):
        return jsonify({'error': 'Permission denied'}), 403
    data = request.get_json() or {}
    updates = {k: v for k, v in data.items() if k in ('title', 'content')}
    if not updates:
        return jsonify({'error': 'No valid fields'}), 400
    updates['updated_at'] = datetime.utcnow()
    feeds.update_one({"_id": _oid(feed_id)}, {"$set": updates})
    updated = feeds.find_one({"_id": _oid(feed_id)})
    return jsonify({'feed': _format_feed(updated, user['id'])}), 200




@api_bp.route('/department-feeds/<feed_id>/like', methods=['POST'])
@jwt_required()
def toggle_like_feed(feed_id):
    """Toggle like on a feed post."""
    user = _get_current_user()
    if not user:
        return jsonify({'error': 'User not found'}), 404
    likes = db.get_collection('feed_likes')
    fid = _oid(feed_id)
    uid = _oid(user['id'])
    existing = likes.find_one({"feed_id": fid, "user_id": uid})
    if existing:
        likes.delete_one({"_id": existing['_id']})
        is_liked = False
    else:
        likes.insert_one({"feed_id": fid, "user_id": uid, "created_at": datetime.utcnow()})
        is_liked = True
    count = likes.count_documents({"feed_id": fid})
    return jsonify({'likes_count': count, 'is_liked': is_liked}), 200


@api_bp.route('/department-feeds/<feed_id>/comment', methods=['POST'])
@jwt_required()
def add_comment(feed_id):
    """Add a comment to a feed post."""
    user = _get_current_user()
    if not user:
        return jsonify({'error': 'User not found'}), 404
    data = request.get_json() or {}
    content = (data.get('content') or '').strip()
    if not content:
        return jsonify({'error': 'Content is required'}), 400
    comment = {
        "feed_id": _oid(feed_id),
        "user_id": _oid(user['id']),
        "content": content,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
    }
    result = db.get_collection('feed_comments').insert_one(comment)
    return jsonify({'comment': {
        "id": str(result.inserted_id),
        "feed_id": feed_id,
        "user_id": user['id'],
        "user_name": user['full_name'],
        "content": content,
        "created_at": comment['created_at'],
    }}), 201


@api_bp.route('/department-feeds/<feed_id>/comments', methods=['GET'])
def get_feed_comments(feed_id):
    """Get all comments for a feed post."""
    comments_coll = db.get_collection('feed_comments')
    docs = list(comments_coll.aggregate([
        {"$match": {"feed_id": _oid(feed_id)}},
        {"$lookup": {"from": "users", "localField": "user_id",
                      "foreignField": "_id", "as": "user"}},
        {"$unwind": {"path": "$user", "preserveNullAndEmptyArrays": True}},
        {"$sort": {"created_at": 1}},
    ]))
    result = []
    for d in docs:
        u = d.get('user', {})
        result.append({
            "id": str(d['_id']),
            "feed_id": feed_id,
            "user_id": str(d['user_id']),
            "user_name": f"{u.get('first_name', '')} {u.get('last_name', '')}".strip(),
            "avatar_url": u.get('avatar_url'),
            "content": d.get('content', ''),
            "created_at": d.get('created_at'),
        })
    return jsonify({'comments': result}), 200


@api_bp.route('/department-feeds/department/<dept_id>', methods=['GET'])
def get_feeds_by_department(dept_id):
    """Get feeds for a specific department."""
    dept = db.get_collection('departments').find_one({"_id": _oid(dept_id)})
    dept_name = dept.get('name') if dept else dept_id
    feeds_coll = db.get_collection('department_feeds')
    query = {"$or": [
        {"department": dept_name},
        {"department_id": dept_id},
        {"department": dept_id},
    ]}
    feeds = list(feeds_coll.find(query).sort('created_at', -1))
    uid = None
    try:
        from flask_jwt_extended import verify_jwt_in_request
        verify_jwt_in_request(optional=True)
        uid = get_jwt_identity()
    except Exception:
        pass
    return jsonify({'feeds': [_format_feed(f, uid) for f in feeds]}), 200


# ═══════════════════════════════════════════════════════════════════════════════
#  MEETINGS — missing endpoints
# ═══════════════════════════════════════════════════════════════════════════════

@api_bp.route('/meetings/<meeting_code>', methods=['DELETE'])
@jwt_required()
def delete_meeting(meeting_code):
    """Delete/cancel a meeting (alias for cancel)."""
    user = _get_current_user()
    if not user:
        return jsonify({'error': 'User not found'}), 404
    meetings = db.get_collection('meetings')
    meeting = meetings.find_one({"meeting_code": meeting_code})
    if not meeting:
        return jsonify({'error': 'Meeting not found'}), 404
    creator_id = str(meeting.get('created_by', ''))
    if user['id'] != creator_id and user['role'] not in ('admin', 'super_admin'):
        return jsonify({'error': 'Permission denied'}), 403
    meetings.update_one(
        {"meeting_code": meeting_code},
        {"$set": {"status": "cancelled", "updated_at": datetime.utcnow()}}
    )
    return jsonify({'message': 'Meeting cancelled'}), 200


@api_bp.route('/meetings/join/<meeting_code>', methods=['GET'])
@jwt_required()
def join_meeting_get(meeting_code):
    """Get meeting details for joining."""
    meetings = db.get_collection('meetings')
    meeting = meetings.find_one({"meeting_code": meeting_code})
    if not meeting:
        return jsonify({'error': 'Meeting not found'}), 404
    if meeting.get('status') == 'cancelled':
        return jsonify({'error': 'Meeting has been cancelled'}), 410
    meeting['_id'] = str(meeting['_id'])
    if meeting.get('created_by'):
        meeting['created_by'] = str(meeting['created_by'])
    return jsonify({'meeting': meeting}), 200


# ═══════════════════════════════════════════════════════════════════════════════
#  SUPER ADMIN — dashboard aggregate + bulk extras
# ═══════════════════════════════════════════════════════════════════════════════

@api_bp.route('/super-admin/dashboard', methods=['GET'])
@jwt_required()
def super_admin_dashboard():
    """Aggregated dashboard stats for the super admin panel."""
    user, err = _require_super_admin()
    if err:
        # Also allow regular admins
        user, err2 = _require_admin()
        if err2:
            return err
    try:
        users_coll = db.get_collection('users')
        events_coll = db.get_collection('events')
        depts_coll = db.get_collection('departments')
        now = datetime.utcnow()
        thirty_days_ago = now - timedelta(days=30)
        seven_days_ago = now - timedelta(days=7)

        total_users = users_coll.count_documents({})
        active_users = users_coll.count_documents({"is_active": True})
        total_events = events_coll.count_documents({})
        pending_events = events_coll.count_documents({"approval_status": "pending"})
        total_departments = depts_coll.count_documents({})

        employees = users_coll.count_documents({"role": "employee"})
        admins = users_coll.count_documents({"role": "admin"})
        super_admins = users_coll.count_documents({"role": "super_admin"})

        recent_signups = users_coll.count_documents({"created_at": {"$gte": seven_days_ago}})
        month_start = datetime(now.year, now.month, 1)
        events_this_month = events_coll.count_documents({"created_at": {"$gte": month_start}})

        active_7d = users_coll.count_documents({"last_login": {"$gte": seven_days_ago}})
        active_30d = users_coll.count_documents({"last_login": {"$gte": thirty_days_ago}})

        # User growth last 30 days
        user_growth = list(users_coll.aggregate([
            {"$match": {"created_at": {"$gte": thirty_days_ago}}},
            {"$group": {"_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}}, "count": {"$sum": 1}}},
            {"$sort": {"_id": 1}},
        ]))

        # Department distribution
        dept_dist = list(users_coll.aggregate([
            {"$group": {"_id": "$department", "count": {"$sum": 1}}}
        ]))

        return jsonify({
            "total_users": total_users,
            "active_users": active_users,
            "total_events": total_events,
            "pending_events": pending_events,
            "total_departments": total_departments,
            "users_by_role": {"employees": employees, "admins": admins, "super_admins": super_admins},
            "recent_signups": recent_signups,
            "events_this_month": events_this_month,
            "active_users_7d": active_7d,
            "active_users_30d": active_30d,
            "user_growth": user_growth,
            "department_distribution": dept_dist,
            "system_health": "healthy",
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@api_bp.route('/super-admin/analytics', methods=['GET'])
@jwt_required()
def super_admin_analytics():
    """Aggregate analytics — merges overview + user + event analytics."""
    user, err = _require_admin()
    if err:
        return err
    try:
        users_coll = db.get_collection('users')
        events_coll = db.get_collection('events')
        now = datetime.utcnow()
        period = request.args.get('period', '30d')
        days = int(period.replace('d', '')) if period.endswith('d') else 30
        since = now - timedelta(days=days)

        total_users = users_coll.count_documents({})
        new_users = users_coll.count_documents({"created_at": {"$gte": since}})
        total_events = events_coll.count_documents({})
        new_events = events_coll.count_documents({"created_at": {"$gte": since}})

        users_by_role = list(users_coll.aggregate([
            {"$group": {"_id": "$role", "count": {"$sum": 1}}}
        ]))
        events_by_type = list(events_coll.aggregate([
            {"$group": {"_id": "$event_type", "count": {"$sum": 1}}}
        ]))
        user_growth = list(users_coll.aggregate([
            {"$match": {"created_at": {"$gte": since}}},
            {"$group": {"_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}}, "count": {"$sum": 1}}},
            {"$sort": {"_id": 1}},
        ]))
        event_growth = list(events_coll.aggregate([
            {"$match": {"created_at": {"$gte": since}}},
            {"$group": {"_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}}, "count": {"$sum": 1}}},
            {"$sort": {"_id": 1}},
        ]))

        return jsonify({
            "period": period,
            "total_users": total_users,
            "new_users": new_users,
            "total_events": total_events,
            "new_events": new_events,
            "users_by_role": users_by_role,
            "events_by_type": events_by_type,
            "user_growth": user_growth,
            "event_growth": event_growth,
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@api_bp.route('/super-admin/settings', methods=['PUT'])
@jwt_required()
def update_all_settings():
    """Update system settings (accepts a dict of key-value pairs)."""
    user, err = _require_super_admin()
    if err:
        return err
    data = request.get_json() or {}
    settings_coll = db.get_collection('system_settings')
    uid = _oid(user['id'])
    for key, value in data.items():
        settings_coll.update_one(
            {"key": key},
            {"$set": {"value": value, "updated_by": uid, "updated_at": datetime.utcnow()},
             "$setOnInsert": {"key": key, "created_at": datetime.utcnow()}},
            upsert=True
        )
    # Return all settings
    all_settings = list(settings_coll.find())
    result = {}
    for s in all_settings:
        result[s.get('key', str(s['_id']))] = s.get('value')
    return jsonify({'settings': result}), 200


@api_bp.route('/super-admin/bulk/delete-users', methods=['POST'])
@jwt_required()
def bulk_delete_users():
    """Bulk delete users."""
    _, err = _require_super_admin()
    if err:
        return err
    data = request.get_json() or {}
    user_ids = data.get('user_ids', [])
    if not user_ids:
        return jsonify({'error': 'user_ids required'}), 400
    oids = [_oid(uid) for uid in user_ids]
    result = db.get_collection('users').delete_many({"_id": {"$in": oids}})
    return jsonify({'message': f'Deleted {result.deleted_count} users', 'deleted_count': result.deleted_count}), 200


@api_bp.route('/super-admin/bulk/activate-users', methods=['POST'])
@jwt_required()
def bulk_activate_users():
    """Bulk activate users."""
    _, err = _require_admin()
    if err:
        return err
    data = request.get_json() or {}
    user_ids = data.get('user_ids', [])
    if not user_ids:
        return jsonify({'error': 'user_ids required'}), 400
    oids = [_oid(uid) for uid in user_ids]
    result = db.get_collection('users').update_many(
        {"_id": {"$in": oids}},
        {"$set": {"is_active": True, "updated_at": datetime.utcnow()}}
    )
    return jsonify({'message': f'Activated {result.modified_count} users', 'activated_count': result.modified_count}), 200


@api_bp.route('/super-admin/bulk/deactivate-users', methods=['POST'])
@jwt_required()
def bulk_deactivate_users_extra():
    """Bulk deactivate users (alias accepting user_ids key)."""
    _, err = _require_admin()
    if err:
        return err
    data = request.get_json() or {}
    user_ids = data.get('user_ids', [])
    if not user_ids:
        return jsonify({'error': 'user_ids required'}), 400
    oids = [_oid(uid) for uid in user_ids]
    result = db.get_collection('users').update_many(
        {"_id": {"$in": oids}},
        {"$set": {"is_active": False, "updated_at": datetime.utcnow()}}
    )
    return jsonify({'message': f'Deactivated {result.modified_count} users', 'deactivated_count': result.modified_count}), 200


@api_bp.route('/super-admin/bulk/delete-events', methods=['POST'])
@jwt_required()
def bulk_delete_events():
    """Bulk delete events."""
    _, err = _require_admin()
    if err:
        return err
    data = request.get_json() or {}
    event_ids = data.get('event_ids', [])
    if not event_ids:
        return jsonify({'error': 'event_ids required'}), 400
    oids = [_oid(eid) for eid in event_ids]
    # Also clean notifications
    db.get_collection('notifications').delete_many({"event_id": {"$in": oids}})
    db.get_collection('rsvps').delete_many({"event_id": {"$in": oids}})
    result = db.get_collection('events').delete_many({"_id": {"$in": oids}})
    return jsonify({'message': f'Deleted {result.deleted_count} events', 'deleted_count': result.deleted_count}), 200
