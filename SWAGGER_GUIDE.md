# CalSync API - Swagger Documentation Guide

## 🎯 Overview

Swagger UI has been integrated into CalSync backend to provide interactive API documentation. This allows you to:
- View all available API endpoints
- Test endpoints directly from the browser
- See request/response schemas
- Understand authentication requirements
- Export API specifications

---

## 🚀 Accessing Swagger UI

### 1. Start the Application
```powershell
python app.py
```

### 2. Open Swagger UI in Browser
```
http://localhost:5000/apidocs/
```

### 3. Access API Specification (JSON)
```
http://localhost:5000/apispec.json
```

---

## 📚 API Documentation Sections

### Authentication Endpoints
**Tag: Authentication**
- `POST /auth/signup` - Register a new user
- `POST /auth/login` - Login and receive JWT token
- `POST /auth/logout` - Logout (client-side token removal)

### Event Endpoints
**Tag: Events**
- `GET /events` - Get all events (with optional timezone)
- `POST /events` - Create new event (requires authentication)
- `GET /events/<event_id>` - Get specific event details
- `DELETE /events/<event_id>` - Delete event (requires authentication)

### Department Endpoints
**Tag: Departments**
- `GET /departments` - List all departments
- `POST /departments` - Add new department (admin only)
- `DELETE /departments/<dept_id>` - Delete department (admin only)

### Notification Endpoints
**Tag: Notifications**
- `GET /notifications` - Get user notifications (requires authentication)
- `PUT /notifications/<notif_id>/read` - Mark notification as read
- `PUT /notifications/read-all` - Mark all notifications as read
- `GET /notifications/unread-count` - Get unread notification count

### Health Check
**Tag: Health**
- `GET /health` - Check API and database health

---

## 🔐 Authentication Flow

### Step 1: Register a New User
1. Expand `POST /auth/signup`
2. Click "Try it out"
3. Fill in the request body:
```json
{
  "email": "john.doe@example.com",
  "password": "SecurePassword123!",
  "first_name": "John",
  "last_name": "Doe",
  "role": "employee"
}
```
4. Click "Execute"
5. Verify response: `201 Created`

### Step 2: Login to Get JWT Token
1. Expand `POST /auth/login`
2. Click "Try it out"
3. Fill in credentials:
```json
{
  "email": "john.doe@example.com",
  "password": "SecurePassword123!"
}
```
4. Click "Execute"
5. **Copy the `token` from the response**

### Step 3: Authorize Swagger for Protected Endpoints
1. Click the **"Authorize"** button at the top right (🔓 icon)
2. In the "Bearer" field, enter: `Bearer YOUR_JWT_TOKEN`
   - Example: `Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...`
3. Click "Authorize"
4. Click "Close"

Now all endpoints marked with 🔒 (lock icon) will include your authentication token!

---

## 🧪 Testing Endpoints

### Example 1: Create an Event (Authenticated)
**Prerequisites:** Must be logged in and authorized

1. Expand `POST /events`
2. Click "Try it out"
3. Fill in event details:
```json
{
  "title": "Team Meeting",
  "description": "Weekly sync meeting",
  "start_datetime": "2026-02-15T10:00:00",
  "end_datetime": "2026-02-15T11:00:00",
  "location": "Conference Room A",
  "timezone": "America/New_York"
}
```
4. Click "Execute"
5. Check response: Should return `201 Created` with event ID

### Example 2: Get All Events
1. Expand `GET /events`
2. Click "Try it out"
3. (Optional) Enter timezone: `America/New_York`
4. Click "Execute"
5. View list of events in the response

### Example 3: Get User Notifications (Authenticated)
**Prerequisites:** Must be logged in and authorized

1. Expand `GET /notifications`
2. Click "Try it out"
3. Click "Execute"
4. View your notifications in the response

### Example 4: Health Check
1. Expand `GET /health`
2. Click "Try it out"
3. Click "Execute"
4. Verify database connection and service status

---

## 📋 Request/Response Examples

