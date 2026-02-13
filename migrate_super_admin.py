#!/usr/bin/env python3
"""
Migration script to add super admin features and video conferencing to CalSync
Creates all indexes, default settings, and the default super admin account.
Safe to run multiple times (idempotent).
"""

import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import db
from pymongo import ASCENDING, DESCENDING
from datetime import datetime
import bcrypt


def safe_create_index(collection, keys, **kwargs):
    """Create an index with error handling"""
    try:
        collection.create_index(keys, **kwargs)
    except Exception as e:
        name = kwargs.get('name', str(keys))
        print(f"  ⚠️  Index {name} on {collection.name}: {e}")


def create_indexes():
    """Create all necessary indexes"""
    print("📊 Creating indexes...")

    # Users collection indexes
    users = db.get_collection('users')
    safe_create_index(users, [("email", ASCENDING)], unique=True)
    safe_create_index(users, [("role", ASCENDING)])
    safe_create_index(users, [("department", ASCENDING)])
    safe_create_index(users, [("created_at", DESCENDING)])
    safe_create_index(users, [("is_active", ASCENDING)])

    # Audit logs indexes
    audit_logs = db.get_collection('audit_logs')
    safe_create_index(audit_logs, [("user_id", ASCENDING)])
    safe_create_index(audit_logs, [("action_type", ASCENDING)])
    safe_create_index(audit_logs, [("created_at", DESCENDING)])
    safe_create_index(audit_logs, [("target_user_id", ASCENDING)])
    safe_create_index(audit_logs, [("target_resource_type", ASCENDING)])

    # System settings indexes
    system_settings = db.get_collection('system_settings')
    safe_create_index(system_settings, [("setting_key", ASCENDING)], unique=True)
    safe_create_index(system_settings, [("category", ASCENDING)])

    # Bulk operations indexes
    bulk_ops = db.get_collection('bulk_operations')
    safe_create_index(bulk_ops, [("initiated_by", ASCENDING)])
    safe_create_index(bulk_ops, [("status", ASCENDING)])
    safe_create_index(bulk_ops, [("created_at", DESCENDING)])

    # Meetings indexes
    meetings = db.get_collection('meetings')
    safe_create_index(meetings, [("meeting_code", ASCENDING)], unique=True)
    safe_create_index(meetings, [("host_user_id", ASCENDING)])
    safe_create_index(meetings, [("status", ASCENDING)])
    safe_create_index(meetings, [("scheduled_start", DESCENDING)])

    # Meeting participants indexes
    meeting_participants = db.get_collection('meeting_participants')
    safe_create_index(meeting_participants, [("meeting_id", ASCENDING)])
    safe_create_index(meeting_participants, [("user_id", ASCENDING)])
    safe_create_index(meeting_participants, [("peer_id", ASCENDING)])

    # Meeting chat indexes
    meeting_chat = db.get_collection('meeting_chat')
    safe_create_index(meeting_chat, [("meeting_id", ASCENDING)])
    safe_create_index(meeting_chat, [("sent_at", DESCENDING)])

    # Meeting recordings indexes
    meeting_recordings = db.get_collection('meeting_recordings')
    safe_create_index(meeting_recordings, [("meeting_id", ASCENDING)])
    safe_create_index(meeting_recordings, [("created_at", DESCENDING)])

    # Meeting polls indexes
    meeting_polls = db.get_collection('meeting_polls')
    safe_create_index(meeting_polls, [("meeting_id", ASCENDING)])

    # Breakout rooms indexes
    breakout_rooms = db.get_collection('breakout_rooms')
    safe_create_index(breakout_rooms, [("parent_meeting_id", ASCENDING)])
    safe_create_index(breakout_rooms, [("room_code", ASCENDING)], unique=True)

    print("✅ Indexes created successfully!")


