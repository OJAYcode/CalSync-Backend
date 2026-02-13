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
                     location=None, event_type='event'):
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
            if match_stage:
                pipeline.append({"$match": match_stage})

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
                    "start_datetime_utc": event['start_datetime'],
                    "end_datetime_utc": event['end_datetime'],
                    "timezone": event_timezone,
                    "created_by": str(event['created_by']) if event.get('created_by') else None,
                    "created_at": event.get('created_at'),
                    "creator_name": f"{creator.get('first_name', '')} {creator.get('last_name', '')}".strip() if creator else None,
                    "creator_email": creator.get('email'),
                    "invited_users": event.get('invited_users', 'all'),
                    "department_id": event.get('department_id'),
                    "meeting_id": event.get('meeting_id'),
                    "location": event.get('location', ''),
                    "event_type": event.get('event_type', 'event')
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
                    "created_by": str(event['created_by']) if event.get('created_by') else None,
                    "created_at": event.get('created_at'),
                    "creator_name": f"{creator.get('first_name', '')} {creator.get('last_name', '')}".strip() if creator else None,
                    "creator_email": creator.get('email'),
                    "invited_users": event.get('invited_users', 'all'),
                    "department_id": event.get('department_id'),
                    "meeting_id": event.get('meeting_id'),
                    "location": event.get('location', ''),
                    "event_type": event.get('event_type', 'event')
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

# Global event model instance
event_model = Event()
