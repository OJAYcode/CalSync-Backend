#!/usr/bin/env python3
"""
CalSync Backend API
Calendar synchronization application backend
"""

import sys

# Fix Windows terminal encoding for emoji/unicode characters
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
    try:
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity
from flasgger import Swagger, swag_from
import secrets
from datetime import datetime, timedelta
import os
from dotenv import load_dotenv

# Import models and database
from database import db
from users import User
from events import Event
from notification_service import notification_service
from timezone_utils import timezone_utils
from bson import ObjectId

# Import new feature modules
try:
    from super_admin_routes import super_admin_bp
    SUPER_ADMIN_AVAILABLE = True
    print("\u2705 Super Admin routes loaded")
except ImportError as e:
    print(f"\u26a0\ufe0f Super Admin routes not available: {e}")
    SUPER_ADMIN_AVAILABLE = False

try:
    from meeting_routes import meeting_bp
    MEETINGS_AVAILABLE = True
    print("\u2705 Meeting routes loaded")
except ImportError as e:
    print(f"\u26a0\ufe0f Meeting routes not available: {e}")
    MEETINGS_AVAILABLE = False

try:
    from api_routes import api_bp
    API_ROUTES_AVAILABLE = True
    print("\u2705 API extra routes loaded")
except ImportError as e:
    print(f"\u26a0\ufe0f API extra routes not available: {e}")
    API_ROUTES_AVAILABLE = False

try:
    from socketio_server import socketio
    SOCKETIO_AVAILABLE = True
    print("\u2705 Socket.IO server loaded")
except ImportError as e:
    print(f"\u26a0\ufe0f Socket.IO server not available: {e}")
    SOCKETIO_AVAILABLE = False

# Import bulletproof user system
try:
    from bulletproof_user_system import BulletproofUserSystem
    bulletproof_system = BulletproofUserSystem()
    BULLETPROOF_SYSTEM_AVAILABLE = True
    print("✅ Bulletproof user system loaded")
except ImportError:
    print("⚠️ Bulletproof user system not available")
    BULLETPROOF_SYSTEM_AVAILABLE = False

# Import automatic event cleanup system
try:
    from auto_cleanup_events import start_auto_cleanup, cleanup_expired_events
    AUTO_CLEANUP_AVAILABLE = True
    print("✅ Automatic event cleanup system loaded")
except ImportError:
    print("⚠️ Automatic event cleanup system not available")
    AUTO_CLEANUP_AVAILABLE = False

# Import password persistence system (legacy)
try:
    from password_persistence import PasswordPersistence
    password_persistence = PasswordPersistence()
    PASSWORD_PERSISTENCE_AVAILABLE = True
    print("✅ Password persistence system loaded")
except ImportError:
    print("⚠️ Password persistence system not available")
    PASSWORD_PERSISTENCE_AVAILABLE = False

# Optional imports for notifications (backend will work without these)
try:
    from push_service import send_event_reminder_notification, send_push_notification as _send_push, send_multicast_notification as _send_multicast, get_vapid_public_key
    PUSH_AVAILABLE = True
    print("✅ Web Push (VAPID) service loaded")
except ImportError as _push_err:
    print(f"⚠️ Push service not available ({_push_err}) - push notifications disabled")
    PUSH_AVAILABLE = False
    def send_event_reminder_notification(*args, **kwargs):
        print("❌ Push notification not sent - push service not configured")
        return False
    def _send_push(*args, **kwargs): return False
    def _send_multicast(*args, **kwargs): return {"success_count": 0, "failure_count": 0, "expired": []}
    def get_vapid_public_key(): return ""

try:
    from email_service import send_event_reminder_email
    EMAIL_AVAILABLE = True
except ImportError:
    print("⚠️ Email service not available - email notifications disabled")
    EMAIL_AVAILABLE = False
    def send_event_reminder_email(*args, **kwargs):
        print("❌ Email notification not sent - Email service not configured")
        return False

# Load environment variables
load_dotenv('config.env')

app = Flask(__name__)
app.url_map.strict_slashes = False

# JWT Configuration
app.config['JWT_SECRET_KEY'] = os.getenv('SECRET_KEY', 'your_super_secret_key_here_change_this_in_production')
app.config['JWT_ACCESS_TOKEN_EXPIRES'] = timedelta(days=7)  # Tokens expire in 7 days
jwt = JWTManager(app)

# JWT Error handlers
@jwt.expired_token_loader
def expired_token_callback(jwt_header, jwt_payload):
    print(f"❌ JWT token expired: {jwt_payload}")
    return jsonify({'error': 'Token has expired'}), 401

@jwt.invalid_token_loader
def invalid_token_callback(error):
    print(f"❌ Invalid JWT token: {error}")
    return jsonify({'error': 'Invalid token'}), 401

@jwt.unauthorized_loader
def missing_token_callback(error):
    print(f"❌ Missing JWT token: {error}")
    return jsonify({'error': 'Missing token'}), 401

# Enable CORS for all origins (for production deployment)
CORS(app, origins="*")

# Swagger Configuration
swagger_config = {
    "headers": [],
    "specs": [
        {
            "endpoint": 'apispec',
            "route": '/apispec.json',
            "rule_filter": lambda rule: True,
            "model_filter": lambda tag: True,
        }
    ],
    "static_url_path": "/flasgger_static",
    "swagger_ui": True,
    "specs_route": "/apidocs/"
}

swagger_template = {
    "swagger": "2.0",
    "info": {
        "title": "CalSync API",
        "description": "Calendar synchronization application backend API with MongoDB",
        "version": "2.0.0",
        "contact": {
            "name": "CalSync Team",
            "email": "support@calsync.com"
        }
    },
    "host": os.getenv("RENDER_EXTERNAL_HOSTNAME", "localhost:5000"),
    "basePath": "/",
    "schemes": ["https", "http"],
    "securityDefinitions": {
        "Bearer": {
            "type": "apiKey",
            "name": "Authorization",
            "in": "header",
            "description": "JWT Authorization header using the Bearer scheme. Example: \"Authorization: Bearer {token}\""
        }
    },
    "tags": [
        {"name": "Authentication", "description": "User authentication and registration"},
        {"name": "Events", "description": "Event management operations"},
        {"name": "Departments", "description": "Department management"},
        {"name": "Department Feeds", "description": "RSS/Calendar feed management"},
        {"name": "Notifications", "description": "Notification operations"},
        {"name": "Push Notifications", "description": "Web Push subscription and testing"},
        {"name": "Health", "description": "System health and status"},
        {"name": "Super Admin", "description": "Super admin management operations"},
        {"name": "Meetings", "description": "Video conferencing and meeting management"}
    ]
}

swagger = Swagger(app, config=swagger_config, template=swagger_template)

# Register Blueprints for new features
if SUPER_ADMIN_AVAILABLE:
    app.register_blueprint(super_admin_bp)
    print("\u2705 Super Admin blueprint registered")

if MEETINGS_AVAILABLE:
    app.register_blueprint(meeting_bp)
    print("\u2705 Meetings blueprint registered")

if API_ROUTES_AVAILABLE:
    app.register_blueprint(api_bp)
    print("\u2705 API extra routes blueprint registered")

# Initialize Socket.IO with Flask app
if SOCKETIO_AVAILABLE:
    socketio.init_app(app)
    print("\u2705 Socket.IO initialized with Flask app")

# Database is automatically initialized when imported
# Create model instances with error handling
try:
    user_model = User()
    event_model = Event()
    print("✅ User and Event models initialized successfully")
except Exception as e:
    print(f"❌ Error initializing models: {e}")
    # Create fallback models
    class FallbackUser:
        def get_user_by_id(self, user_id):
            return None
        def get_all_users(self):
            return []
        def update_user(self, user_id, data):
            return {'success': False, 'error': 'Model not available'}
        def change_password(self, user_id, old_password, new_password):
            return {'success': False, 'error': 'Model not available'}
    
    class FallbackEvent:
        def delete_event(self, event_id):
            return False
    
    user_model = FallbackUser()
    event_model = FallbackEvent()
    print("⚠️ Using fallback models due to initialization error")

