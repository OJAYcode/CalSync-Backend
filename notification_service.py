#!/usr/bin/env python3
"""
New Notification Service for CalSync - MongoDB Version
Handles both push notifications and email notifications
"""

import smtplib
import requests
import json
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta
from database import db
import os
from dotenv import load_dotenv
from timezone_utils import timezone_utils
from bson import ObjectId

# Load environment variables
load_dotenv('config.env')

class NotificationService:
    def __init__(self):
        self.email_enabled = os.getenv('EMAIL_ENABLED', 'false').lower() == 'true'
        self.push_enabled = os.getenv('PUSH_ENABLED', 'false').lower() == 'true'
        
        # Email configuration
        self.smtp_server = os.getenv('SMTP_SERVER', 'smtp.gmail.com')
        self.smtp_port = int(os.getenv('SMTP_PORT', '587'))
        self.email_username = os.getenv('EMAIL_USERNAME', '')
        self.email_password = os.getenv('EMAIL_PASSWORD', '')
        
        # Web Push is handled by push_service.py — no FCM keys needed
        
        print(f"📧 Email notifications: {'✅ Enabled' if self.email_enabled else '❌ Disabled'}")
        print(f"📱 Push notifications: {'✅ Enabled' if self.push_enabled else '❌ Disabled'}")
    
    def create_notification(self, user_id, title, message, notification_type='event_reminder', event_id=None, scheduled_for=None):
        """Create a new notification in the database"""
        try:
            notifications_collection = db.get_collection('notifications')
            
            # Convert IDs to ObjectId if they're strings
            if isinstance(user_id, str):
                try:
                    user_id = ObjectId(user_id)
                except Exception:
                    pass
            
            if isinstance(event_id, str):
                try:
                    event_id = ObjectId(event_id)
                except Exception:
                    pass
            
            notification_data = {
                "user_id": user_id,
                "event_id": event_id,
                "title": title,
                "message": message,
                "notification_type": notification_type,
                "scheduled_for": scheduled_for,
                "is_read": False,
                "is_sent": False,
                "created_at": datetime.utcnow()
            }
            
            result = notifications_collection.insert_one(notification_data)
            notification_id = str(result.inserted_id)
            
            print(f"✅ Created notification {notification_id} for user {user_id}")
            return notification_id
            
        except Exception as e:
            print(f"❌ Error creating notification: {e}")
            return None
    
    def send_push_notification(self, user_ids, title, message, data=None):
        """Send Web Push notifications to user IDs by looking up their subscriptions.
        
        Args:
            user_ids: list of user ObjectIds (or a single ObjectId / string).
            title: notification title.
            message: notification body text.
            data: optional extra payload dict.
        """
        if not self.push_enabled:
            print("⚠️ Push notifications disabled")
            return False
        
        try:
            from push_service import send_push_notification as _push, send_multicast_notification as _multi
        except ImportError:
            print("⚠️ push_service not available")
            return False

        if not user_ids:
            print("⚠️ No user IDs provided for push")
            return False

        # Normalise to list
        if not isinstance(user_ids, list):
            user_ids = [user_ids]
        
        try:
            users_collection = db.get_collection('users')
            device_tokens_collection = db.get_collection('user_device_tokens')

            # Collect all subscriptions for these users
            subscriptions = []
            for uid in user_ids:
                oid = uid
                if isinstance(uid, str):
                    try:
                        oid = ObjectId(uid)
                    except Exception:
                        pass
                
                # Try device_tokens collection first
                sub_docs = list(device_tokens_collection.find({"user_id": oid}))
                for doc in sub_docs:
                    if doc.get('subscription'):
                        subscriptions.append(doc['subscription'])
                
                # Fallback: user document
                user_doc = users_collection.find_one({"_id": oid}, {"push_subscription": 1})
                if user_doc and user_doc.get('push_subscription'):
                    subscriptions.append(user_doc['push_subscription'])
            
            # Deduplicate by endpoint
            seen = set()
            unique = []
            for s in subscriptions:
                ep = s.get('endpoint', '') if isinstance(s, dict) else ''
                if ep and ep not in seen:
                    seen.add(ep)
                    unique.append(s)

            if not unique:
                print("⚠️ No push subscriptions found for the target users")
                return False

            result = _multi(unique, title, message, data)
            return result.get('success_count', 0) > 0
                
        except Exception as e:
            print(f"❌ Error sending push notification: {e}")
            return False
    
    def send_email_notification(self, email, subject, message, html_message=None):
        """Send email notification"""
        if not self.email_enabled or not self.email_username or not self.email_password:
            print("⚠️ Email notifications disabled or not configured")
            return False
        
        try:
            msg = MIMEMultipart('alternative')
            msg['From'] = self.email_username
            msg['To'] = email
            msg['Subject'] = subject
            
            # Add plain text version
            text_part = MIMEText(message, 'plain')
            msg.attach(text_part)
            
            # Add HTML version if provided
            if html_message:
                html_part = MIMEText(html_message, 'html')
                msg.attach(html_part)
            
            # Send email
            with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
                server.starttls()
                server.login(self.email_username, self.email_password)
                server.send_message(msg)
            
            print(f"✅ Email notification sent to {email}")
            return True
            
        except Exception as e:
            print(f"❌ Error sending email notification: {e}")
            return False
    
    def send_event_reminder(self, event_id, reminder_minutes=15):
        """Send event reminder to all users"""
        try:
            events_collection = db.get_collection('events')
            users_collection = db.get_collection('users')
            
            # Convert event_id to ObjectId if it's a string
            if isinstance(event_id, str):
                try:
                    event_id = ObjectId(event_id)
                except Exception:
                    pass
            
            # Get event details
            event = events_collection.find_one({"_id": event_id})
            if not event:
                print(f"❌ Event {event_id} not found")
                return False
            
            event_title = event.get('title', 'Untitled Event')
            event_description = event.get('description', '')
            start_datetime = event.get('start_datetime')
            end_datetime = event.get('end_datetime')
            created_by = event.get('created_by')
            event_timezone = event.get('timezone', 'UTC')
            
            # Get all active users
            users = list(users_collection.find({"is_active": True}))
            
            # Format event time in local timezone
            event_time = timezone_utils.convert_to_local_time(start_datetime, event_timezone)
            reminder_time = event_time - timedelta(minutes=reminder_minutes)
            
            # Create notification for each user
            notified_user_ids = []
            email_users = []
            
            for user in users:
                user_id = user['_id']
                
                # Skip if user created the event
                if user_id == created_by:
                    continue
                
                # Prepare notification content
                title = f"Event Reminder: {event_title}"
                message = f"Hi {user['first_name']}, you have an event '{event_title}' starting in {reminder_minutes} minutes at {event_time.strftime('%I:%M %p')}."
                
                # Create notification in database
                notification_id = self.create_notification(
                    user_id=user_id,
                    title=title,
                    message=message,
                    notification_type='event_reminder',
                    event_id=event_id,
                    scheduled_for=reminder_time.isoformat()
                )
                
                if notification_id:
                    notified_user_ids.append(user_id)
                    
                    # Add to email list
                    email_users.append({
                        'email': user['email'],
                        'name': f"{user['first_name']} {user['last_name']}",
                        'notification_id': notification_id
                    })
            
            # Send push notifications via Web Push
            if notified_user_ids:
                push_success = self.send_push_notification(
                    user_ids=notified_user_ids,
                    title=title,
                    message=message,
                    data={'event_id': str(event_id), 'type': 'event_reminder'}
                )
            else:
                push_success = False
            
            # Send email notifications
            email_success_count = 0
            for user in email_users:
                html_message = f"""
                <html>
                <body>
                    <h2>Event Reminder</h2>
                    <p>Hi {user['name']},</p>
                    <p>You have an upcoming event:</p>
                    <div style="background-color: #f5f5f5; padding: 15px; border-radius: 5px; margin: 10px 0;">
                        <h3>{event_title}</h3>
                        <p><strong>Time:</strong> {event_time.strftime('%B %d, %Y at %I:%M %p')}</p>
                        <p><strong>Duration:</strong> {event_time.strftime('%I:%M %p')} - {datetime.fromisoformat(end_datetime).strftime('%I:%M %p')}</p>
                        {f'<p><strong>Description:</strong> {event_description}</p>' if event_description else ''}
                    </div>
                    <p>This reminder was sent {reminder_minutes} minutes before the event.</p>
                    <p>Best regards,<br>CalSync Team</p>
                </body>
                </html>
                """
                
                if self.send_email_notification(
                    email=user['email'],
                    subject=title,
                    message=message,
                    html_message=html_message
                ):
                    email_success_count += 1
                    self.mark_notification_sent(user['notification_id'])
            
            print(f"✅ Event reminder sent: {len(users)} users notified")
            print(f"   📱 Push: {'✅' if push_success else '❌'}")
            print(f"   📧 Email: {email_success_count}/{len(email_users)} sent")
            
            return True
            
        except Exception as e:
            print(f"❌ Error sending event reminder: {e}")
            return False
    
    def mark_notification_sent(self, notification_id):
        """Mark a notification as sent"""
        try:
            notifications_collection = db.get_collection('notifications')
            
            # Convert notification_id to ObjectId if it's a string
            if isinstance(notification_id, str):
                try:
                    notification_id = ObjectId(notification_id)
                except Exception:
                    pass
            
            notifications_collection.update_one(
                {"_id": notification_id},
                {"$set": {"is_sent": True, "sent_at": datetime.utcnow()}}
            )
        except Exception as e:
            print(f"❌ Error marking notification as sent: {e}")
    
    def send_system_notification(self, title, message, notification_type='system'):
        """Send system notification to all users"""
        try:
            users_collection = db.get_collection('users')
            
            # Get all active users
            users = list(users_collection.find({"is_active": True}))
            
            notified_user_ids = []
            email_users = []
            
            for user in users:
                user_id = user['_id']
                
                # Create notification in database
                notification_id = self.create_notification(
                    user_id=user_id,
                    title=title,
                    message=message,
                    notification_type=notification_type
                )
                
                if notification_id:
                    notified_user_ids.append(user_id)
                    
                    # Add to email list
                    email_users.append({
                        'email': user['email'],
                        'name': f"{user['first_name']} {user['last_name']}",
                        'notification_id': notification_id
                    })
            
            # Send Web Push notifications
            if notified_user_ids:
                self.send_push_notification(
                    user_ids=notified_user_ids,
                    title=title,
                    message=message,
                    data={'type': notification_type}
                )
            
            # Send email notifications
            for user in email_users:
                html_message = f"""
                <html>
                <body>
                    <h2>{title}</h2>
                    <p>Hi {user['name']},</p>
                    <p>{message}</p>
                    <p>Best regards,<br>CalSync Team</p>
                </body>
                </html>
                """
                
                if self.send_email_notification(
                    email=user['email'],
                    subject=title,
                    message=message,
                    html_message=html_message
                ):
                    self.mark_notification_sent(user['notification_id'])
            
            print(f"✅ System notification sent to {len(users)} users")
            return True
            
        except Exception as e:
            print(f"❌ Error sending system notification: {e}")
            return False

# Global notification service instance
notification_service = NotificationService()
