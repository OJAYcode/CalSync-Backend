# CalSync MongoDB Migration Guide

## ✅ Migration Status: COMPLETE! 🎉

### All Core Files Successfully Migrated:

1. ✅ `requirements.txt` - MongoDB dependencies (pymongo 4.6.1, bcrypt 4.1.2, pytz 2024.1)
2. ✅ `database.py` - Complete MongoDB connection with indexes and defaults
3. ✅ `users.py` - Full MongoDB user model with bcrypt authentication
4. ✅ `events.py` - MongoDB event model with aggregation pipelines
5. ✅ `app.py` - **ALL routes converted to MongoDB** (20 replacements applied)
6. ✅ `notification_service.py` - Already using MongoDB
7. ✅ `bulletproof_user_system.py` - Already using MongoDB
8. ✅ `auto_cleanup_events.py` - Already using MongoDB
9. ✅ `config.env` - MongoDB configuration added

---

## 📋 Installation & Setup

### 1. Install MongoDB

```powershell
# Download and install MongoDB Community Server from:
# https://www.mongodb.com/try/download/community

# Or using Chocolatey:
choco install mongodb

# Start MongoDB service:
net start MongoDB
```

### 2. Install Python Dependencies

```powershell
pip install -r requirements.txt
```

### 3. Configure MongoDB Connection

Edit `config.env`:

```
MONGODB_URI=mongodb://localhost:27017/
MONGODB_NAME=calsync_db
```

### 4. Initialize Database

```powershell
python database.py
```

This will:

- Create MongoDB collections with indexes
- Insert default departments (Engineering, HR, Marketing, Sales)
- Verify connection

### 5. Start the Application

```powershell
python app.py
```

---

## 🔄 Database Schema Changes

### Collections Structure

#### 1. **users** Collection

```javascript
{
  _id: ObjectId,
  email: String (unique index),
  password: String (bcrypt hashed),
  first_name: String,
  last_name: String,
  role: String,
  department_id: ObjectId,
  fcm_token: String,
  created_at: DateTime,
  updated_at: DateTime
}
```

#### 2. **events** Collection

```javascript
{
  _id: ObjectId,
  title: String,
  description: String,
  event_datetime: ISODate,
  location: String,
  department_id: ObjectId,
  created_by: ObjectId,
  created_at: DateTime,
  updated_at: DateTime
}
```

#### 3. **notifications** Collection

```javascript
{
  _id: ObjectId,
  user_id: ObjectId,
  event_id: ObjectId,
  title: String,
  message: String,
  notification_type: String,
  scheduled_for: String,
  is_read: Boolean,
  is_sent: Boolean,
  sent_at: DateTime,
  created_at: DateTime
}
```

#### 4. **departments** Collection

```javascript
{
  _id: ObjectId,
  name: String (unique),
  description: String,
  created_at: DateTime
}
```

#### 5. **department_feeds** Collection

```javascript
{
  _id: ObjectId,
  feed_url: String,
  department_id: ObjectId,
  created_by: ObjectId,
  created_at: DateTime
}
```

#### 6. **user_device_tokens** Collection

```javascript
{
  _id: ObjectId,
  user_id: ObjectId,
  token: String,
  created_at: DateTime,
  updated_at: DateTime
}
```

---

## 🗂️ MongoDB vs SQLite Comparison

### Key Differences

| Operation       | SQLite                                    | MongoDB                                         |
| --------------- | ----------------------------------------- | ----------------------------------------------- |
| **Connection**  | `conn = db.get_connection()`              | `collection = db.get_collection('name')`        |
| **Insert**      | `cursor.execute('INSERT INTO ...')`       | `collection.insert_one({...})`                  |
| **Query**       | `cursor.execute('SELECT * FROM ...')`     | `collection.find({...})`                        |
| **Update**      | `cursor.execute('UPDATE ... SET ...')`    | `collection.update_one({...}, {'$set': {...}})` |
| **Delete**      | `cursor.execute('DELETE FROM ...')`       | `collection.delete_one({...})`                  |
| **Join**        | `JOIN users ON events.user_id = users.id` | Aggregation with `$lookup`                      |
| **Primary Key** | `INTEGER PRIMARY KEY`                     | `ObjectId('...')`                               |
| **Commit**      | `conn.commit()`                           | _Auto-committed_                                |
| **Close**       | `conn.close()`                            | _Handled by connection pool_                    |

