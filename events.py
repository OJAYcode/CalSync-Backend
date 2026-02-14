#!/usr/bin/env python3
"""
Event Model for MongoDB Calendar App
Handles event creation, retrieval, and management
"""

from database import db
from datetime import datetime
from bson import ObjectId

class Event:
    def __init__(self):
        self.collection = db.get_collection('events')
    
    def create_event(self, title, description, start_datetime, end_datetime, created_by,
                     timezone='UTC', invited_users=None, department_id=None, meeting_id=None,
                     location=None, event_type='event', approval_status='approved',
                     category='other', is_all_day=False, recurrence='none',
                     recurrence_end=None, color=None, is_private=False, meeting_link=None):
        """Create a new event
        
        Args:
            invited_users: list of user-id strings, or 'all' for everyone, or None for
                           creator-only visibility.
            department_id: optional department ObjectId string – if set, all users in
                           that department are automatically invited.
            meeting_id: optional meeting ObjectId string to link a video call.
            event_type: 'event' | 'meeting' (auto-set when meeting_id present).
        """
        try:
            # Convert created_by to ObjectId if it's a string
            if isinstance(created_by, str):
                try:
                    created_by = ObjectId(created_by)
                except Exception:
                    pass

            # Resolve department → user list if a department is specified
            if department_id and not invited_users:
                try:
                    users_col = db.get_collection('users')
                    dept_users = list(users_col.find(
                        {"department": department_id, "is_active": True},
                        {"_id": 1}
                    ))
                    invited_users = [str(u['_id']) for u in dept_users]
                except Exception as e:
                    print(f"⚠️ Could not resolve department users: {e}")

            # Normalise invited_users to a stored list or the string "all"
            if invited_users == 'all':
                stored_invited = 'all'
            elif isinstance(invited_users, list) and len(invited_users) > 0:
                stored_invited = invited_users          # list of user-id strings
            else:
                stored_invited = 'all'                  # default: visible to everyone

            event_data = {
                "title": title.strip(),
                "description": description.strip() if description else "",
                "start_datetime": start_datetime,
                "end_datetime": end_datetime,
                "created_by": created_by,
                "timezone": timezone,
                "invited_users": stored_invited,
                "department_id": department_id,
                "meeting_id": meeting_id,
                "location": location or "",
                "event_type": event_type if meeting_id is None else "meeting",
                "category": category or 'other',
                "is_all_day": bool(is_all_day),
                "recurrence": recurrence or 'none',
                "recurrence_end": recurrence_end,
                "color": color,
                "is_private": bool(is_private),
                "meeting_link": meeting_link,
                "approval_status": approval_status,   # 'approved' | 'pending' | 'rejected'
                "approved_by": None,
                "approved_at": None,
                "rejection_reason": None,
                "created_at": datetime.utcnow(),
                "updated_at": datetime.utcnow()
            }
            
            result = self.collection.insert_one(event_data)
            
            return {
                "success": True,
                "message": "Event created successfully",
                "event_id": str(result.inserted_id)
            }
            
        except Exception as e:
            print(f"Error creating event: {e}")
            return {"success": False, "error": str(e)}
    
    def get_all_events(self, user_timezone='UTC', user_id=None):
        """Get events visible to a specific user (or all events for admins).
        
        Visibility rules:
        - invited_users == 'all' → visible to everyone
        - invited_users is a list → visible only to those user IDs + the creator
        - Admins/super_admins see everything
        """
        try:
            match_stage = {}

            # If a user_id is provided, filter to events they can see
            if user_id:
                uid_str = str(user_id)
                match_stage = {
                    "$or": [
                        {"invited_users": "all"},
                        {"invited_users": uid_str},
                        {"created_by": ObjectId(user_id) if isinstance(user_id, str) else user_id}
                    ]
                }

            # Aggregate events with user information
            pipeline = []
            # Always exclude non-approved events from normal listing
            approval_filter = {"approval_status": {"$ne": "pending"}}
            if match_stage:
                combined = {"$and": [match_stage, approval_filter]}
                pipeline.append({"$match": combined})
            else:
                pipeline.append({"$match": approval_filter})

            pipeline += [
                {
                    "$lookup": {
                        "from": "users",
                        "localField": "created_by",
                        "foreignField": "_id",
                        "as": "creator"
                    }
                },
                {
                    "$unwind": {
                        "path": "$creator",
                        "preserveNullAndEmptyArrays": True
                    }
                },
                {
                    "$sort": {"start_datetime": 1}
                }
            ]
            
            events = list(self.collection.aggregate(pipeline))
            
            # Import timezone utils here to avoid circular imports
            from timezone_utils import timezone_utils
            
            formatted_events = []
            for event in events:
                event_timezone = event.get('timezone', 'UTC')
                
                # Convert UTC times to local timezone
                start_local = timezone_utils.convert_to_local_time(event['start_datetime'], event_timezone)
                end_local = timezone_utils.convert_to_local_time(event['end_datetime'], event_timezone)
                
                creator = event.get('creator', {})
                
                formatted_events.append({
                    "id": str(event['_id']),
                    "title": event['title'],
                    "description": event.get('description', ''),
                    "start_datetime": start_local.isoformat(),
                    "end_datetime": end_local.isoformat(),
                    "start_time": start_local.isoformat(),
                    "end_time": end_local.isoformat(),
                    "start_datetime_utc": event['start_datetime'],
                    "end_datetime_utc": event['end_datetime'],
                    "timezone": event_timezone,
                    "created_by": str(event['created_by']) if event.get('created_by') else None,
                    "created_at": event.get('created_at'),
                    "updated_at": event.get('updated_at'),
                    "creator_name": f"{creator.get('first_name', '')} {creator.get('last_name', '')}".strip() if creator else None,
                    "creator_email": creator.get('email'),
                    "invited_users": event.get('invited_users', 'all'),
                    "attendees": event.get('invited_users', 'all'),
                    "department_id": event.get('department_id'),
                    "meeting_id": event.get('meeting_id'),
                    "location": event.get('location', ''),
                    "event_type": event.get('event_type', 'event'),
                    "category": event.get('category', 'other'),
                    "is_all_day": event.get('is_all_day', False),
                    "recurrence": event.get('recurrence', 'none'),
                    "recurrence_end": event.get('recurrence_end'),
                    "color": event.get('color'),
                    "is_private": event.get('is_private', False),
                    "meeting_link": event.get('meeting_link'),
                    "approval_status": event.get('approval_status', 'approved'),
                    "rejection_reason": event.get('rejection_reason'),
                })
            
            return formatted_events
            
        except Exception as e:
            print(f"Error getting events: {str(e)}")
            return []
    
    def get_event_by_id(self, event_id):
        """Get event by ID"""
        try:
            # Convert string ID to ObjectId if needed
            if isinstance(event_id, str):
                try:
                    event_id = ObjectId(event_id)
                except Exception:
                    pass
            
            # Aggregate to get event with creator info
            pipeline = [
                {"$match": {"_id": event_id}},
                {
                    "$lookup": {
                        "from": "users",
                        "localField": "created_by",
                        "foreignField": "_id",
                        "as": "creator"
                    }
                },
                {
                    "$unwind": {
                        "path": "$creator",
                        "preserveNullAndEmptyArrays": True
                    }
                }
            ]
            
            events = list(self.collection.aggregate(pipeline))
            
            if events:
                event = events[0]
                creator = event.get('creator', {})
                
                return {
                    "id": str(event['_id']),
                    "title": event['title'],
                    "description": event.get('description', ''),
                    "start_datetime": event['start_datetime'],
                    "end_datetime": event['end_datetime'],
                    "start_time": event['start_datetime'],
                    "end_time": event['end_datetime'],
                    "created_by": str(event['created_by']) if event.get('created_by') else None,
                    "created_at": event.get('created_at'),
                    "updated_at": event.get('updated_at'),
                    "creator_name": f"{creator.get('first_name', '')} {creator.get('last_name', '')}".strip() if creator else None,
                    "creator_email": creator.get('email'),
                    "invited_users": event.get('invited_users', 'all'),
                    "attendees": event.get('invited_users', 'all'),
                    "department_id": event.get('department_id'),
                    "meeting_id": event.get('meeting_id'),
                    "location": event.get('location', ''),
                    "event_type": event.get('event_type', 'event'),
                    "category": event.get('category', 'other'),
                    "is_all_day": event.get('is_all_day', False),
                    "recurrence": event.get('recurrence', 'none'),
                    "recurrence_end": event.get('recurrence_end'),
                    "color": event.get('color'),
                    "is_private": event.get('is_private', False),
                    "meeting_link": event.get('meeting_link'),
                    "approval_status": event.get('approval_status', 'approved'),
                    "rejection_reason": event.get('rejection_reason'),
                }
            return None
            
        except Exception as e:
            print(f"Error getting event: {str(e)}")
            return None
    
    def get_events_count(self):
        """Get total number of events"""
        try:
            return self.collection.count_documents({})
        except Exception as e:
            print(f"Error counting events: {str(e)}")
            return 0

    def get_today_events_count(self):
        """Get count of events starting today (UTC)"""
        try:
            today = datetime.utcnow().date()
            # MongoDB date range query
            start_of_day = datetime.combine(today, datetime.min.time())
            end_of_day = datetime.combine(today, datetime.max.time())
            
            count = self.collection.count_documents({
                "start_datetime": {
                    "$gte": start_of_day.isoformat(),
                    "$lte": end_of_day.isoformat()
                }
            })
            
            return count
        except Exception as e:
            print(f"Error counting today's events: {str(e)}")
            return 0

    def delete_event(self, event_id):
        """Delete an event by ID, including related notifications"""
        try:
            # Convert string ID to ObjectId if needed
            if isinstance(event_id, str):
                try:
                    event_id = ObjectId(event_id)
                except Exception:
                    pass
            
            # Delete notifications for this event
            notifications = db.get_collection('notifications')
            notifications.delete_many({"event_id": event_id})
            
            # Delete the event
            result = self.collection.delete_one({"_id": event_id})
            
            return result.deleted_count > 0
            
        except Exception as e:
            print(f"Error deleting event: {str(e)}")
            return False

    def get_pending_events(self):
        """Get all events with approval_status='pending' (for admin review)"""
        try:
            pipeline = [
                {"$match": {"approval_status": "pending"}},
                {
                    "$lookup": {
                        "from": "users",
                        "localField": "created_by",
                        "foreignField": "_id",
                        "as": "creator"
                    }
                },
                {
                    "$unwind": {
                        "path": "$creator",
                        "preserveNullAndEmptyArrays": True
                    }
                },
                {"$sort": {"created_at": -1}}
            ]

            events = list(self.collection.aggregate(pipeline))
            formatted = []
            for event in events:
                creator = event.get('creator', {})
                formatted.append({
                    "id": str(event['_id']),
                    "title": event['title'],
                    "description": event.get('description', ''),
                    "start_datetime": event.get('start_datetime'),
                    "end_datetime": event.get('end_datetime'),
                    "timezone": event.get('timezone', 'UTC'),
                    "created_by": str(event['created_by']) if event.get('created_by') else None,
                    "creator_name": f"{creator.get('first_name', '')} {creator.get('last_name', '')}".strip() if creator else None,
                    "creator_email": creator.get('email'),
                    "invited_users": event.get('invited_users', 'all'),
                    "department_id": event.get('department_id'),
                    "location": event.get('location', ''),
                    "event_type": event.get('event_type', 'event'),
                    "approval_status": event.get('approval_status', 'approved'),
                    "created_at": event.get('created_at'),
                })
            return formatted
        except Exception as e:
            print(f"Error getting pending events: {e}")
            return []

    def approve_event(self, event_id, approved_by):
        """Approve a pending event"""
        try:
            if isinstance(event_id, str):
                event_id = ObjectId(event_id)
            result = self.collection.update_one(
                {"_id": event_id, "approval_status": "pending"},
                {"$set": {
                    "approval_status": "approved",
                    "approved_by": ObjectId(approved_by) if isinstance(approved_by, str) else approved_by,
                    "approved_at": datetime.utcnow(),
                    "updated_at": datetime.utcnow()
                }}
            )
            if result.modified_count > 0:
                return {"success": True, "message": "Event approved successfully"}
            return {"success": False, "error": "Event not found or already processed"}
        except Exception as e:
            print(f"Error approving event: {e}")
            return {"success": False, "error": str(e)}

    def reject_event(self, event_id, rejected_by, reason=None):
        """Reject a pending event"""
        try:
            if isinstance(event_id, str):
                event_id = ObjectId(event_id)
            result = self.collection.update_one(
                {"_id": event_id, "approval_status": "pending"},
                {"$set": {
                    "approval_status": "rejected",
                    "approved_by": ObjectId(rejected_by) if isinstance(rejected_by, str) else rejected_by,
                    "approved_at": datetime.utcnow(),
                    "rejection_reason": reason or "",
                    "updated_at": datetime.utcnow()
                }}
            )
            if result.modified_count > 0:
                return {"success": True, "message": "Event rejected"}
            return {"success": False, "error": "Event not found or already processed"}
        except Exception as e:
            print(f"Error rejecting event: {e}")
            return {"success": False, "error": str(e)}

    def get_my_pending_events(self, user_id):
        """Get pending events created by a specific user"""
        try:
            if isinstance(user_id, str):
                try:
                    user_id = ObjectId(user_id)
                except Exception:
                    pass
            pipeline = [
                {"$match": {"created_by": user_id, "approval_status": "pending"}},
                {"$sort": {"created_at": -1}}
            ]
            events = list(self.collection.aggregate(pipeline))
            formatted = []
            for event in events:
                formatted.append({
                    "id": str(event['_id']),
                    "title": event['title'],
                    "description": event.get('description', ''),
                    "start_datetime": event.get('start_datetime'),
                    "end_datetime": event.get('end_datetime'),
                    "timezone": event.get('timezone', 'UTC'),
                    "location": event.get('location', ''),
                    "event_type": event.get('event_type', 'event'),
                    "approval_status": event.get('approval_status'),
                    "created_at": event.get('created_at'),
                })
            return formatted
        except Exception as e:
            print(f"Error getting user pending events: {e}")
            return []

# Global event model instance
event_model = Event()
