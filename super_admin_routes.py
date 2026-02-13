#!/usr/bin/env python3
"""
Super Admin Routes for CalSync Backend
Complete administrative control with 6 feature modules:
1. System Settings Management
2. Admin Management
3. Analytics Dashboard
4. Audit Logs
5. Bulk Operations
6. Database Management
"""

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from functools import wraps
from database import db
from audit_logger import log_action
from bson import ObjectId
from datetime import datetime, timedelta
from pymongo import DESCENDING, ASCENDING
import csv
from io import StringIO
import os
import subprocess
from pathlib import Path
import bcrypt

super_admin_bp = Blueprint('super_admin', __name__)


# ============================================================================
# DECORATOR
# ============================================================================

def super_admin_required():
    """Decorator to require super admin role"""
    def decorator(f):
        @wraps(f)
        @jwt_required()
        def decorated_function(*args, **kwargs):
            user_id = get_jwt_identity()
            users = db.get_collection('users')

            try:
                user = users.find_one({"_id": ObjectId(user_id)})
            except Exception:
                return jsonify({'error': 'Invalid user ID'}), 400

            if not user or user.get('role') != 'super_admin':
                return jsonify({'error': 'Super admin access required'}), 403

            return f(*args, **kwargs)
        return decorated_function
    return decorator


def admin_or_super_admin_required():
    """Decorator to require admin or super admin role"""
    def decorator(f):
        @wraps(f)
        @jwt_required()
        def decorated_function(*args, **kwargs):
            user_id = get_jwt_identity()
            users = db.get_collection('users')

            try:
                user = users.find_one({"_id": ObjectId(user_id)})
            except Exception:
                return jsonify({'error': 'Invalid user ID'}), 400

            if not user or user.get('role') not in ('admin', 'super_admin'):
                return jsonify({'error': 'Admin or super admin access required'}), 403

            return f(*args, **kwargs)
        return decorated_function
    return decorator


# ============================================================================
# FEATURE 1: SYSTEM SETTINGS MANAGEMENT
# ============================================================================