### Successful Signup Response
```json
{
  "message": "User created successfully"
}
```

### Successful Login Response
```json
{
  "message": "Login successful",
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJmcmVzaCI6ZmFsc2UsImlhdCI6MTcwOTI5...",
  "user": {
    "id": "507f1f77bcf86cd799439011",
    "email": "john.doe@example.com",
    "first_name": "John",
    "last_name": "Doe",
    "role": "employee"
  }
}
```

### Successful Event Creation Response
```json
{
  "message": "Event created successfully",
  "event_id": "507f1f77bcf86cd799439012"
}
```

### Error Response (400 Bad Request)
```json
{
  "error": "Missing required field: title"
}
```

### Error Response (401 Unauthorized)
```json
{
  "error": "Token has expired"
}
```

---

## 🔧 Configuration Details

### Swagger Configuration Location
File: `app.py` (lines ~100-150)

```python
swagger_config = {
    "specs_route": "/apidocs/"  # Swagger UI URL
}

swagger_template = {
    "swagger": "2.0",
    "info": {
        "title": "CalSync API",
        "version": "2.0.0"
    },
    "securityDefinitions": {
        "Bearer": {
            "type": "apiKey",
            "name": "Authorization",
            "in": "header"
        }
    }
}
```

### Customization Options

#### Change Swagger UI URL
```python
swagger_config = {
    "specs_route": "/api-docs/"  # Changed from /apidocs/
}
```

#### Update API Information
```python
swagger_template = {
    "info": {
        "title": "My Custom API",
        "description": "Custom description",
        "version": "3.0.0",
        "contact": {
            "name": "Support Team",
            "email": "support@mycompany.com"
        }
    }
}
```

---

## 📤 Exporting API Specification

### Download OpenAPI Spec (JSON)
```
http://localhost:5000/apispec.json
```

This JSON file can be:
- Imported into Postman
- Used with API gateway tools
- Shared with frontend developers
- Used for automated testing

### Import into Postman
1. Download the JSON from `http://localhost:5000/apispec.json`
2. Open Postman
3. Click "Import" → "Upload Files"
4. Select the downloaded `apispec.json`
5. All endpoints will be imported as a collection

---

## 🎨 Adding Documentation to New Endpoints

When you create new endpoints, add Swagger documentation:

```python
@app.route('/my-endpoint', methods=['POST'])
@jwt_required()
def my_endpoint():
    """
    My Custom Endpoint
    ---
    tags:
      - Custom
    security:
      - Bearer: []
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          properties:
            field_name:
              type: string
              example: "example value"
    responses:
      200:
        description: Success response
        schema:
          type: object
          properties:
            message:
              type: string
      400:
        description: Bad request
    """
    # Your code here
    pass
```

---

## 🛠️ Troubleshooting

### Swagger UI Not Loading
- Check that `flasgger` is installed: `pip install flasgger==0.9.7.1`
- Verify Flask app is running: `python app.py`
- Check console for errors

### Authorization Not Working
- Make sure you copied the entire token (including `Bearer ` prefix)
- Token format: `Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...`
- Tokens expire after 7 days - login again if expired

### Endpoint Not Showing in Swagger
- Check that the endpoint has Swagger docstring
- Restart the Flask application
- Clear browser cache

---

## 📚 Additional Resources

- **Flasgger Documentation:** https://github.com/flasgger/flasgger
- **OpenAPI Specification:** https://swagger.io/specification/
- **Swagger UI Tutorial:** https://swagger.io/docs/open-source-tools/swagger-ui/usage/installation/

---

## 🎯 Quick Start Checklist

- [x] Install dependencies: `pip install -r requirements.txt`
- [x] Start MongoDB: `net start MongoDB`
- [x] Start the app: `python app.py`
- [x] Open Swagger UI: `http://localhost:5000/apidocs/`
- [ ] Register a test user via Swagger
- [ ] Login and copy JWT token
- [ ] Click "Authorize" and paste token
- [ ] Test creating an event
- [ ] Test getting notifications

---

**Happy API Testing!** 🚀