def create_notifications_for_event(event_id, start_datetime, reminders, invited_users=None):
    """Create notification records for invited users for each reminder time (in minutes).
    
    Args:
        invited_users: list of user-id strings, 'all', or None (treated as 'all').
    """
    try:
        notifications_collection = db.get_collection('notifications')
        events_collection = db.get_collection('events')
        
        # Convert event_id to ObjectId if it's a string
        if isinstance(event_id, str):
            try:
                event_id = ObjectId(event_id)
            except Exception:
                pass
        
        # Get event details
        event = events_collection.find_one({"_id": event_id})
        if not event:
            print(f"❌ Event {event_id} not found for notification creation")
            return
        
        event_title = event.get('title', 'Untitled Event')
        event_description = event.get('description') or "No description provided"
        
        # Resolve which users should be notified
        if invited_users and invited_users != 'all' and isinstance(invited_users, list):
            # Specific users only
            users_collection = db.get_collection('users')
            user_oids = []
            for uid in invited_users:
                try:
                    user_oids.append(ObjectId(uid))
                except Exception:
                    pass
            target_users_cursor = users_collection.find(
                {"_id": {"$in": user_oids}, "is_active": True},
                {"_id": 1, "first_name": 1, "last_name": 1, "email": 1}
            )
            target_users = [{"id": str(u['_id'])} for u in target_users_cursor]
        else:
            # All active users
            target_users = user_model.get_all_users()
        
        for reminder in reminders:
            # Calculate notification time
            notify_at = (datetime.fromisoformat(start_datetime) - timedelta(minutes=reminder)).isoformat()
            
            # Create notification for each target user
            for user in target_users:
                # Convert user id string to ObjectId if needed
                user_id = user['id']
                if isinstance(user_id, str):
                    try:
                        user_id = ObjectId(user_id)
                    except Exception:
                        pass
                
                # Create notification title and message
                title = f"Event Reminder: {event_title}"
                message = f"Your event '{event_title}' starts in {reminder} minutes. {event_description}"
                
                notification_data = {
                    "user_id": user_id,
                    "event_id": event_id,
                    "title": title,
                    "message": message,
                    "notification_type": "event_reminder",
                    "is_read": False,
                    "is_sent": False,
                    "scheduled_for": notify_at,
                    "created_at": datetime.utcnow()
                }
                
                notifications_collection.insert_one(notification_data)
        
        print(f"✅ Created {len(target_users) * len(reminders)} notifications for event {event_id}")
        
    except Exception as e:
        print(f"❌ Error creating notifications: {e}")
        import traceback
        print(f"❌ Traceback: {traceback.format_exc()}")

# MongoDB schema is handled in database.py initialization
print("✅ MongoDB schema initialized")

def send_due_notifications():
    """Send notifications for events that are due"""
    try:
        notifications_collection = db.get_collection('notifications')
        
        # Get notifications that are due to be sent
        current_time = datetime.now().isoformat()
        
        # Use aggregation to join with users
        pipeline = [
            {
                "$match": {
                    "scheduled_for": {"$lte": current_time},
                    "is_sent": False
                }
            },
            {
                "$lookup": {
                    "from": "users",
                    "localField": "user_id",
                    "foreignField": "_id",
                    "as": "user"
                }
            },
            {
                "$unwind": "$user"
            },
            {
                "$project": {
                    "_id": 1,
                    "user_id": 1,
                    "event_id": 1,
                    "title": 1,
                    "message": 1,
                    "notification_type": 1,
                    "push_subscription": {"$ifNull": ["$user.push_subscription", None]},
                    "email": "$user.email",
                    "first_name": "$user.first_name",
                    "last_name": "$user.last_name"
                }
            }
        ]
        
        due_notifications = list(notifications_collection.aggregate(pipeline))
        
        for notification in due_notifications:
            notif_id = notification['_id']
            user_id = notification['user_id']
            event_id = notification.get('event_id')
            title = notification['title']
            message = notification['message']
            notif_type = notification['notification_type']
            push_subscription = notification.get('push_subscription')
            email = notification['email']
            first_name = notification['first_name']
            last_name = notification['last_name']
            
            # Mark as sent
            notifications_collection.update_one(
                {"_id": notif_id},
                {
                    "$set": {
                        "is_sent": True,
                        "sent_at": datetime.utcnow()
                    }
                }
            )
            
            # Send Web Push notification if subscription available
            if push_subscription and PUSH_AVAILABLE:
                try:
                    _send_push(
                        subscription_info=push_subscription,
                        title=title,
                        body=message,
                        data={'event_id': str(event_id) if event_id else '', 'type': notif_type}
                    )
                    print(f"✅ Push notification sent to {first_name} {last_name}")
                except Exception as e:
                    print(f"❌ Failed to send push notification: {e}")
            
            # Send email notification if email service available
            if email and EMAIL_AVAILABLE:
                try:
                    send_event_reminder_email(email, first_name, title, message)
                    print(f"✅ Email notification sent to {email}")
                except Exception as e:
                    print(f"❌ Failed to send email notification: {e}")
        
        if due_notifications:
            print(f"✅ Processed {len(due_notifications)} notifications")
        
    except Exception as e:
        print(f"❌ Error sending due notifications: {e}")

# Start background scheduler for notifications
try:
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.interval import IntervalTrigger
    
    scheduler = BackgroundScheduler(daemon=True)
    scheduler.add_job(
        func=send_due_notifications,
        trigger=IntervalTrigger(minutes=1),  # Check every minute
        id='send_notifications',
        name='Send due notifications',
        replace_existing=True
    )
    scheduler.start()
    print("✅ Background notification scheduler started (checks every 1 min)")
except ImportError as ie:
    print(f"⚠️ APScheduler not available ({ie}) - notifications will be sent manually")
except Exception as e:
    print(f"⚠️ Failed to start notification scheduler: {e}")
    import traceback; traceback.print_exc()
    print(f"⚠️ Failed to start notification scheduler: {e}")

# Authentication Routes
@app.route('/auth/signup', methods=['POST'])
def signup():
    """
    User Registration
    ---
    tags:
      - Authentication
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          required:
            - email
            - password
            - first_name
            - last_name
          properties:
            email:
              type: string
              format: email
              example: "user@example.com"
            password:
              type: string
              format: password
              example: "SecurePassword123!"
            first_name:
              type: string
              example: "John"
            last_name:
              type: string
              example: "Doe"
            role:
              type: string
              enum: [employee, admin]
              default: employee
              example: "employee"
            department:
              type: string
              description: "Department name the user belongs to"
              example: "Engineering"
    responses:
      201:
        description: User created successfully
        schema:
          type: object
          properties:
            message:
              type: string
              example: "User created successfully"
      400:
        description: Bad request (email already exists or invalid data)
        schema:
          type: object
          properties:
            error:
              type: string
      500:
        description: Internal server error
    """
    try:
        data = request.get_json()
        result = user_model.create_user(
            email=data['email'],
            password=data['password'],
            first_name=data['first_name'],
            last_name=data['last_name'],
            role=data.get('role', 'employee'),
            department=data.get('department')
        )
        
        if result['success']:
            # Backup passwords after successful signup
            if PASSWORD_PERSISTENCE_AVAILABLE:
                try:
                    password_persistence.backup_all_passwords()
                    print("💾 Password backup updated after new user signup")
                except Exception as e:
                    print(f"⚠️ Password backup failed: {e}")
            
            return jsonify({'message': 'User created successfully'}), 201
        else:
            return jsonify({'error': result['error']}), 400
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/auth/login', methods=['POST'])
def login():
    """
    User Login
    ---
    tags:
      - Authentication
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          required:
            - email
            - password
          properties:
            email:
              type: string
              format: email
              example: "user@example.com"
            password:
              type: string
              format: password
              example: "SecurePassword123!"
    responses:
      200:
        description: Login successful
        schema:
          type: object
          properties:
            message:
              type: string
              example: "Login successful"
            token:
              type: string
              description: JWT access token
              example: "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
            user:
              type: object
              properties:
                id:
                  type: string
                email:
                  type: string
                first_name:
                  type: string
                last_name:
                  type: string
                role:
                  type: string
      401:
        description: Invalid credentials
        schema:
          type: object
          properties:
            error:
              type: string
      500:
        description: Internal server error
    """
    try:
        data = request.get_json()
        result = user_model.login_user(data['email'], data['password'])
        
        if result['success']:
            # Create JWT token - ensure user ID is a string
            user_id = str(result['user']['id'])  # Convert to string
            access_token = create_access_token(identity=user_id)
            
            return jsonify({
                'message': 'Login successful',
                'token': access_token,
                'user': result['user']
            }), 200
        else:
            return jsonify({'error': result['error']}), 401
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/auth/logout', methods=['POST'])
def logout():
    """
    User Logout
    ---
    tags:
      - Authentication
    security:
      - Bearer: []
    responses:
      200:
        description: Logged out successfully
        schema:
          type: object
          properties:
            message:
              type: string
              example: "Logged out successfully"
      500:
        description: Internal server error
    """
    try:
        # With JWT, we don't need to store sessions server-side
        # The client just needs to remove the token
        return jsonify({'message': 'Logged out successfully'}), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# Event Routes