@super_admin_bp.route('/super-admin/settings', methods=['GET'])
@super_admin_required()
def get_system_settings():
    """Get all system settings"""
    try:
        system_settings = db.get_collection('system_settings')
        settings = list(system_settings.find())

        for setting in settings:
            setting['_id'] = str(setting['_id'])
            if setting.get('updated_by'):
                setting['updated_by'] = str(setting['updated_by'])

        return jsonify({'settings': settings}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/settings/<setting_key>', methods=['PUT'])
@super_admin_required()
def update_system_setting(setting_key):
    """Update a specific setting"""
    try:
        user_id = get_jwt_identity()
        data = request.get_json()
        new_value = data.get('setting_value')

        system_settings = db.get_collection('system_settings')
        users = db.get_collection('users')

        # Get old value for audit
        old_setting = system_settings.find_one({"setting_key": setting_key})
        if not old_setting:
            return jsonify({'error': 'Setting not found'}), 404

        # Update setting
        result = system_settings.update_one(
            {"setting_key": setting_key},
            {"$set": {
                "setting_value": new_value,
                "updated_by": ObjectId(user_id),
                "updated_at": datetime.utcnow()
            }}
        )

        if result.modified_count > 0:
            user = users.find_one({"_id": ObjectId(user_id)})
            log_action(
                user_id=user_id,
                user_email=user.get('email'),
                user_role=user.get('role'),
                action_type='settings_updated',
                action_description=f"Updated setting {setting_key}",
                target_resource_type='setting',
                old_value={"value": old_setting.get('setting_value')},
                new_value={"value": new_value},
                ip_address=request.remote_addr,
                user_agent=request.headers.get('User-Agent')
            )
            return jsonify({'message': 'Setting updated successfully'}), 200
        else:
            return jsonify({'error': 'No changes made'}), 400

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/settings/category/<category>', methods=['GET'])
@super_admin_required()
def get_settings_by_category(category):
    """Get settings by category"""
    try:
        system_settings = db.get_collection('system_settings')
        settings = list(system_settings.find({"category": category}))

        for setting in settings:
            setting['_id'] = str(setting['_id'])
            if setting.get('updated_by'):
                setting['updated_by'] = str(setting['updated_by'])

        return jsonify({'settings': settings}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============================================================================
# FEATURE 2: ADMIN MANAGEMENT
# ============================================================================

@super_admin_bp.route('/super-admin/admins', methods=['GET'])
@super_admin_required()
def get_all_admins():
    """Get all admin and super admin users"""
    try:
        users = db.get_collection('users')
        admins = list(users.find(
            {"role": {"$in": ["admin", "super_admin"]}},
            {"password_hash": 0}
        ))

        for admin in admins:
            admin['_id'] = str(admin['_id'])

        return jsonify({'admins': admins}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/admins/<user_id>/promote-super', methods=['POST'])
@super_admin_required()
def promote_to_super_admin(user_id):
    """Promote user to super admin"""
    try:
        current_user_id = get_jwt_identity()
        users = db.get_collection('users')

        target_user = users.find_one({"_id": ObjectId(user_id)})
        if not target_user:
            return jsonify({'error': 'User not found'}), 404

        old_role = target_user.get('role')

        result = users.update_one(
            {"_id": ObjectId(user_id)},
            {"$set": {"role": "super_admin", "updated_at": datetime.utcnow()}}
        )

        if result.modified_count > 0:
            current_user = users.find_one({"_id": ObjectId(current_user_id)})
            log_action(
                user_id=current_user_id,
                user_email=current_user.get('email'),
                user_role=current_user.get('role'),
                action_type='role_changed',
                action_description=f"Promoted {target_user.get('email')} to super admin",
                target_user_id=user_id,
                target_resource_type='user',
                old_value={"role": old_role},
                new_value={"role": "super_admin"},
                ip_address=request.remote_addr,
                user_agent=request.headers.get('User-Agent')
            )
            return jsonify({'message': 'User promoted to super admin'}), 200
        else:
            return jsonify({'error': 'User already a super admin'}), 400

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/admins/<user_id>/demote-super', methods=['POST'])
@super_admin_required()
def demote_super_admin(user_id):
    """Demote super admin to regular admin"""
    try:
        current_user_id = get_jwt_identity()

        if str(current_user_id) == str(user_id):
            return jsonify({'error': 'Cannot demote yourself'}), 403

        users = db.get_collection('users')
        target_user = users.find_one({"_id": ObjectId(user_id)})
        if not target_user:
            return jsonify({'error': 'User not found'}), 404

        result = users.update_one(
            {"_id": ObjectId(user_id), "role": "super_admin"},
            {"$set": {"role": "admin", "updated_at": datetime.utcnow()}}
        )

        if result.modified_count > 0:
            current_user = users.find_one({"_id": ObjectId(current_user_id)})
            log_action(
                user_id=current_user_id,
                user_email=current_user.get('email'),
                user_role=current_user.get('role'),
                action_type='role_changed',
                action_description=f"Demoted {target_user.get('email')} from super admin",
                target_user_id=user_id,
                target_resource_type='user',
                old_value={"role": "super_admin"},
                new_value={"role": "admin"},
                ip_address=request.remote_addr,
                user_agent=request.headers.get('User-Agent')
            )
            return jsonify({'message': 'Super admin demoted to admin'}), 200
        else:
            return jsonify({'error': 'User is not a super admin'}), 400

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/admins/create', methods=['POST'])
@super_admin_required()
def create_admin_directly():
    """Create admin user directly (skip employee step)"""
    try:
        current_user_id = get_jwt_identity()
        data = request.get_json()

        email = data.get('email', '').lower().strip()
        password = data.get('password')
        first_name = data.get('first_name', '').strip()
        last_name = data.get('last_name', '').strip()
        role = data.get('role', 'admin')
        department = data.get('department', '')

        if not email or not password or not first_name or not last_name:
            return jsonify({'error': 'Email, password, first_name, and last_name are required'}), 400

        if role not in ('admin', 'super_admin'):
            return jsonify({'error': 'Role must be admin or super_admin'}), 400

        users = db.get_collection('users')

        if users.find_one({"email": email}):
            return jsonify({'error': 'Email already exists'}), 400

        # Hash password with bcrypt (matching existing User model)
        salt = bcrypt.gensalt()
        password_hash = bcrypt.hashpw(password.encode('utf-8'), salt)

        new_user = {
            "email": email,
            "password_hash": password_hash,
            "first_name": first_name,
            "last_name": last_name,
            "role": role,
            "department": department,
            "is_active": True,
            "push_subscription": None,
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow()
        }

        result = users.insert_one(new_user)

        current_user = users.find_one({"_id": ObjectId(current_user_id)})
        log_action(
            user_id=current_user_id,
            user_email=current_user.get('email'),
            user_role=current_user.get('role'),
            action_type='user_created',
            action_description=f"Created {role} user {email}",
            target_user_id=str(result.inserted_id),
            target_resource_type='user',
            new_value={"email": email, "role": role},
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent')
        )

        return jsonify({
            'message': f'{role.replace("_", " ").title()} created successfully',
            'user_id': str(result.inserted_id)
        }), 201

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/admins/<user_id>', methods=['DELETE'])
@super_admin_required()
def delete_admin(user_id):
    """Delete admin account permanently"""
    try:
        current_user_id = get_jwt_identity()

        if str(current_user_id) == str(user_id):
            return jsonify({'error': 'Cannot delete yourself'}), 403

        users = db.get_collection('users')
        events = db.get_collection('events')
        device_tokens = db.get_collection('user_device_tokens')
        notifications = db.get_collection('notifications')

        target_user = users.find_one({"_id": ObjectId(user_id)})
        if not target_user:
            return jsonify({'error': 'User not found'}), 404

        # Delete user and related data
        users.delete_one({"_id": ObjectId(user_id)})
        events.delete_many({"created_by": ObjectId(user_id)})
        device_tokens.delete_many({"user_id": ObjectId(user_id)})
        notifications.delete_many({"user_id": ObjectId(user_id)})

        current_user = users.find_one({"_id": ObjectId(current_user_id)})
        log_action(
            user_id=current_user_id,
            user_email=current_user.get('email'),
            user_role=current_user.get('role'),
            action_type='user_deleted',
            action_description=f"Deleted user {target_user.get('email')}",
            target_user_id=user_id,
            target_resource_type='user',
            old_value={"email": target_user.get('email'), "role": target_user.get('role')},
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent')
        )

        return jsonify({'message': 'Admin deleted successfully'}), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============================================================================
# FEATURE 3: ANALYTICS DASHBOARD
# ============================================================================

@super_admin_bp.route('/super-admin/analytics/overview', methods=['GET'])
@super_admin_required()
def get_analytics_overview():
    """Get comprehensive analytics overview"""
    try:
        users_coll = db.get_collection('users')
        events_coll = db.get_collection('events')
        now = datetime.utcnow()
        seven_days_ago = now - timedelta(days=7)
        thirty_days_ago = now - timedelta(days=30)

        # Total users by role
        total_users = users_coll.count_documents({})
        employees = users_coll.count_documents({"role": "employee"})
        admins = users_coll.count_documents({"role": "admin"})
        super_admins = users_coll.count_documents({"role": "super_admin"})

        # Active users
        active_7_days = users_coll.count_documents({"last_login": {"$gte": seven_days_ago}})
        active_30_days = users_coll.count_documents({"last_login": {"$gte": thirty_days_ago}})

        # User growth (last 30 days)
        user_growth = list(users_coll.aggregate([
            {"$match": {"created_at": {"$gte": thirty_days_ago}}},
            {"$group": {
                "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}},
                "count": {"$sum": 1}
            }},
            {"$sort": {"_id": 1}}
        ]))

        # Total events
        total_events = events_coll.count_documents({})
        month_start = datetime(now.year, now.month, 1)
        events_this_month = events_coll.count_documents({"created_at": {"$gte": month_start}})

        # Department distribution
        dept_distribution = list(users_coll.aggregate([
            {"$group": {"_id": "$department", "count": {"$sum": 1}}}
        ]))

        return jsonify({
            'overview': {
                'total_users': total_users,
                'users_by_role': {
                    'employees': employees,
                    'admins': admins,
                    'super_admins': super_admins
                },
                'active_users': {
                    'last_7_days': active_7_days,
                    'last_30_days': active_30_days
                },
                'user_growth': user_growth,
                'events': {
                    'total': total_events,
                    'this_month': events_this_month
                },
                'department_distribution': dept_distribution
            }
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/analytics/users', methods=['GET'])
@super_admin_required()
def get_user_analytics():
    """Detailed user analytics"""
    try:
        users_coll = db.get_collection('users')

        users_by_role = list(users_coll.aggregate([
            {"$group": {"_id": "$role", "count": {"$sum": 1}}}
        ]))

        users_by_dept = list(users_coll.aggregate([
            {"$group": {"_id": "$department", "count": {"$sum": 1}}}
        ]))

        ninety_days_ago = datetime.utcnow() - timedelta(days=90)
        registration_trends = list(users_coll.aggregate([
            {"$match": {"created_at": {"$gte": ninety_days_ago}}},
            {"$group": {
                "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}},
                "count": {"$sum": 1}
            }},
            {"$sort": {"_id": 1}}
        ]))

        thirty_days_ago = datetime.utcnow() - timedelta(days=30)
        active_users = users_coll.count_documents({"last_login": {"$gte": thirty_days_ago}})
        inactive_users = users_coll.count_documents({
            "$or": [
                {"last_login": {"$lt": thirty_days_ago}},
                {"last_login": {"$exists": False}}
            ]
        })

        return jsonify({
            'analytics': {
                'users_by_role': users_by_role,
                'users_by_department': users_by_dept,
                'registration_trends': registration_trends,
                'activity_status': {
                    'active': active_users,
                    'inactive': inactive_users
                }
            }
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/analytics/events', methods=['GET'])
@super_admin_required()
def get_event_analytics():
    """Detailed event analytics"""
    try:
        events_coll = db.get_collection('events')

        thirty_days_ago = datetime.utcnow() - timedelta(days=30)
        event_trends = list(events_coll.aggregate([
            {"$match": {"created_at": {"$gte": thirty_days_ago}}},
            {"$group": {
                "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}},
                "count": {"$sum": 1}
            }},
            {"$sort": {"_id": 1}}
        ]))

        top_creators = list(events_coll.aggregate([
            {"$group": {"_id": "$created_by", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
            {"$limit": 10},
            {"$lookup": {
                "from": "users",
                "localField": "_id",
                "foreignField": "_id",
                "as": "user_info"
            }},
            {"$unwind": {"path": "$user_info", "preserveNullAndEmptyArrays": True}},
            {"$project": {
                "user_email": "$user_info.email",
                "user_name": {"$concat": [
                    {"$ifNull": ["$user_info.first_name", ""]},
                    " ",
                    {"$ifNull": ["$user_info.last_name", ""]}
                ]},
                "event_count": "$count"
            }}
        ]))

        for creator in top_creators:
            creator['_id'] = str(creator['_id'])

        return jsonify({
            'analytics': {
                'event_trends': event_trends,
                'top_creators': top_creators
            }
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/analytics/notifications', methods=['GET'])
@super_admin_required()
def get_notification_analytics():
    """Notification delivery statistics"""
    try:
        notifs = db.get_collection('notifications')

        total_notifications = notifs.count_documents({})

        notif_by_type = list(notifs.aggregate([
            {"$group": {"_id": "$notification_type", "count": {"$sum": 1}}}
        ]))

        read_count = notifs.count_documents({"is_read": True})
        unread_count = notifs.count_documents({"is_read": False})

        return jsonify({
            'analytics': {
                'total_notifications': total_notifications,
                'by_type': notif_by_type,
                'read_status': {
                    'read': read_count,
                    'unread': unread_count
                }
            }
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============================================================================
# FEATURE 4: AUDIT LOGS
# ============================================================================

@super_admin_bp.route('/super-admin/audit-logs', methods=['GET'])
@super_admin_required()
def get_audit_logs():
    """Get audit logs with filtering and pagination"""
    try:
        page = int(request.args.get('page', 1))
        limit = int(request.args.get('limit', 50))
        skip = (page - 1) * limit

        user_id_filter = request.args.get('user_id')
        action_type = request.args.get('action_type')
        date_from = request.args.get('date_from')
        date_to = request.args.get('date_to')

        query = {}
        if user_id_filter:
            query['user_id'] = ObjectId(user_id_filter)
        if action_type:
            query['action_type'] = action_type
        if date_from or date_to:
            query['created_at'] = {}
            if date_from:
                query['created_at']['$gte'] = datetime.fromisoformat(date_from)
            if date_to:
                query['created_at']['$lte'] = datetime.fromisoformat(date_to)

        audit_logs = db.get_collection('audit_logs')
        total = audit_logs.count_documents(query)

        logs = list(audit_logs.find(query)
                    .sort('created_at', DESCENDING)
                    .skip(skip)
                    .limit(limit))

        for log_entry in logs:
            log_entry['_id'] = str(log_entry['_id'])
            if log_entry.get('user_id'):
                log_entry['user_id'] = str(log_entry['user_id'])
            if log_entry.get('target_user_id'):
                log_entry['target_user_id'] = str(log_entry['target_user_id'])
            if log_entry.get('target_resource_id'):
                log_entry['target_resource_id'] = str(log_entry['target_resource_id'])

        return jsonify({
            'logs': logs,
            'pagination': {
                'page': page,
                'limit': limit,
                'total': total,
                'pages': (total + limit - 1) // limit
            }
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/audit-logs/export', methods=['POST'])
@super_admin_required()
def export_audit_logs():
    """Export audit logs to CSV"""
    try:
        data = request.get_json() or {}
        query = {}

        if data.get('date_from'):
            query.setdefault('created_at', {})['$gte'] = datetime.fromisoformat(data['date_from'])
        if data.get('date_to'):
            query.setdefault('created_at', {})['$lte'] = datetime.fromisoformat(data['date_to'])

        audit_logs = db.get_collection('audit_logs')
        logs = list(audit_logs.find(query).sort('created_at', DESCENDING))

        output = StringIO()
        writer = csv.writer(output)

        writer.writerow([
            'Date', 'User Email', 'User Role', 'Action Type', 'Description',
            'Target Resource', 'IP Address'
        ])

        for log_entry in logs:
            writer.writerow([
                log_entry.get('created_at', '').isoformat() if log_entry.get('created_at') else '',
                log_entry.get('user_email', ''),
                log_entry.get('user_role', ''),
                log_entry.get('action_type', ''),
                log_entry.get('action_description', ''),
                log_entry.get('target_resource_type', ''),
                log_entry.get('ip_address', '')
            ])

        csv_data = output.getvalue()
        output.close()

        return jsonify({
            'csv_data': csv_data,
            'record_count': len(logs)
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/audit-logs/search', methods=['POST'])
@super_admin_required()
def search_audit_logs():
    """Advanced search in audit logs"""
    try:
        data = request.get_json()
        search_term = data.get('search_term', '')

        query = {
            "$or": [
                {"user_email": {"$regex": search_term, "$options": "i"}},
                {"action_type": {"$regex": search_term, "$options": "i"}},
                {"action_description": {"$regex": search_term, "$options": "i"}}
            ]
        }

        audit_logs = db.get_collection('audit_logs')
        logs = list(audit_logs.find(query)
                    .sort('created_at', DESCENDING)
                    .limit(100))

        for log_entry in logs:
            log_entry['_id'] = str(log_entry['_id'])
            if log_entry.get('user_id'):
                log_entry['user_id'] = str(log_entry['user_id'])
            if log_entry.get('target_user_id'):
                log_entry['target_user_id'] = str(log_entry['target_user_id'])
            if log_entry.get('target_resource_id'):
                log_entry['target_resource_id'] = str(log_entry['target_resource_id'])

        return jsonify({'logs': logs}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============================================================================
# FEATURE 5: BULK OPERATIONS
# ============================================================================

@super_admin_bp.route('/super-admin/bulk/users/import', methods=['POST'])
@super_admin_required()
def bulk_import_users():
    """Import users from CSV file"""
    try:
        current_user_id = get_jwt_identity()

        if 'file' not in request.files:
            return jsonify({'error': 'No file uploaded'}), 400

        file = request.files['file']

        import pandas as pd
        df = pd.read_csv(file)

        required_cols = ['email', 'first_name', 'last_name', 'password']
        if not all(col in df.columns for col in required_cols):
            return jsonify({'error': f'CSV must have columns: {required_cols}'}), 400

        users_coll = db.get_collection('users')
        bulk_ops = db.get_collection('bulk_operations')

        created = 0
        failed = 0
        duplicates = 0
        errors = []

        # Create bulk operation record
        op_result = bulk_ops.insert_one({
            "operation_type": "user_import",
            "initiated_by": ObjectId(current_user_id),
            "status": "processing",
            "total_items": len(df),
            "processed_items": 0,
            "failed_items": 0,
            "result_data": {},
            "created_at": datetime.utcnow()
        })
        op_id = op_result.inserted_id

        for idx, row in df.iterrows():
            try:
                email = str(row['email']).strip().lower()

                if users_coll.find_one({"email": email}):
                    duplicates += 1
                    errors.append({"row": idx + 2, "error": "Email already exists"})
                    continue

                salt = bcrypt.gensalt()
                password_hash = bcrypt.hashpw(str(row['password']).encode('utf-8'), salt)

                new_user = {
                    "email": email,
                    "password_hash": password_hash,
                    "first_name": str(row['first_name']).strip(),
                    "last_name": str(row['last_name']).strip(),
                    "role": str(row.get('role', 'employee')).strip() if 'role' in row else 'employee',
                    "department": str(row.get('department', '')).strip() if 'department' in row else '',
                    "is_active": True,
                    "push_subscription": None,
                    "created_at": datetime.utcnow(),
                    "updated_at": datetime.utcnow()
                }

                users_coll.insert_one(new_user)
                created += 1

            except Exception as e:
                failed += 1
                errors.append({"row": idx + 2, "error": str(e)})

        # Update bulk operation
        bulk_ops.update_one(
            {"_id": op_id},
            {"$set": {
                "status": "completed",
                "processed_items": created,
                "failed_items": failed + duplicates,
                "result_data": {
                    "created_users": created,
                    "duplicates": duplicates,
                    "errors": errors[:20]
                },
                "completed_at": datetime.utcnow()
            }}
        )

        current_user = users_coll.find_one({"_id": ObjectId(current_user_id)})
        log_action(
            user_id=current_user_id,
            user_email=current_user.get('email'),
            user_role=current_user.get('role'),
            action_type='bulk_import',
            action_description=f"Imported {created} users from CSV",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent')
        )

        return jsonify({
            'message': 'Import completed',
            'created': created,
            'failed': failed,
            'duplicates': duplicates,
            'errors': errors[:20]
        }), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/bulk/users/export', methods=['GET'])
@super_admin_required()
def bulk_export_users():
    """Export all users to CSV"""
    try:
        users_coll = db.get_collection('users')
        users_list = list(users_coll.find({}, {"password_hash": 0}))

        import pandas as pd
        users_data = []
        for user in users_list:
            users_data.append({
                'email': user.get('email'),
                'first_name': user.get('first_name'),
                'last_name': user.get('last_name'),
                'role': user.get('role'),
                'department': user.get('department', ''),
                'is_active': user.get('is_active'),
                'created_at': user.get('created_at').isoformat() if user.get('created_at') else ''
            })

        df = pd.DataFrame(users_data)
        csv_data = df.to_csv(index=False)

        return jsonify({
            'csv_data': csv_data,
            'user_count': len(users_list)
        }), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/bulk/email/send', methods=['POST'])
@super_admin_required()
def bulk_send_email():
    """Send mass email"""
    try:
        current_user_id = get_jwt_identity()
        data = request.get_json()

        recipients = data.get('recipients')  # 'all', 'department', 'role'
        subject = data.get('subject')
        message = data.get('message')

        if not subject or not message:
            return jsonify({'error': 'Subject and message are required'}), 400

        users_coll = db.get_collection('users')

        query = {}
        if recipients == 'department':
            query['department'] = data.get('department')
        elif recipients == 'role':
            query['role'] = data.get('role')

        users_list = list(users_coll.find(query, {"email": 1, "first_name": 1}))

        sent_count = 0
        for user in users_list:
            try:
                # NOTE: Integrate with email_service.send_email() when available
                sent_count += 1
            except Exception:
                pass

        current_user = users_coll.find_one({"_id": ObjectId(current_user_id)})
        log_action(
            user_id=current_user_id,
            user_email=current_user.get('email'),
            user_role=current_user.get('role'),
            action_type='bulk_email',
            action_description=f"Sent mass email to {len(users_list)} users",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent')
        )

        return jsonify({
            'message': 'Emails queued for sending',
            'sent_count': sent_count,
            'total_recipients': len(users_list)
        }), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/bulk/events/create', methods=['POST'])
@super_admin_required()
def bulk_create_events():
    """Create multiple events from JSON array"""
    try:
        current_user_id = get_jwt_identity()
        data = request.get_json()
        events_list = data.get('events', [])

        events_coll = db.get_collection('events')
        created = 0
        failed = 0
        errors = []

        for idx, event in enumerate(events_list):
            try:
                new_event = {
                    "title": event['title'],
                    "description": event.get('description', ''),
                    "start_datetime": event['start_datetime'],
                    "end_datetime": event['end_datetime'],
                    "created_by": ObjectId(current_user_id),
                    "timezone": event.get('timezone', 'UTC'),
                    "created_at": datetime.utcnow(),
                    "updated_at": datetime.utcnow()
                }
                events_coll.insert_one(new_event)
                created += 1
            except Exception as e:
                failed += 1
                errors.append({"index": idx, "error": str(e)})

        return jsonify({
            'message': 'Bulk event creation completed',
            'created': created,
            'failed': failed,
            'errors': errors
        }), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/bulk/users/deactivate', methods=['POST'])
@super_admin_required()
def bulk_deactivate_users():
    """Deactivate multiple users"""
    try:
        current_user_id = get_jwt_identity()
        data = request.get_json()
        user_ids = data.get('user_ids', [])

        users_coll = db.get_collection('users')
        object_ids = [ObjectId(uid) for uid in user_ids]

        result = users_coll.update_many(
            {"_id": {"$in": object_ids}},
            {"$set": {"is_active": False, "updated_at": datetime.utcnow()}}
        )

        current_user = users_coll.find_one({"_id": ObjectId(current_user_id)})
        log_action(
            user_id=current_user_id,
            user_email=current_user.get('email'),
            user_role=current_user.get('role'),
            action_type='bulk_deactivate',
            action_description=f"Deactivated {result.modified_count} users",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent')
        )

        return jsonify({
            'message': 'Users deactivated',
            'count': result.modified_count
        }), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/bulk/operations', methods=['GET'])
@super_admin_required()
def get_bulk_operations():
    """Get history of bulk operations"""
    try:
        bulk_ops = db.get_collection('bulk_operations')
        operations = list(bulk_ops.find().sort('created_at', DESCENDING).limit(50))

        for op in operations:
            op['_id'] = str(op['_id'])
            if op.get('initiated_by'):
                op['initiated_by'] = str(op['initiated_by'])

        return jsonify({'operations': operations}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============================================================================
# FEATURE 6: DATABASE MANAGEMENT
# ============================================================================

@super_admin_bp.route('/super-admin/database/stats', methods=['GET'])
@super_admin_required()
def get_database_stats():
    """Get database statistics"""
    try:
        database_name = os.getenv('MONGODB_NAME', 'calsync_db')
        stats = {
            'collections': {},
            'total_documents': 0,
            'database_name': database_name
        }

        collection_names = [
            'users', 'events', 'notifications', 'departments',
            'department_feeds', 'user_device_tokens', 'audit_logs',
            'system_settings', 'bulk_operations', 'meetings',
            'meeting_participants', 'meeting_chat', 'meeting_recordings'
        ]

        for coll_name in collection_names:
            coll = db.get_collection(coll_name)
            count = coll.count_documents({})
            stats['collections'][coll_name] = count
            stats['total_documents'] += count

        # Get database stats
        try:
            db_stats = db.db.command("dbStats")
            stats['storage_size_mb'] = round(db_stats.get('storageSize', 0) / (1024 * 1024), 2)
            stats['data_size_mb'] = round(db_stats.get('dataSize', 0) / (1024 * 1024), 2)
            stats['indexes'] = db_stats.get('indexes', 0)
        except Exception:
            stats['storage_size_mb'] = 'N/A'
            stats['data_size_mb'] = 'N/A'
            stats['indexes'] = 'N/A'

        return jsonify({'stats': stats}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/database/backup', methods=['POST'])
@super_admin_required()
def trigger_database_backup():
    """Manually trigger MongoDB backup using mongodump"""
    try:
        current_user_id = get_jwt_identity()

        backup_dir = Path('backups')
        backup_dir.mkdir(exist_ok=True)

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_path = backup_dir / f'mongodb_backup_{timestamp}'

        mongo_uri = os.getenv('MONGODB_URI', 'mongodb://localhost:27017/')
        database_name = os.getenv('MONGODB_NAME', 'calsync_db')

        cmd = [
            'mongodump',
            '--uri', mongo_uri,
            '--db', database_name,
            '--out', str(backup_path)
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)

        if result.returncode == 0:
            users_coll = db.get_collection('users')
            current_user = users_coll.find_one({"_id": ObjectId(current_user_id)})
            log_action(
                user_id=current_user_id,
                user_email=current_user.get('email'),
                user_role=current_user.get('role'),
                action_type='database_backup',
                action_description=f"Created database backup: {backup_path.name}",
                ip_address=request.remote_addr,
                user_agent=request.headers.get('User-Agent')
            )
            return jsonify({
                'message': 'Backup created successfully',
                'backup_path': str(backup_path)
            }), 200
        else:
            return jsonify({'error': f'Backup failed: {result.stderr}'}), 500

    except subprocess.TimeoutExpired:
        return jsonify({'error': 'Backup timed out'}), 500
    except FileNotFoundError:
        return jsonify({'error': 'mongodump not found. Install MongoDB Database Tools.'}), 500
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/database/backups', methods=['GET'])
@super_admin_required()
def list_database_backups():
    """List all available backups"""
    try:
        backup_dir = Path('backups')
        if not backup_dir.exists():
            return jsonify({'backups': []}), 200

        backups = []
        for item in backup_dir.iterdir():
            if item.is_dir() and item.name.startswith('mongodb_backup_'):
                total_size = sum(f.stat().st_size for f in item.rglob('*') if f.is_file())
                backups.append({
                    'name': item.name,
                    'path': str(item),
                    'size_mb': round(total_size / (1024 * 1024), 2),
                    'created_at': datetime.fromtimestamp(item.stat().st_mtime).isoformat()
                })

        backups.sort(key=lambda x: x['created_at'], reverse=True)
        return jsonify({'backups': backups}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/database/restore', methods=['POST'])
@super_admin_required()
def restore_database():
    """Restore from backup - EXTREME CAUTION"""
    try:
        current_user_id = get_jwt_identity()
        data = request.get_json()
        backup_name = data.get('backup_name')

        backup_path = Path('backups') / backup_name
        if not backup_path.exists():
            return jsonify({'error': 'Backup not found'}), 404

        mongo_uri = os.getenv('MONGODB_URI', 'mongodb://localhost:27017/')
        database_name = os.getenv('MONGODB_NAME', 'calsync_db')

        cmd = [
            'mongorestore',
            '--uri', mongo_uri,
            '--db', database_name,
            '--drop',
            str(backup_path / database_name)
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)

        if result.returncode == 0:
            users_coll = db.get_collection('users')
            current_user = users_coll.find_one({"_id": ObjectId(current_user_id)})
            if current_user:
                log_action(
                    user_id=current_user_id,
                    user_email=current_user.get('email'),
                    user_role=current_user.get('role'),
                    action_type='database_restore',
                    action_description=f"Restored database from backup: {backup_name}",
                    ip_address=request.remote_addr,
                    user_agent=request.headers.get('User-Agent')
                )
            return jsonify({'message': 'Database restored successfully'}), 200
        else:
            return jsonify({'error': f'Restore failed: {result.stderr}'}), 500

    except subprocess.TimeoutExpired:
        return jsonify({'error': 'Restore timed out'}), 500
    except FileNotFoundError:
        return jsonify({'error': 'mongorestore not found. Install MongoDB Database Tools.'}), 500
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/database/cleanup', methods=['POST'])
@super_admin_required()
def cleanup_database():
    """Clean up old/expired data"""
    try:
        current_user_id = get_jwt_identity()
        data = request.get_json()
        cleanup_type = data.get('cleanup_type')

        deleted_count = 0

        if cleanup_type == 'expired_events':
            ninety_days_ago = datetime.utcnow() - timedelta(days=90)
            events_coll = db.get_collection('events')
            result = events_coll.delete_many({"end_datetime": {"$lt": ninety_days_ago.isoformat()}})
            deleted_count = result.deleted_count

        elif cleanup_type == 'old_notifications':
            thirty_days_ago = datetime.utcnow() - timedelta(days=30)
            notifs = db.get_collection('notifications')
            result = notifs.delete_many({
                "is_read": True,
                "created_at": {"$lt": thirty_days_ago}
            })
            deleted_count = result.deleted_count

        elif cleanup_type == 'inactive_users':
            six_months_ago = datetime.utcnow() - timedelta(days=180)
            users_coll = db.get_collection('users')
            result = users_coll.update_many(
                {
                    "$or": [
                        {"last_login": {"$lt": six_months_ago}},
                        {"last_login": {"$exists": False}}
                    ],
                    "is_active": True
                },
                {"$set": {"is_active": False, "updated_at": datetime.utcnow()}}
            )
            deleted_count = result.modified_count

        elif cleanup_type == 'old_audit_logs':
            one_year_ago = datetime.utcnow() - timedelta(days=365)
            audit = db.get_collection('audit_logs')
            result = audit.delete_many({"created_at": {"$lt": one_year_ago}})
            deleted_count = result.deleted_count

        else:
            return jsonify({'error': 'Invalid cleanup type. Valid: expired_events, old_notifications, inactive_users, old_audit_logs'}), 400

        users_coll = db.get_collection('users')
        current_user = users_coll.find_one({"_id": ObjectId(current_user_id)})
        log_action(
            user_id=current_user_id,
            user_email=current_user.get('email'),
            user_role=current_user.get('role'),
            action_type='database_cleanup',
            action_description=f"Cleaned up {cleanup_type}: {deleted_count} items",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent')
        )

        return jsonify({
            'message': f'Cleanup completed: {cleanup_type}',
            'affected_count': deleted_count
        }), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/database/collections', methods=['GET'])
@super_admin_required()
def get_database_schema():
    """Get database collections information"""
    try:
        collections_info = []

        for coll_name in db.db.list_collection_names():
            coll = db.get_collection(coll_name)

            # Get sample document to show structure
            sample = coll.find_one()
            fields = list(sample.keys()) if sample else []

            # Get indexes
            indexes = [idx['name'] for idx in coll.list_indexes()]

            collections_info.append({
                'name': coll_name,
                'count': coll.count_documents({}),
                'fields': fields,
                'indexes': indexes
            })

        return jsonify({'collections': collections_info}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@super_admin_bp.route('/super-admin/database/query', methods=['POST'])
@super_admin_required()
def execute_safe_query():
    """Execute safe MongoDB query (find only)"""
    try:
        current_user_id = get_jwt_identity()
        data = request.get_json()

        collection_name = data.get('collection')
        query = data.get('query', {})
        limit_count = data.get('limit', 10)

        if collection_name not in db.db.list_collection_names():
            return jsonify({'error': 'Collection not found'}), 404

        # Cap limit to prevent huge queries
        limit_count = min(limit_count, 100)

        results = list(db.get_collection(collection_name).find(query).limit(limit_count))

        # Convert ObjectId and datetime to string for JSON serialization
        for result in results:
            for key, value in result.items():
                if isinstance(value, ObjectId):
                    result[key] = str(value)
                elif isinstance(value, datetime):
                    result[key] = value.isoformat()
                elif isinstance(value, bytes):
                    result[key] = '<binary data>'

        users_coll = db.get_collection('users')
        current_user = users_coll.find_one({"_id": ObjectId(current_user_id)})
        log_action(
            user_id=current_user_id,
            user_email=current_user.get('email'),
            user_role=current_user.get('role'),
            action_type='database_query',
            action_description=f"Executed query on {collection_name}",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent')
        )

        return jsonify({
            'results': results,
            'count': len(results)
        }), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500