---

## 📝 Migration Details

### app.py Conversion Summary

**20 successful replacements across 5 batches:**

#### Part 1: Core Operations (7 replacements)

- ✅ Removed `import sqlite3`, added `from bson import ObjectId`
- ✅ `create_notifications_for_event()` - MongoDB insert_one
- ✅ `create_event()` debugging - users query
- ✅ `delete_event()` permission check - events query
- ✅ `list_departments()` - find with sort
- ✅ `add_department()` - insert_one
- ✅ `delete_department()` - delete_one with ObjectId

#### Part 2: Department Feeds & Health (5 replacements)

- ✅ `list_department_feeds()` - find with filter
- ✅ `create_department_feed()` - insert_one
- ✅ `delete_department_feed()` - delete_one
- ✅ `health_check()` - count_documents, returns 'mongodb'
- ✅ Removed SQLite table creation functions

#### Part 3: Notifications (4 replacements)

- ✅ `get_notifications()` - aggregation with $lookup
- ✅ `mark_notification_read()` - update_one
- ✅ `mark_all_notifications_read()` - update_many
- ✅ `get_unread_notifications_count()` - count_documents

#### Part 4: Device Tokens & Tests (4 replacements)

- ✅ `update_device_token()` - update_one on users
- ✅ `update_fcm_token()` - upsert on device_tokens
- ✅ `test_notifications()` - insert_one notification
- ✅ `test_push_notification()` - find on device_tokens

#### Part 5: Background Scheduler (1 replacement)

- ✅ `send_due_notifications()` - aggregation pipeline with $lookup join

---

## ⚠️ Remaining SQLite Files

The following utility/test scripts still use SQLite:

- `password_persistence.py`
- `scripts/migrate_database.py`
- `scripts/persistent_user_backup.py`
- `test_dept_feeds.py`
- `test_auto_cleanup.py`
- `restore_user_access.py`
- `quick_fix_login.py`
- `delete_users_simple.py`
- `debug_events.py`
- `create_test_events.py`
- `create_sqlite_db.py`
- `clear_all_users.py`
- `check_users.py`
- `check_events.py`
- `check_and_delete_users.py`

**Note:** These are utility scripts and can be rewritten if needed, but the core application is fully migrated.

---

## 🧪 Testing the Migration

### 1. Test User Registration

```bash
curl -X POST http://localhost:5000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "password": "Password123!",
    "first_name": "Test",
    "last_name": "User"
  }'
```

### 2. Test User Login

```bash
curl -X POST http://localhost:5000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "password": "Password123!"
  }'
```

### 3. Test Event Creation

```bash
curl -X POST http://localhost:5000/api/events \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -d '{
    "title": "Team Meeting",
    "description": "Weekly sync",
    "event_datetime": "2025-02-01T10:00:00",
    "location": "Conference Room A"
  }'
```

### 4. Verify MongoDB Data

```bash
# Connect to MongoDB shell
mongosh

# Switch to database
use calsync_db

# Check collections
show collections

# View users
db.users.find().pretty()

# View events
db.events.find().pretty()
```

---

## 🚀 Next Steps

1. **Data Migration:** If you have existing SQLite data, create a migration script to import into MongoDB
2. **Update Scripts:** Convert remaining utility scripts to MongoDB if needed
3. **Performance Testing:** Test application performance with MongoDB
4. **Backup Strategy:** Set up MongoDB backups using `mongodump`/`mongorestore`
5. **Production Deployment:** Configure MongoDB Atlas or production MongoDB instance

---

## 📚 Resources

- [MongoDB Python Driver (PyMongo)](https://pymongo.readthedocs.io/)
- [MongoDB Aggregation Pipeline](https://www.mongodb.com/docs/manual/core/aggregation-pipeline/)
- [MongoDB ObjectId](https://www.mongodb.com/docs/manual/reference/method/ObjectId/)
- [MongoDB Best Practices](https://www.mongodb.com/docs/manual/administration/production-notes/)

---

**Migration completed successfully!** 🎉
All core application files now use MongoDB instead of SQLite.