@app.route('/events', methods=['GET'])
def get_events():
    """
    Get All Events
    ---
    tags:
      - Events
    parameters:
      - in: query
        name: timezone
        type: string
        required: false
        description: Timezone for event conversion (e.g., 'America/New_York')
        example: "America/New_York"
      - in: query
        name: department_id
        type: string
        required: false
        description: Filter events by department ID
    responses:
      200:
        description: List of all events
        schema:
          type: array
          items:
            type: object
            properties:
              id:
                type: string
              title:
                type: string
              description:
                type: string
              event_datetime:
                type: string
                format: date-time
              location:
                type: string
              created_by:
                type: string
              creator_name:
                type: string
      500:
        description: Internal server error
    """
    try:
        # Get timezone from query parameter or detect from IP
        user_timezone = request.args.get('timezone') or timezone_utils.get_user_timezone(request.remote_addr)
        print(f"🌍 Requested timezone: {user_timezone}")
        
        # Try to get user ID from JWT for filtering (optional – endpoint still works without auth)
        current_user_id = None
        try:
            from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request
            verify_jwt_in_request(optional=True)
            current_user_id = get_jwt_identity()
        except Exception:
            pass
        
        events = event_model.get_all_events(user_timezone, user_id=current_user_id)
        # Pagination support
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 50, type=int)
        total = len(events)
        start = (page - 1) * per_page
        paginated = events[start:start + per_page]
        return jsonify({'events': paginated, 'total': total, 'page': page, 'per_page': per_page}), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/events', methods=['POST'])
@jwt_required()
def create_event():
    """
    Create New Event
    ---
    tags:
      - Events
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
            - start_datetime
            - end_datetime
          properties:
            title:
              type: string
              example: "Team Meeting"
            description:
              type: string
              example: "Weekly sync meeting"
            start_datetime:
              type: string
              format: date-time
              example: "2026-02-15T10:00:00"
            end_datetime:
              type: string
              format: date-time
              example: "2026-02-15T11:00:00"
            location:
              type: string
              example: "Conference Room A"
            department_id:
              type: string
              example: "507f1f77bcf86cd799439011"
            invited_users:
              description: "List of user IDs, or the string 'all' for everyone"
              example: ["507f1f77bcf86cd799439011", "507f1f77bcf86cd799439012"]
            meeting_id:
              type: string
              description: "Optional meeting ID to link a video call to this event"
            timezone:
              type: string
              example: "America/New_York"
            reminders:
              type: array
              items:
                type: integer
              description: "Minutes before event to send reminders (default [30, 15])"
              example: [30, 15]
    responses:
      201:
        description: Event created successfully
        schema:
          type: object
          properties:
            message:
              type: string
            event_id:
              type: string
      400:
        description: Bad request (missing fields or invalid data)
      401:
        description: Unauthorized (invalid or missing token)
      404:
        description: User not found
      500:
        description: Internal server error
    """
    try:
        print("🔍 Starting event creation...")
        
        # Get user ID from JWT token
        user_id = get_jwt_identity()
        print(f"👤 User ID from JWT: {user_id}")
        
        # Convert user_id to int if it's a string (for database lookup)
        if isinstance(user_id, str):
            try:
                user_id = int(user_id)
            except ValueError:
                pass  # MongoDB ObjectId - keep as string
        user = user_model.get_user_by_id(user_id)
        print(f"🔍 User lookup result: {user}")
        
        if not user:
            print("❌ User not found")
            # Let's check what users exist in the database
            try:
                users_collection = db.get_collection('users')
                users = list(users_collection.find({}, {'_id': 1, 'email': 1, 'first_name': 1, 'last_name': 1}).limit(5))
                print(f"🔍 Available users in database: {users}")
            except Exception as db_error:
                print(f"❌ Error checking database: {db_error}")
            
            return jsonify({'error': 'User not found'}), 404
        
        print(f"✅ User found: {user.get('email', 'Unknown')}")
        
        data = request.get_json()
        print(f"📝 Request data: {data}")
        
        if not data:
            print("❌ No request data")
            return jsonify({'error': 'No request data provided'}), 400
        
        # Validate required fields - accept start_time/end_time and attendees aliases
        if not data.get('start_datetime') and data.get('start_time'):
            data['start_datetime'] = data['start_time']
        if not data.get('end_datetime') and data.get('end_time'):
            data['end_datetime'] = data['end_time']
        if data.get('attendees') and not data.get('invited_users'):
            data['invited_users'] = data['attendees']

        required_fields = ['title', 'start_datetime', 'end_datetime']
        for field in required_fields:
            if not data.get(field):
                print(f"❌ Missing required field: {field}")
                return jsonify({'error': f'Missing required field: {field}'}), 400
        
        print("✅ All required fields present")
        
        # Get user's timezone (from request IP or default)
        user_timezone = data.get('timezone') or timezone_utils.get_user_timezone(request.remote_addr)
        print(f"🌍 User timezone: {user_timezone}")
        
        # Parse and convert datetime strings to UTC for storage
        start_datetime_utc = timezone_utils.parse_event_datetime(data['start_datetime'], user_timezone)
        end_datetime_utc = timezone_utils.parse_event_datetime(data['end_datetime'], user_timezone)
        
        print(f"🕐 Start datetime (local): {data['start_datetime']} -> UTC: {start_datetime_utc}")
        print(f"🕐 End datetime (local): {data['end_datetime']} -> UTC: {end_datetime_utc}")
        
        # Determine approval status based on user role
        user_role = user.get('role', 'employee')
        if user_role in ['admin', 'super_admin']:
            approval_status = 'approved'
        else:
            approval_status = 'pending'
        
        print(f"📋 Approval status for role '{user_role}': {approval_status}")
        
        # Create event with UTC times
        result = event_model.create_event(
            title=data['title'],
            description=data.get('description', ''),
            start_datetime=start_datetime_utc,
            end_datetime=end_datetime_utc,
            created_by=user_id,
            timezone=user_timezone,
            invited_users=data.get('invited_users'),
            department_id=data.get('department_id'),
            meeting_id=data.get('meeting_id'),
            location=data.get('location'),
            event_type=data.get('event_type', 'event'),
            approval_status=approval_status,
            category=data.get('category', 'other'),
            is_all_day=data.get('is_all_day', False),
            recurrence=data.get('recurrence', 'none'),
            recurrence_end=data.get('recurrence_end'),
            color=data.get('color'),
            is_private=data.get('is_private', False),
            meeting_link=data.get('meeting_link'),
        )
        
        print(f"📊 Event creation result: {result}")
        
        if result['success']:
            if approval_status == 'approved':
                # Only create notifications for approved events
                reminders = data.get('reminders', [30, 15])
                invited = data.get('invited_users')
                create_notifications_for_event(result['event_id'], data['start_datetime'], reminders, invited)
            
            response = dict(result)
            response['approval_status'] = approval_status
            if approval_status == 'pending':
                response['message'] = 'Event submitted for approval. An admin will review it.'
            return jsonify(response), 201
        else:
            return jsonify({'error': result['error']}), 400
            
    except Exception as e:
        print(f"❌ Error in create_event: {str(e)}")
        print(f"❌ Error type: {type(e)}")
        import traceback
        print(f"❌ Traceback: {traceback.format_exc()}")
        return jsonify({'error': str(e)}), 500