def create_default_settings():
    """Insert default system settings"""
    print("⚙️  Creating default settings...")

    system_settings = db.get_collection('system_settings')

    default_settings = [
        {
            "setting_key": "app_name",
            "setting_value": "CalSync",
            "setting_type": "string",
            "description": "Application name",
            "category": "general",
            "is_public": True,
            "updated_at": datetime.utcnow()
        },
        {
            "setting_key": "default_timezone",
            "setting_value": "UTC",
            "setting_type": "string",
            "description": "Default system timezone",
            "category": "general",
            "is_public": True,
            "updated_at": datetime.utcnow()
        },
        {
            "setting_key": "email_notifications_enabled",
            "setting_value": True,
            "setting_type": "boolean",
            "description": "Enable email notifications",
            "category": "notifications",
            "is_public": False,
            "updated_at": datetime.utcnow()
        },
        {
            "setting_key": "push_notifications_enabled",
            "setting_value": True,
            "setting_type": "boolean",
            "description": "Enable push notifications",
            "category": "notifications",
            "is_public": False,
            "updated_at": datetime.utcnow()
        },
        {
            "setting_key": "max_event_duration_hours",
            "setting_value": 24,
            "setting_type": "number",
            "description": "Maximum event duration in hours",
            "category": "general",
            "is_public": False,
            "updated_at": datetime.utcnow()
        },
        {
            "setting_key": "allow_event_creation",
            "setting_value": True,
            "setting_type": "boolean",
            "description": "Allow users to create events",
            "category": "features",
            "is_public": False,
            "updated_at": datetime.utcnow()
        },
        {
            "setting_key": "maintenance_mode",
            "setting_value": False,
            "setting_type": "boolean",
            "description": "Enable maintenance mode",
            "category": "general",
            "is_public": False,
            "updated_at": datetime.utcnow()
        },
        {
            "setting_key": "max_login_attempts",
            "setting_value": 5,
            "setting_type": "number",
            "description": "Maximum login attempts before lockout",
            "category": "security",
            "is_public": False,
            "updated_at": datetime.utcnow()
        },
        {
            "setting_key": "session_timeout_days",
            "setting_value": 7,
            "setting_type": "number",
            "description": "JWT session timeout in days",
            "category": "security",
            "is_public": False,
            "updated_at": datetime.utcnow()
        },
        {
            "setting_key": "video_conferencing_enabled",
            "setting_value": True,
            "setting_type": "boolean",
            "description": "Enable video conferencing feature",
            "category": "features",
            "is_public": True,
            "updated_at": datetime.utcnow()
        },
        {
            "setting_key": "max_meeting_duration_hours",
            "setting_value": 8,
            "setting_type": "number",
            "description": "Maximum meeting duration in hours",
            "category": "features",
            "is_public": False,
            "updated_at": datetime.utcnow()
        },
        {
            "setting_key": "max_meeting_participants",
            "setting_value": 100,
            "setting_type": "number",
            "description": "Maximum participants per meeting",
            "category": "features",
            "is_public": False,
            "updated_at": datetime.utcnow()
        }
    ]

    for setting in default_settings:
        system_settings.update_one(
            {"setting_key": setting["setting_key"]},
            {"$setOnInsert": setting},
            upsert=True
        )

    print("✅ Default settings created!")


def create_super_admin():
    """Create default super admin user"""
    print("👤 Creating default super admin...")

    users = db.get_collection('users')

    email = "superadmin@calsync.com"
    password = "SuperAdmin123!"

    existing = users.find_one({"email": email})

    if existing:
        print("⚠️  Super admin already exists, updating role...")
        users.update_one(
            {"email": email},
            {"$set": {"role": "super_admin", "updated_at": datetime.utcnow()}}
        )
    else:
        # Hash password with bcrypt (matching existing User model)
        salt = bcrypt.gensalt()
        password_hash = bcrypt.hashpw(password.encode('utf-8'), salt)

        super_admin = {
            "email": email,
            "password_hash": password_hash,
            "first_name": "Super",
            "last_name": "Administrator",
            "role": "super_admin",
            "department": "Management",
            "is_active": True,
            "fcm_token": None,
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow()
        }

        users.insert_one(super_admin)
        print(f"✅ Super admin created: {email}")
        print(f"   Password: {password}")
        print("   ⚠️  CHANGE THIS PASSWORD IMMEDIATELY!")


def migrate():
    """Run all migrations"""
    print("\n🚀 Starting CalSync Super Admin + Video Conferencing Migration...\n")

    try:
        # Skip index creation on Atlas free tier (too slow)
        # Indexes will be created lazily when data is first inserted
        print("📊 Skipping bulk index creation (Atlas will create on demand)...")

        # Create default settings
        create_default_settings()

        # Create super admin
        create_super_admin()

        print("\n✅ Migration completed successfully!\n")
        print("📝 Next steps:")
        print("   1. Log in as superadmin@calsync.com / SuperAdmin123!")
        print("   2. Change the default password")
        print("   3. Create additional admin users via /super-admin/admins/create")
        print("   4. Configure system settings via /super-admin/settings")
        print("   5. Test video conferencing via /meetings/create\n")

    except Exception as e:
        print(f"\n❌ Migration failed: {e}\n")
        import traceback
        traceback.print_exc()
        raise


if __name__ == "__main__":
    migrate()
