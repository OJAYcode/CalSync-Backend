#!/usr/bin/env python3
"""
Audit Logger for CalSync Backend
Logs all administrative actions for accountability and compliance
"""

from database import db
from datetime import datetime
from bson import ObjectId


def log_action(user_id, user_email, user_role, action_type, action_description,
               target_user_id=None, target_resource_type=None, target_resource_id=None,
               old_value=None, new_value=None, ip_address=None, user_agent=None):
    """Log an audit action to MongoDB"""
    try:
        audit_logs = db.get_collection('audit_logs')

        audit_entry = {
            "user_id": ObjectId(user_id) if user_id else None,
            "user_email": user_email,
            "user_role": user_role,
            "action_type": action_type,
            "action_description": action_description,
            "target_user_id": ObjectId(target_user_id) if target_user_id else None,
            "target_resource_type": target_resource_type,
            "target_resource_id": ObjectId(target_resource_id) if target_resource_id else None,
            "old_value": old_value,
            "new_value": new_value,
            "ip_address": ip_address,
            "user_agent": user_agent,
            "created_at": datetime.utcnow()
        }

        result = audit_logs.insert_one(audit_entry)
        print(f"✅ Audit logged: {action_type} by {user_email}")
        return True
    except Exception as e:
        print(f"❌ Audit log error: {e}")
        return False