@app.route('/events/pending', methods=['GET'])
@jwt_required()
def get_pending_events():
    """
    Get Pending Events (Admin/Super Admin only)
    ---
    tags:
      - Event Approval
    security:
      - Bearer: []
    responses:
      200:
        description: List of events awaiting approval
      403:
        description: Access denied – admin role required
    """
    try:
        user_id = get_jwt_identity()
        if isinstance(user_id, str):
            try:
                user_id = int(user_id)
            except ValueError:
                pass
        user = user_model.get_user_by_id(user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404
        if user.get('role') not in ['admin', 'super_admin']:
            return jsonify({'error': 'Access denied. Only admins can view pending events'}), 403
        pending = event_model.get_pending_events()
        return jsonify(pending), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/events/my-pending', methods=['GET'])
@jwt_required()
def get_my_pending_events():
    """
    Get My Pending Events (for employees to track their submissions)
    ---
    tags:
      - Event Approval
    security:
      - Bearer: []
    responses:
      200:
        description: List of the current user's pending events
    """
    try:
        user_id = get_jwt_identity()
        if isinstance(user_id, str):
            try:
                user_id = int(user_id)
            except ValueError:
                pass
        pending = event_model.get_my_pending_events(user_id)
        return jsonify(pending), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/events/<event_id>/approve', methods=['POST'])
@jwt_required()
def approve_event(event_id):
    """
    Approve a Pending Event (Admin/Super Admin only)
    ---
    tags:
      - Event Approval
    security:
      - Bearer: []
    parameters:
      - in: path
        name: event_id
        required: true
        type: string
    responses:
      200:
        description: Event approved
      403:
        description: Access denied
      404:
        description: Event not found or already processed
    """
    try:
        user_id = get_jwt_identity()
        if isinstance(user_id, str):
            try:
                user_id = int(user_id)
            except ValueError:
                pass
        user = user_model.get_user_by_id(user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404
        if user.get('role') not in ['admin', 'super_admin']:
            return jsonify({'error': 'Access denied. Only admins can approve events'}), 403

        result = event_model.approve_event(event_id, user['id'])
        if result['success']:
            # Now create notifications for the newly approved event
            event = event_model.get_event_by_id(event_id)
            if event:
                try:
                    create_notifications_for_event(
                        event['id'],
                        event['start_datetime'],
                        [30, 15],
                        event.get('invited_users')
                    )
                except Exception as notif_err:
                    print(f"⚠️ Notification creation after approval failed: {notif_err}")
            return jsonify(result), 200
        else:
            return jsonify({'error': result['error']}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/events/<event_id>/reject', methods=['POST'])
@jwt_required()
def reject_event(event_id):
    """
    Reject a Pending Event (Admin/Super Admin only)
    ---
    tags:
      - Event Approval
    security:
      - Bearer: []
    parameters:
      - in: path
        name: event_id
        required: true
        type: string
      - in: body
        name: body
        schema:
          type: object
          properties:
            reason:
              type: string
              example: "Not aligned with department schedule"
    responses:
      200:
        description: Event rejected
      403:
        description: Access denied
      404:
        description: Event not found or already processed
    """
    try:
        user_id = get_jwt_identity()
        if isinstance(user_id, str):
            try:
                user_id = int(user_id)
            except ValueError:
                pass
        user = user_model.get_user_by_id(user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404
        if user.get('role') not in ['admin', 'super_admin']:
            return jsonify({'error': 'Access denied. Only admins can reject events'}), 403

        data = request.get_json() or {}
        reason = data.get('reason', '')
        result = event_model.reject_event(event_id, user['id'], reason)
        if result['success']:
            return jsonify(result), 200
        else:
            return jsonify({'error': result['error']}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/events/<event_id>', methods=['GET'])
def get_event(event_id):
    """Get event by ID"""
    try:
        event = event_model.get_event_by_id(event_id)
        if event:
            return jsonify(event), 200
        else:
            return jsonify({'error': 'Event not found'}), 404
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/events/stats', methods=['GET'])
def get_event_stats():
    """Get event statistics for dashboard"""
    try:
        total_events = event_model.get_events_count()
        today_events = event_model.get_today_events_count()
        return jsonify({
            'total_events': total_events,
            'today_events': today_events,
            'upcoming_events': 0,   # TODO: Implement upcoming events count
            'completed_events': 0   # TODO: Implement completed events count
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/events/<event_id>', methods=['DELETE'])
@jwt_required()
def delete_event(event_id):
    """Delete an event by ID (admin or event creator)"""
    try:
        print(f"🔍 Starting delete event for ID: {event_id}")
        
        user_id = get_jwt_identity()
        print(f"👤 User ID from JWT: {user_id}")
        
        # Convert user_id to int if it's a string (for database lookup)
        if isinstance(user_id, str):
            try:
                user_id = int(user_id)
                print(f"✅ Converted user_id to int: {user_id}")
            except ValueError:
                print(f"ℹ️ Using user_id as ObjectId string: {user_id}")
        
        user = user_model.get_user_by_id(user_id)
        if not user:
            print(f"❌ User not found for ID: {user_id}")
            return jsonify({'error': 'User not found'}), 404
        
        print(f"✅ User found: {user.get('email', 'Unknown')}, Role: {user.get('role', 'Unknown')}")
        
        # Check if user is admin or the event creator
        events_collection = db.get_collection('events')
        
        # Convert event_id to ObjectId if needed
        event_oid = event_id
        if isinstance(event_id, str):
            try:
                event_oid = ObjectId(event_id)
            except Exception:
                pass
        
        event = events_collection.find_one({"_id": event_oid}, {"created_by": 1})
        
        if not event:
            print(f"❌ Event not found for ID: {event_id}")
            return jsonify({'error': 'Event not found'}), 404
        
        event_creator_id = str(event['created_by']) if event.get('created_by') else None
        print(f"✅ Event found, created by: {event_creator_id}")
        print(f"🔍 User ID: {user['id']}, Event creator: {event_creator_id}, User role: {user.get('role')}")
        
        # Allow admin/super_admin or event creator to delete
        if user.get('role') not in ['admin', 'super_admin'] and event_creator_id != user['id']:
            print(f"❌ Access denied - User role: {user.get('role')}, Event creator: {event_creator_id}, User ID: {user['id']}")
            return jsonify({'error': 'Access denied. Only admin or event creator can delete events'}), 403
        
        print("✅ User has permission to delete event")
        
        success = event_model.delete_event(event_id)
        if success:
            print("✅ Event deleted successfully")
            return jsonify({'message': 'Event deleted successfully'}), 200
        else:
            print("❌ Failed to delete event in model")
            return jsonify({'error': 'Failed to delete event'}), 500
            
    except Exception as e:
        print(f"❌ Error in delete_event: {str(e)}")
        import traceback
        print(f"❌ Traceback: {traceback.format_exc()}")
        return jsonify({'error': 'Failed to delete event'}), 500

# User Routes
@app.route('/users/me', methods=['GET'])
@jwt_required()
def get_current_user():
    """Get current user information"""
    try:
        user_id = get_jwt_identity()
        user = user_model.get_user_by_id(user_id)
        
        if not user:
            return jsonify({'error': 'User not found'}), 404
        
        return jsonify(user), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/users/me', methods=['PUT'])
@jwt_required()
def update_current_user():
    """Update current user information"""
    try:
        user_id = get_jwt_identity()
        user = user_model.get_user_by_id(user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404
        data = request.get_json()
        # Only allow updating certain fields
        allowed_fields = ['first_name', 'last_name', 'department', 'email']
        update_data = {k: v for k, v in data.items() if k in allowed_fields}
        if not update_data:
            return jsonify({'error': 'No valid fields to update'}), 400
        result = user_model.update_user(user['id'], update_data)
        if result['success']:
            # Update session (JWT token is not session, so no direct session update here)
            # The user object returned by get_user_by_id is the current state
            return jsonify({'message': 'Profile updated successfully'}), 200
        else:
            return jsonify({'error': result['error']}), 400
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/auth/change-password', methods=['POST'])
@jwt_required()
def change_password():
    """Change user password"""
    try:
        user_id = get_jwt_identity()
        user = user_model.get_user_by_id(user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404
        data = request.get_json()
        old_password = data.get('old_password') or data.get('current_password')
        new_password = data.get('new_password')
        if not old_password or not new_password:
            return jsonify({'error': 'Old and new password required'}), 400
        result = user_model.change_password(user['id'], old_password, new_password)
        if result['success']:
            # Backup passwords after successful password change
            if PASSWORD_PERSISTENCE_AVAILABLE:
                try:
                    password_persistence.backup_all_passwords()
                    print("💾 Password backup updated after password change")
                except Exception as e:
                    print(f"⚠️ Password backup failed: {e}")
            
            return jsonify({'message': 'Password changed successfully'}), 200
        else:
            return jsonify({'error': result['error']}), 400
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/users', methods=['GET'])
@jwt_required()
def get_all_users():
    """Get all users (admin only)"""
    try:
        user_id = get_jwt_identity()
        user = user_model.get_user_by_id(user_id)
        
        if not user:
            return jsonify({'error': 'User not found'}), 404
        
        if user['role'] not in ['admin', 'super_admin']:
            return jsonify({'error': 'Admin access required'}), 403
        
        users = user_model.get_all_users()
        # Pagination and search support
        search = request.args.get('search', '').lower().strip()
        if search:
            users = [u for u in users if search in u.get('email', '').lower() or
                     search in u.get('first_name', '').lower() or
                     search in u.get('last_name', '').lower()]
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 50, type=int)
        total = len(users)
        start = (page - 1) * per_page
        paginated = users[start:start + per_page]
        return jsonify({'users': paginated, 'total': total, 'page': page, 'per_page': per_page}), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# User Management Endpoints
@app.route('/users/<user_id>/promote', methods=['POST'])
@jwt_required()
def promote_user(user_id):
    """Promote user to admin (admin only)"""
    try:
        current_user_id = get_jwt_identity()
        current_user = user_model.get_user_by_id(current_user_id)
        
        if not current_user or current_user['role'] not in ['admin', 'super_admin']:
            return jsonify({'error': 'Admin access required'}), 403
        
        # Prevent self-promotion
        if str(current_user_id) == str(user_id):
            return jsonify({'error': 'Cannot promote yourself'}), 400
        
        result = user_model.promote_user(user_id)
        if result['success']:
            return jsonify({'message': 'User promoted to admin successfully'}), 200
        else:
            return jsonify({'error': result['error']}), 400
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/users/<user_id>/demote', methods=['POST'])
@jwt_required()
def demote_user(user_id):
    """Demote admin to employee (admin only)"""
    try:
        current_user_id = get_jwt_identity()
        current_user = user_model.get_user_by_id(current_user_id)
        
        if not current_user or current_user['role'] not in ['admin', 'super_admin']:
            return jsonify({'error': 'Admin access required'}), 403
        
        # Prevent self-demotion
        if str(current_user_id) == str(user_id):
            return jsonify({'error': 'Cannot demote yourself'}), 400
        
        result = user_model.demote_user(user_id)
        if result['success']:
            return jsonify({'message': 'User demoted to employee successfully'}), 200
        else:
            return jsonify({'error': result['error']}), 400
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/users/<user_id>/deactivate', methods=['POST'])
@jwt_required()
def deactivate_user(user_id):
    """Deactivate user (admin only)"""
    try:
        current_user_id = get_jwt_identity()
        current_user = user_model.get_user_by_id(current_user_id)
        
        if not current_user or current_user['role'] not in ['admin', 'super_admin']:
            return jsonify({'error': 'Admin access required'}), 403
        
        # Prevent self-deactivation
        if str(current_user_id) == str(user_id):
            return jsonify({'error': 'Cannot deactivate yourself'}), 400
        
        result = user_model.deactivate_user(user_id)
        if result['success']:
            return jsonify({'message': 'User deactivated successfully'}), 200
        else:
            return jsonify({'error': result['error']}), 400
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/users/<user_id>/reactivate', methods=['POST'])
@jwt_required()
def reactivate_user(user_id):
    """Reactivate user (admin only)"""
    try:
        current_user_id = get_jwt_identity()
        current_user = user_model.get_user_by_id(current_user_id)
        
        if not current_user or current_user['role'] not in ['admin', 'super_admin']:
            return jsonify({'error': 'Admin access required'}), 403
        
        result = user_model.reactivate_user(user_id)
        if result['success']:
            return jsonify({'message': 'User reactivated successfully'}), 200
        else:
            return jsonify({'error': result['error']}), 400
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# Department Management Endpoints
@app.route('/departments', methods=['GET'])
def list_departments():
    """
    List All Departments
    ---
    tags:
      - Departments
    responses:
      200:
        description: List of all departments
        schema:
          type: array
          items:
            type: object
            properties:
              id:
                type: string
                example: "507f1f77bcf86cd799439011"
              name:
                type: string
                example: "Engineering"
      500:
        description: Internal server error (returns default departments)
    """
    try:
        # Return default departments if database fails
        default_departments = [
            {'id': 1, 'name': 'HR'},
            {'id': 2, 'name': 'IT'},
            {'id': 3, 'name': 'Marketing'},
            {'id': 4, 'name': 'Sales'},
            {'id': 5, 'name': 'Finance'},
            {'id': 6, 'name': 'Operations'},
            {'id': 7, 'name': 'Legal'},
            {'id': 8, 'name': 'R&D'}
        ]
        
        try:
            departments_collection = db.get_collection('departments')
            departments = list(departments_collection.find({}, {'_id': 1, 'name': 1}).sort('name', 1))
            
            # Convert ObjectId to string for JSON serialization
            formatted_departments = [
                {'id': str(dept['_id']), 'name': dept['name']} 
                for dept in departments
            ]
            
            # If we got departments from database, return them
            if formatted_departments:
                return jsonify(formatted_departments), 200
            else:
                # If no departments in database, return defaults
                return jsonify(default_departments), 200
                
        except Exception as db_error:
            print(f"❌ Database error in list_departments: {str(db_error)}")
            # Return default departments if database fails
            return jsonify(default_departments), 200
            
    except Exception as e:
        print(f"❌ Critical error in list_departments: {str(e)}")
        # Return default departments as fallback
        return jsonify([
            {'id': 1, 'name': 'HR'},
            {'id': 2, 'name': 'IT'},
            {'id': 3, 'name': 'Marketing'},
            {'id': 4, 'name': 'Sales'},
            {'id': 5, 'name': 'Finance'},
            {'id': 6, 'name': 'Operations'},
            {'id': 7, 'name': 'Legal'},
            {'id': 8, 'name': 'R&D'}
        ]), 200

@app.route('/departments', methods=['POST'])
@jwt_required()
def add_department():
    """
    Add New Department
    ---
    tags:
      - Departments
    security:
      - Bearer: []
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          required:
            - name
          properties:
            name:
              type: string
              example: "Engineering"
            description:
              type: string
              example: "Engineering department"
    responses:
      201:
        description: Department created successfully
        schema:
          type: object
          properties:
            message:
              type: string
            id:
              type: string
      400:
        description: Bad request (missing name)
      401:
        description: Unauthorized
      403:
        description: Admin access required
      500:
        description: Internal server error
    """
    user_id = get_jwt_identity()
    user = user_model.get_user_by_id(user_id)
    if not user or user.get('role') not in ['admin', 'super_admin']:
        return jsonify({'error': 'Admin access required'}), 403
    data = request.get_json()
    name = data.get('name', '').strip()
    if not name:
        return jsonify({'error': 'Department name required'}), 400
    try:
        departments_collection = db.get_collection('departments')
        result = departments_collection.insert_one({
            'name': name,
            'created_at': datetime.utcnow()
        })
        return jsonify({
            'message': 'Department added successfully',
            'id': str(result.inserted_id)
        }), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/departments/<dept_id>', methods=['DELETE'])
@jwt_required()
def delete_department(dept_id):
    """Delete a department (admin only)"""
    user_id = get_jwt_identity()
    user = user_model.get_user_by_id(user_id)
    if not user or user.get('role') not in ['admin', 'super_admin']:
        return jsonify({'error': 'Admin access required'}), 403
    try:
        departments_collection = db.get_collection('departments')
        
        # Convert dept_id to ObjectId if it's a string
        dept_oid = dept_id
        if isinstance(dept_id, (str, int)):
            try:
                dept_oid = ObjectId(str(dept_id))
            except Exception:
                return jsonify({'error': 'Invalid department ID'}), 400
        
        result = departments_collection.delete_one({"_id": dept_oid})
        
        if result.deleted_count > 0:
            return jsonify({'message': 'Department deleted successfully'}), 200
        else:
            return jsonify({'error': 'Department not found'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# Department Feed Endpoints
@app.route('/department-feeds', methods=['GET'])
def list_department_feeds():
    """List all department feeds, optionally filter by department"""
    try:
        department = request.args.get('department')
        feeds_collection = db.get_collection('department_feeds')
        
        # Build query
        query = {}
        if department:
            query['department'] = department
        
        feeds = list(feeds_collection.find(query).sort('created_at', -1))
        
        # Convert ObjectIds to strings for JSON serialization
        formatted_feeds = [
            {
                'id': str(feed['_id']),
                'title': feed.get('title'),
                'content': feed.get('content'),
                'department': feed.get('department'),
                'created_by': str(feed.get('created_by')) if feed.get('created_by') else None,
                'created_at': feed.get('created_at')
            }
            for feed in feeds
        ]
        
        return jsonify(formatted_feeds), 200
    except Exception as e:
        print(f"❌ Error in list_department_feeds: {str(e)}")
        return jsonify([]), 200  # Return empty array instead of error

@app.route('/department-feeds', methods=['POST'])
@jwt_required()
def create_department_feed():
    """Create a new department feed (admin only)"""
    user_id = get_jwt_identity()
    user = user_model.get_user_by_id(user_id)
    if not user or user['role'] not in ['admin', 'super_admin']:
        return jsonify({'error': 'Admin access required'}), 403
    data = request.get_json()
    title = data.get('title')
    content = data.get('content')
    department = data.get('department')
    if not title or not content or not department:
        return jsonify({'error': 'Title, content, and department are required'}), 400
    try:
        feeds_collection = db.get_collection('department_feeds')
        
        # Convert user['id'] to ObjectId if it's a string
        user_oid = user['id']
        if isinstance(user['id'], str):
            try:
                user_oid = ObjectId(user['id'])
            except Exception:
                pass
        
        feed_data = {
            'title': title,
            'content': content,
            'department': department,
            'created_by': user_oid,
            'created_at': datetime.utcnow()
        }
        
        result = feeds_collection.insert_one(feed_data)
        return jsonify({
            'message': 'Feed created successfully',
            'id': str(result.inserted_id)
        }), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/department-feeds/<feed_id>', methods=['DELETE'])
@jwt_required()
def delete_department_feed(feed_id):
    """Delete a department feed (admin only)"""
    user_id = get_jwt_identity()
    user = user_model.get_user_by_id(user_id)
    if not user or user['role'] not in ['admin', 'super_admin']:
        return jsonify({'error': 'Admin access required'}), 403
    try:
        feeds_collection = db.get_collection('department_feeds')
        
        # Convert feed_id to ObjectId if needed
        feed_oid = feed_id
        if isinstance(feed_id, (str, int)):
            try:
                feed_oid = ObjectId(str(feed_id))
            except Exception:
                return jsonify({'error': 'Invalid feed ID'}), 400
        
        result = feeds_collection.delete_one({"_id": feed_oid})
        
        if result.deleted_count > 0:
            return jsonify({'message': 'Feed deleted successfully'}), 200
        else:
            return jsonify({'error': 'Feed not found'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# Health check
@app.route('/health', methods=['GET'])
def health_check():
    """
    Health Check
    ---
    tags:
      - Health
    responses:
      200:
        description: Service is healthy
        schema:
          type: object
          properties:
            status:
              type: string
              example: "healthy"
            database:
              type: string
              example: "mongodb"
            database_name:
              type: string
              example: "calsync_db"
            departments_count:
              type: integer
              example: 4
            message:
              type: string
              example: "Calendar App API is running"
      500:
        description: Service is unhealthy
        schema:
          type: object
          properties:
            status:
              type: string
              example: "unhealthy"
            error:
              type: string
            message:
              type: string
    """
    try:
        # Test database connection
        departments_collection = db.get_collection('departments')
        dept_count = departments_collection.count_documents({})
        
        return jsonify({
            'status': 'healthy',
            'database': 'mongodb',
            'database_name': os.getenv('MONGODB_NAME', 'calsync_db'),
            'departments_count': dept_count,
            'socketio': 'available' if SOCKETIO_AVAILABLE else 'not available',
            'socketio_async_mode': socketio.async_mode if SOCKETIO_AVAILABLE else None,
            'message': 'Calendar App API is running'
        }), 200
    except Exception as e:
        return jsonify({
            'status': 'unhealthy',
            'database': 'mongodb',
            'database_name': os.getenv('MONGODB_NAME', 'calsync_db'),
            'socketio': 'available' if SOCKETIO_AVAILABLE else 'not available',
            'error': str(e),
            'message': 'Database connection failed'
        }), 500

# ============================================================================
# NEW NOTIFICATION SYSTEM
# ============================================================================

# MongoDB schema is already initialized in database.py
# No need for table creation functions
print("✅ MongoDB collections initialized")

@app.route('/notifications', methods=['GET'])
@jwt_required()
def get_notifications():
    """
    Get User Notifications
    ---
    tags:
      - Notifications
    security:
      - Bearer: []
    responses:
      200:
        description: List of user notifications
        schema:
          type: array
          items:
            type: object
            properties:
              id:
                type: string
              title:
                type: string
              message:
                type: string
              notification_type:
                type: string
              is_read:
                type: boolean
              is_sent:
                type: boolean
              scheduled_for:
                type: string
              created_at:
                type: string
                format: date-time
              event:
                type: object
                properties:
                  title:
                    type: string
                  event_datetime:
                    type: string
      401:
        description: Unauthorized
      404:
        description: User not found
      500:
        description: Internal server error
    """
    user_id = get_jwt_identity()
    user = user_model.get_user_by_id(user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    try:
        notifications_collection = db.get_collection('notifications')
        
        # Convert user['id'] to ObjectId if needed
        user_oid = user['id']
        if isinstance(user['id'], str):
            try:
                user_oid = ObjectId(user['id'])
            except Exception:
                pass
        
        # Aggregation  pipeline to join notifications with events
        pipeline = [
            {"$match": {"user_id": user_oid}},
            {
                "$lookup": {
                    "from": "events",
                    "localField": "event_id",
                    "foreignField": "_id",
                    "as": "event"
                }
            },
            {
                "$unwind": {
                    "path": "$event",
                    "preserveNullAndEmptyArrays": True
                }
            },
            {"$sort": {"created_at": -1}},
            {"$limit": 50}
        ]
        
        notifications = list(notifications_collection.aggregate(pipeline))
        
        formatted_notifications = []
        for notif in notifications:
            event = notif.get('event', {})
            formatted_notifications.append({
                'id': str(notif['_id']),
                'event_id': str(notif['event_id']) if notif.get('event_id') else None,
                'title': notif.get('title'),
                'message': notif.get('message'),
                'type': notif.get('notification_type'),
                'is_read': bool(notif.get('is_read', False)),
                'is_sent': bool(notif.get('is_sent', False)),
                'scheduled_for': notif.get('scheduled_for'),
                'sent_at': notif.get('sent_at'),
                'created_at': notif.get('created_at'),
                'event_title': event.get('title'),
                'event_start': event.get('start_datetime'),
                'event_end': event.get('end_datetime')
            })
        
        return jsonify({'notifications': formatted_notifications}), 200
        
    except Exception as e:
        print(f"❌ Error getting notifications: {e}")
        return jsonify({'notifications': []}), 200

@app.route('/notifications/<notif_id>/read', methods=['POST'])
@jwt_required()
def mark_notification_read(notif_id):
    """Mark a notification as read"""
    user_id = get_jwt_identity()
    user = user_model.get_user_by_id(user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    try:
        notifications_collection = db.get_collection('notifications')
        
        # Convert IDs to ObjectId if needed
        notif_oid = notif_id
        if isinstance(notif_id, (str, int)):
            try:
                notif_oid = ObjectId(str(notif_id))
            except Exception:
                pass
        
        user_oid = user['id']
        if isinstance(user['id'], str):
            try:
                user_oid = ObjectId(user['id'])
            except Exception:
                pass
        
        result = notifications_collection.update_one(
            {"_id": notif_oid, "user_id": user_oid},
            {"$set": {"is_read": True}}
        )
        
        if result.matched_count > 0:
            return jsonify({'message': 'Notification marked as read'}), 200
        else:
            return jsonify({'error': 'Notification not found'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/notifications/mark-all-read', methods=['POST'])
@jwt_required()
def mark_all_notifications_read():
    """Mark all notifications as read for the current user"""
    user_id = get_jwt_identity()
    user = user_model.get_user_by_id(user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    try:
        notifications_collection = db.get_collection('notifications')
        
        # Convert user ID to ObjectId if needed
        user_oid = user['id']
        if isinstance(user['id'], str):
            try:
                user_oid = ObjectId(user['id'])
            except Exception:
                pass
        
        result = notifications_collection.update_many(
            {"user_id": user_oid},
            {"$set": {"is_read": True}}
        )
        
        return jsonify({
            'message': 'All notifications marked as read',
            'count': result.modified_count
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/users/device-token', methods=['POST'])
@jwt_required()
def update_device_token():
    """Save Web Push subscription for the current user
    ---
    tags:
      - Push Notifications
    security:
      - Bearer: []
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          required:
            - subscription
          properties:
            subscription:
              type: object
              description: "PushSubscription JSON from browser (endpoint + keys)"
    responses:
      200:
        description: Subscription saved
      400:
        description: Missing subscription
    """
    user_id = get_jwt_identity()
    user = user_model.get_user_by_id(user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    try:
        data = request.get_json()
        if not data:
            return jsonify({'error': 'Request body is required'}), 400
        
        subscription = data.get('subscription') or data.get('device_token')
        if not subscription:
            return jsonify({'error': 'subscription is required'}), 400
        
        users_collection = db.get_collection('users')
        device_tokens_collection = db.get_collection('user_device_tokens')
        
        user_oid = user['id']
        if isinstance(user['id'], str):
            try:
                user_oid = ObjectId(user['id'])
            except Exception:
                pass
        
        # Store latest subscription on user document
        users_collection.update_one(
            {"_id": user_oid},
            {"$set": {"push_subscription": subscription}}
        )
        
        # Also track in device_tokens collection (keyed by endpoint)
        endpoint = subscription.get('endpoint', '') if isinstance(subscription, dict) else str(subscription)
        device_tokens_collection.update_one(
            {"user_id": user_oid, "endpoint": endpoint},
            {
                "$set": {"subscription": subscription, "updated_at": datetime.utcnow()},
                "$setOnInsert": {"user_id": user_oid, "created_at": datetime.utcnow()}
            },
            upsert=True
        )
        
        return jsonify({'message': 'Push subscription saved successfully'}), 200
    except Exception as e:
        print(f"❌ Error saving push subscription: {str(e)}")
        return jsonify({'error': 'Failed to save push subscription'}), 500

# ============================================================================
# PUSH NOTIFICATION ENDPOINTS (Web Push / VAPID)
# ============================================================================

@app.route('/push/vapid-public-key', methods=['GET'])
def vapid_public_key():
    """Get VAPID public key for Web Push subscription
    ---
    tags:
      - Push Notifications
    responses:
      200:
        description: VAPID public key
        schema:
          type: object
          properties:
            public_key:
              type: string
    """
    return jsonify({'public_key': get_vapid_public_key()}), 200

# ============================================================================
# NOTIFICATION ENDPOINTS
# ============================================================================

@app.route('/notifications/send-event-reminder', methods=['POST'])
@jwt_required()
def send_event_reminder():
    """Send event reminder to all users"""
    user_id = get_jwt_identity()
    user = user_model.get_user_by_id(user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404

@app.route('/users/push-subscription', methods=['POST'])
@jwt_required()
def save_push_subscription():
    """Save Web Push subscription (replacement for FCM token)
    ---
    tags:
      - Push Notifications
    security:
      - Bearer: []
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          required:
            - subscription
          properties:
            subscription:
              type: object
              description: "Browser PushSubscription JSON object"
    responses:
      200:
        description: Subscription saved
    """
    try:
        user_id = get_jwt_identity()
        data = request.get_json()
        subscription = data.get('subscription')
        
        if not subscription:
            return jsonify({'error': 'subscription is required'}), 400
        
        users_collection = db.get_collection('users')
        device_tokens_collection = db.get_collection('user_device_tokens')
        
        user_oid = user_id
        if isinstance(user_id, str):
            try:
                user_oid = ObjectId(user_id)
            except Exception:
                pass
        
        # Store latest on the user document
        users_collection.update_one(
            {"_id": user_oid},
            {"$set": {"push_subscription": subscription}}
        )
        
        # Also store in device_tokens collection
        endpoint = subscription.get('endpoint', '') if isinstance(subscription, dict) else ''
        device_tokens_collection.update_one(
            {"user_id": user_oid, "endpoint": endpoint},
            {
                "$set": {"subscription": subscription, "updated_at": datetime.utcnow()},
                "$setOnInsert": {"user_id": user_oid, "created_at": datetime.utcnow()}
            },
            upsert=True
        )
        
        print(f"✅ Push subscription saved for user {user_id}")
        return jsonify({'message': 'Push subscription saved'}), 200
        
    except Exception as e:
        print(f"❌ Error saving push subscription: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/notifications/test', methods=['POST'])
@jwt_required()
def test_notifications():
    """Test notification system by sending a test notification"""
    try:
        user_id = get_jwt_identity()
        user = user_model.get_user_by_id(user_id)

        if not user:
            return jsonify({'error': 'User not found'}), 404

        # Create a test notification in the database
        notifications_collection = db.get_collection('notifications')
        
        # Convert user ID to ObjectId if needed
        user_oid = user['id']
        if isinstance(user['id'], str):
            try:
                user_oid = ObjectId(user['id'])
            except Exception:
                pass
        
        notification_data = {
            "user_id": user_oid,
            "event_id": None,
            "title": "Test Notification",
            "message": "This is a test notification to verify the system is working.",
            "notification_type": "test",
            "is_read": False,
            "is_sent": False,
            "scheduled_for": datetime.now().isoformat(),
            "created_at": datetime.utcnow()
        }
        
        result = notifications_collection.insert_one(notification_data)
        notification_id = str(result.inserted_id)

        return jsonify({
            'message': 'Test notification created successfully',
            'notification_id': notification_id,
            'user_id': user['id']
        }), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500
    
    try:
        data = request.get_json()
        if not data:
            return jsonify({'error': 'Request body is required'}), 400
        
        event_id = data.get('event_id')
        reminder_minutes = data.get('reminder_minutes', 15)
        
        if not event_id:
            return jsonify({'error': 'Event ID is required'}), 400
        
        # Send event reminder
        success = notification_service.send_event_reminder(event_id, reminder_minutes)
        
        if success:
            return jsonify({'message': 'Event reminder sent successfully'}), 200
        else:
            return jsonify({'error': 'Failed to send event reminder'}), 500
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/notifications/test-push', methods=['POST'])
@jwt_required()
def test_push_notification():
    """Test push notification to all devices registered for the current user
    ---
    tags:
      - Push Notifications
    security:
      - Bearer: []
    responses:
      200:
        description: Test push sent
      400:
        description: No subscriptions found
      404:
        description: User not found
    """
    try:
        user_id = get_jwt_identity()
        if isinstance(user_id, str):
            try:
                user_id = int(user_id)
            except ValueError:
                return jsonify({'error': 'Invalid user ID format'}), 400
        
        user = user_model.get_user_by_id(user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404

        if not PUSH_AVAILABLE:
            return jsonify({'error': 'Push service not configured'}), 500

        # Collect all push subscriptions for this user
        device_tokens_collection = db.get_collection('user_device_tokens')
        user_oid = user['id']
        if isinstance(user['id'], str):
            try:
                user_oid = ObjectId(user['id'])
            except Exception:
                pass
        
        sub_docs = list(device_tokens_collection.find({"user_id": user_oid}))
        subscriptions = [doc['subscription'] for doc in sub_docs if doc.get('subscription')]
        
        # Fallback: check user document
        if user.get('push_subscription'):
            subscriptions.append(user['push_subscription'])
        
        # Deduplicate by endpoint
        seen = set()
        unique_subs = []
        for s in subscriptions:
            ep = s.get('endpoint', '') if isinstance(s, dict) else ''
            if ep and ep not in seen:
                seen.add(ep)
                unique_subs.append(s)

        if not unique_subs:
            return jsonify({'error': 'No push subscriptions found. Please allow notifications on your device.'}), 400

        title = "🧪 Test Push Notification"
        message = f"Hello {user['first_name']}! This is a test push notification from CalSync."
        
        result = _send_multicast(unique_subs, title, message)
        
        return jsonify({
            'message': 'Test push attempted',
            'subscriptions': len(unique_subs),
            'result': result
        }), 200

    except Exception as e:
        print(f"❌ Error sending test push notification: {e}")
        return jsonify({'error': str(e)}), 500

    except Exception as e:
        print(f"❌ Error sending test push notification: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/notifications/send-system-notification', methods=['POST'])
@jwt_required()
def send_system_notification():
    """Send system notification to all users (admin only)"""
    user_id = get_jwt_identity()
    user = user_model.get_user_by_id(user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    # Check if user is admin
    if user.get('role') not in ['admin', 'super_admin']:
        return jsonify({'error': 'Admin access required'}), 403
    
    try:
        data = request.get_json()
        if not data:
            return jsonify({'error': 'Request body is required'}), 400
        
        title = data.get('title')
        message = data.get('message')
        notification_type = data.get('type', 'system')
        
        if not title or not message:
            return jsonify({'error': 'Title and message are required'}), 400
        
        # Send system notification
        success = notification_service.send_system_notification(title, message, notification_type)
        
        if success:
            return jsonify({'message': 'System notification sent successfully'}), 200
        else:
            return jsonify({'error': 'Failed to send system notification'}), 500
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/notifications/unread-count', methods=['GET'])
@jwt_required()
def get_unread_notifications_count():
    """Get count of unread notifications for current user"""
    user_id = get_jwt_identity()
    user = user_model.get_user_by_id(user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    try:
        notifications_collection = db.get_collection('notifications')
        
        # Convert user ID to ObjectId if needed
        user_oid = user['id']
        if isinstance(user['id'], str):
            try:
                user_oid = ObjectId(user['id'])
            except Exception:
                pass
        
        count = notifications_collection.count_documents({
            "user_id": user_oid,
            "is_read": False
        })
        
        return jsonify({'unread_count': count}), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/timezone', methods=['GET'])
def get_timezone_info():
    """Get timezone information and available timezones"""
    try:
        # Get user's timezone based on IP
        user_timezone = timezone_utils.get_user_timezone(request.remote_addr)
        current_local_time = timezone_utils.get_current_local_time(user_timezone)
        timezone_offset = timezone_utils.get_timezone_offset(user_timezone)
        
        return jsonify({
            'current_timezone': user_timezone,
            'current_local_time': current_local_time.isoformat(),
            'timezone_offset_hours': timezone_offset,
            'available_timezones': timezone_utils.get_available_timezones()
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# Automatic Event Cleanup Endpoints
@app.route('/events/cleanup', methods=['POST'])
@jwt_required()
def trigger_event_cleanup():
    """Manually trigger cleanup of expired events (admin only)"""
    try:
        user_id = get_jwt_identity()
        user = user_model.get_user_by_id(user_id)
        
        if not user or user['role'] not in ['admin', 'super_admin']:
            return jsonify({'error': 'Admin access required'}), 403
        
        if AUTO_CLEANUP_AVAILABLE:
            from auto_cleanup_events import auto_cleanup
            auto_cleanup.cleanup_all_expired_events_now()
            
            # Get count of remaining events
            remaining_count = auto_cleanup.get_expired_events_count()
            
            return jsonify({
                'message': 'Event cleanup completed',
                'remaining_expired_events': remaining_count
            }), 200
        else:
            return jsonify({'error': 'Automatic cleanup system not available'}), 500
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/events/expired', methods=['GET'])
@jwt_required()
def get_expired_events():
    """Get count of expired events (admin only)"""
    try:
        user_id = get_jwt_identity()
        user = user_model.get_user_by_id(user_id)
        
        if not user or user['role'] not in ['admin', 'super_admin']:
            return jsonify({'error': 'Admin access required'}), 403
        
        if AUTO_CLEANUP_AVAILABLE:
            from auto_cleanup_events import auto_cleanup
            expired_count = auto_cleanup.get_expired_events_count()
            expired_events = auto_cleanup.list_expired_events()
            
            return jsonify({
                'expired_count': expired_count,
                'expired_events': [
                    {
                        'id': event['id'],
                        'title': event['title'],
                        'end_datetime': event['end_datetime'],
                        'created_at': event['created_at']
                    }
                    for event in expired_events
                ]
            }), 200
        else:
            return jsonify({'error': 'Automatic cleanup system not available'}), 500
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    print("🚀 Starting SQLite Calendar App...")
    
    # Run persistent user backup system to ensure user credentials persist
    try:
        print("🔄 Running persistent user backup system...")
        from scripts.persistent_user_backup import PersistentUserBackup
        backup_system = PersistentUserBackup()
        
        # Backup current users
        backup_system.backup_users()
        
        # Restore users from backup
        backup_system.restore_users()
        
        # Create default users if none exist
        backup_system.create_default_users()
        
        # Preserve user passwords (only fix missing ones)
        backup_system.preserve_user_passwords()
        
        print("✅ Persistent user backup system completed")
    except Exception as e:
        print(f"⚠️ Persistent backup warning: {str(e)}")
        print("💡 App will continue, but you may need to run backup manually")
    
    # Bulletproof user system management
    if BULLETPROOF_SYSTEM_AVAILABLE:
        try:
            print("🔒 Bulletproof user system active - all users permanently preserved")
            print("💪 Your login details will NEVER be lost again!")
        except Exception as e:
            print(f"⚠️ Bulletproof system warning: {str(e)}")
    
    # Legacy password persistence management (backup)
    if PASSWORD_PERSISTENCE_AVAILABLE:
        try:
            print("🔐 Legacy password persistence backup...")
            password_persistence.backup_all_passwords()
            print("✅ Legacy backup completed")
        except Exception as e:
            print(f"⚠️ Legacy backup warning: {str(e)}")
    
    # Automatic event cleanup system
    if AUTO_CLEANUP_AVAILABLE:
        try:
            print("🗑️ Starting automatic event cleanup service...")
            # Clean up any existing expired events first
            cleanup_expired_events()
            # Start the automatic cleanup service
            start_auto_cleanup()
            print("✅ Automatic event cleanup service started")
        except Exception as e:
            print(f"⚠️ Automatic cleanup warning: {str(e)}")
    
    print("📊 Features available:")
    print("   ✅ User signup (employee/admin)")
    print("   ✅ User login/logout")
    print("   ✅ Event creation (authenticated users)")
    print("   ✅ Event viewing (public)")
    print("   ✅ Dashboard stats")
    print("   ✅ Admin user management")
    print()
    print("🔗 API Endpoints:")
    print("   POST /auth/signup   - Create new user")
    print("   POST /auth/login    - Login user")
    print("   POST /auth/logout   - Logout user")
    print("   GET  /events        - Get all events")
    print("   POST /events        - Create event (auth required)")
    print("   GET  /events/stats  - Get dashboard stats")
    print("   GET  /users/me      - Get current user")
    print("   PUT  /users/me      - Update current user")
    print("   POST /auth/change-password - Change password")
    print("   GET  /users         - Get all users (admin only)")
    print()
    print("🌐 Frontend should connect to: http://<your-computer-ip>:5000")
    
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_ENV', 'development') == 'development'
    
    # Use socketio.run() instead of app.run() to enable WebSocket/Socket.IO support
    if SOCKETIO_AVAILABLE:
        print("🔌 Starting server with Socket.IO support for WebRTC signaling...")
        socketio.run(app, host='0.0.0.0', debug=debug, port=port, allow_unsafe_werkzeug=True)
    else:
        print("⚠️ Socket.IO not available - starting without video meeting support")
        app.run(host='0.0.0.0', debug=debug, port=port)

# Add startup message for Railway (moved to safer location)
def print_startup_info():
    try:
        print("🚀 CalSync Backend starting up...")
        print(f"📁 Database path: calendar_app.db")
        print(f"🔧 JWT Secret: {'Set' if os.getenv('SECRET_KEY') else 'Using default'}")
        print("✅ App initialization complete!")
    except Exception as e:
        print(f"⚠️ Could not print startup info: {e}")
        print("🚀 CalSync Backend starting up...")

# Call startup info function
print_startup_info()

# Add a test endpoint for debugging JWT tokens
@app.route('/test-token', methods=['POST'])
def test_token():
    """Test endpoint to debug JWT token issues"""
    try:
        auth_header = request.headers.get('Authorization')
        if not auth_header:
            return jsonify({'error': 'No Authorization header'}), 401
        
        if not auth_header.startswith('Bearer '):
            return jsonify({'error': 'Invalid Authorization header format'}), 401
        
        token = auth_header.split(' ')[1]
        
        # Try to decode the token
        try:
            from flask_jwt_extended import decode_token
            decoded = decode_token(token)
            
            # Convert user_id to int if it's a string
            user_id = decoded['sub']
            if isinstance(user_id, str):
                try:
                    user_id = int(user_id)
                except ValueError:
                    pass  # Keep as string if conversion fails
            
            return jsonify({
                'valid': True,
                'user_id': user_id,
                'expires': decoded['exp'],
                'issued_at': decoded['iat']
            }), 200
        except Exception as jwt_error:
            return jsonify({
                'valid': False,
                'error': str(jwt_error),
                'token_preview': token[:50] + '...' if len(token) > 50 else token
            }), 401
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500
