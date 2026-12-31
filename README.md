# Real-Time Chat Platform

A FastAPI-based chat platform with WebSocket support for 1:1 and group messaging, featuring presence indicators, typing notifications, read receipts, and message history.

## Problem Statement

Modern applications need real-time communication capabilities, but building a scalable chat system from scratch requires expertise in WebSockets, database design, and message broadcasting. Existing solutions are often either too complex or lack essential features like read receipts and typing indicators.

## Motivation

This project provides a production-ready foundation for building real-time chat features into applications. It demonstrates best practices for FastAPI, WebSocket management, and database integration with SQLAlchemy and PostgreSQL.

## Features

- **1:1 and Group Messaging**: Create private conversations with one user or unlimited group members
- **Typing Indicators**: Real-time "user is typing..." notifications
- **Presence System**: Online/offline status with automatic updates
- **Read Receipts**: Track which users have read each message
- **Message History**: Full message history with pagination
- **User Blocking**: Block users to prevent contact
- **User Reporting**: Report inappropriate users
- **Edit/Delete Messages**: Users can edit or delete their own messages (soft delete with "[deleted]" placeholder)

## Tech Stack

| Layer | Technology |
|-------|------------|
| Backend | FastAPI |
| Real-time | WebSockets |
| Database | SQLAlchemy 2.0 (PostgreSQL/SQLite) |
| Database Driver | psycopg2-binary (PostgreSQL only) |
| Caching/PubSub | Redis (configured, not active for broadcast) |
| Authentication | JWT (python-jose) |
| Password Hashing | bcrypt (passlib) |
| Testing | pytest, httpx |
| ASGI Server | uvicorn |

## Architecture Overview

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'primaryColor': '#1e293b', 'edgeLabelBackground': '#3b82f6', 'fontFamily': 'sans-serif' }}}%>

flowchart TB
    subgraph Client["Client (Browser/Mobile)"]
        direction LR
        WS[WebSocket Connection]
        REST[REST API Calls]
    end

    subgraph App["FastAPI Application"]
        direction LR
        Auth[Auth & Users API]
        Conv[Conversations & Messages API]
        WSHandler[WebSocket Handler]
    end

    subgraph DB_Redis["Database / Redis"]
        direction LR
        PG[PostgreSQL<br/>(users, conversations, messages)]
        Redis[(Redis<br/>(presence tracking))]
    end

    subgraph Connection["Connection Manager (in-process)"]
        direction LR
        Conn[WebSocket Registry]
    end

    %% Client connections
    WS -->|WebSocket| Conn
    REST -->|HTTP| Auth
    REST -->|HTTP| Conv

    %% App routing
    Auth <-->|API Routes| App
    Conv <-->|API Routes| App
    WSHandler <-->|WebSocket| App

    %% DB connections
    App -->|SQLAlchemy ORM| PG
    App -->|Cache/Broadcast| Redis

    %% Presence broadcasting
    Conn -->|Broadcast/Unicast| WS
    Redis -.->|Pub/Sub (not currently active)| Conn
```

### Data Flow

1. Client opens WebSocket connection with JWT token via `ws://localhost:8000/ws?token=<jwt>`
2. Connection manager registers the websocket to the user in-process
3. REST API handles user authentication, conversation management, and message persistence via PostgreSQL
4. WebSocket broadcasts messages, typing indicators, and presence to connected online users
5. Redis is configured in `config.py` but is **not currently used for message broadcast** — connections are in-process/single-worker only

**Note:** The ConnectionManager uses in-process memory only. Multi-worker deployments require Redis Pub/Sub integration, which is not currently implemented.

## Project Structure

```
realtime-chat-platform/
├── app/
│   ├── api/v1/              # REST and WebSocket route handlers
│   │   ├── auth.py          # Authentication endpoints
│   │   ├── conversations.py # Conversation & message endpoints
│   │   ├── users.py         # User management endpoints
│   │   └── websocket.py     # WebSocket connection handler
│   ├── core/
│   │   ├── config.py        # Application settings (pydantic-settings)
│   │   └── security.py      # JWT and password utilities
│   ├── db/
│   │   └── session.py       # SQLAlchemy engine & session
│   ├── models/              # SQLAlchemy ORM models
│   │   ├── chat.py          # Conversation, Message, Report models
│   │   └── user.py          # User, BlockedUser models
│   ├── schemas/             # Pydantic request/response schemas
│   │   ├── chat.py
│   │   └── user.py
│   ├── services/
│   │   └── connection_manager.py  # WebSocket connection registry
│   └── main.py              # FastAPI app factory
├── tests/                   # Pytest test suite
│   ├── conftest.py          # Test fixtures and overrides
│   ├── test_auth.py
│   ├── test_conversations.py
│   └── test_websocket.py
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
├── LICENSE
├── SECURITY.md
├── CONTRIBUTING.md
└── README.md
```

## Prerequisites

- Python 3.12+
- PostgreSQL 16+ (or SQLite for development)
- Redis 7+
- Docker & Docker Compose (optional)

## Installation

### Local Development

```bash
# Clone the repository
git clone <repository-url>
cd realtime-chat-platform

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Set up environment variables
cp .env.example .env
# Edit .env with your configuration
```

### Environment Configuration

Create a `.env` file based on `.env.example`:

```env
# Application
APP_NAME=realtime-chat-platform
APP_ENV=dev
SECRET_KEY=your-secret-key-change-in-production
ACCESS_TOKEN_EXPIRE_MINUTES=60

# Database (PostgreSQL or SQLite)
DATABASE_URL=postgresql://user:password@localhost:5432/chat_db
# For development: DATABASE_URL=sqlite:///./chat.db

# Redis
REDIS_URL=redis://localhost:6379/0

# Rate limiting
RATE_LIMIT_PER_MINUTE=60
```

### Database Setup

For PostgreSQL:

```bash
# Create database and user
sudo -u postgres psql -c "CREATE USER chat WITH PASSWORD 'chat';"
sudo -u postgres psql -c "CREATE DATABASE chat OWNER chat;"

# Or using docker-compose (recommended)
docker compose up -d db redis
```

The application will automatically create tables on startup using SQLAlchemy's `Base.metadata.create_all()`.

## Running the Application

### Using Uvicorn (Development)

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The API documentation is available at:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

### Health Check

```bash
curl http://localhost:8000/health
# Response: {"status": "ok"}
```

## API Documentation

### REST Endpoints

All REST endpoints are under `/api/v1` and require JWT authentication via the `token` query parameter (or `Authorization: Bearer <token>` header).

#### Authentication

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/auth/register` | Register new user |
| POST | `/api/v1/auth/login` | Authenticate and receive token |

##### Register
```http
POST /api/v1/auth/register
Content-Type: application/json

{"email": "user@example.com", "username": "username", "password": "password123"}
```

Response: `201 Created`
```json
{
  "id": "uuid",
  "email": "user@example.com",
  "username": "username",
  "is_online": false
}
```

##### Login
```http
POST /api/v1/auth/login
Content-Type: application/json

{"email": "user@example.com", "password": "password123"}
```

Response: `200 OK`
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer"
}
```

#### Users

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/users/me` | Get current user profile |
| GET | `/api/v1/users/search` | Search users by username |
| POST | `/api/v1/users/block/{user_id}` | Block a user |
| POST | `/api/v1/users/report/{user_id}` | Report a user |

##### Get Current User
```http
GET /api/v1/users/me?token=<jwt_token>
```

Response: `200 OK`
```json
{
  "id": "uuid",
  "email": "user@example.com",
  "username": "username",
  "is_online": true
}
```

##### Search Users
```http
GET /api/v1/users/search?token=<jwt_token>&q=username
```

Response: `200 OK`
```json
[{"id": "uuid", "email": "user@example.com", "username": "username", "is_online": true}]
```

#### Conversations

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/conversations` | Create new conversation |
| GET | `/api/v1/conversations` | List user's conversations |
| POST | `/api/v1/conversations/{conv_id}/members/{user_id}` | Add member to group |
| DELETE | `/api/v1/conversations/{conv_id}/members/{user_id}` | Remove member from group |
| POST | `/api/v1/conversations/{conv_id}/messages` | Send message |
| GET | `/api/v1/conversations/{conv_id}/messages` | List messages (paginated) |
| PATCH | `/api/v1/conversations/{conv_id}/messages/{msg_id}` | Edit message |
| DELETE | `/api/v1/conversations/{conv_id}/messages/{msg_id}` | Delete message |
| POST | `/api/v1/conversations/{conv_id}/messages/{msg_id}/read` | Mark message as read |

##### Create Conversation
```http
POST /api/v1/conversations?token=<jwt_token>
Content-Type: application/json

{"is_group": true, "name": "Group Chat", "member_ids": ["user_uuid_1", "user_uuid_2"]}
```

Response: `201 Created`
```json
{
  "id": "conversation_uuid",
  "is_group": true,
  "name": "Group Chat"
}
```

##### Send Message
```http
POST /api/v1/conversations/{conv_id}/messages?token=<jwt_token>
Content-Type: application/json

{"content": "Hello, world!"}
```

Response: `201 Created`
```json
{
  "id": "message_uuid",
  "conversation_id": "conv_uuid",
  "sender_id": "user_uuid",
  "content": "Hello, world!",
  "edited": false,
  "deleted": false,
  "created_at": "2024-01-15T10:30:00.000000+00:00",
  "read_by": []
}
```

### WebSocket Events

The WebSocket endpoint is at `/ws?token=<jwt_token>`.

#### Client-to-Server Events

| Event Type | Payload | Description |
|------------|---------|-------------|
| `message` | `{"type": "message", "conversation_id": "uuid", "content": "text", "client_id": "string"}` | Send a new message |
| `typing` | `{"type": "typing", "conversation_id": "uuid"}` | Notify typing status |
| `read` | `{"type": "read", "message_id": "uuid"}` | Mark message as read |
| `ping` | `{"type": "ping"}` | Keep connection alive |

#### Server-to-Client Events

| Event Type | Payload | Description |
|------------|---------|-------------|
| `ack` | `{"type": "ack", "client_id": "string", "message_id": "uuid"}` | Message received confirmation |
| `message` | `{"type": "message", "client_id": "string", "message": {...}}` | New message from another user |
| `typing` | `{"type": "typing", "conversation_id": "uuid", "user_id": "uuid"}` | User is typing |
| `read` | `{"type": "read", "message_id": "uuid", "user_id": "uuid"}` | User read the message |
| `presence` | `{"type": "presence", "user_id": "uuid", "status": "online\|offline"}` | User presence change |
| `pong` | `{"type": "pong"}` | Ping response |
| `error` | `{"type": "error", "detail": "string"}` | Error notification |

#### Example WebSocket Interaction

```javascript
const ws = new WebSocket('ws://localhost:8000/ws?token=' + jwtToken);

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  switch (data.type) {
    case 'message':
      console.log('New message:', data.message);
      break;
    case 'typing':
      console.log('User is typing:', data.user_id);
      break;
    case 'presence':
      console.log('User status:', data.user_id, data.status);
      break;
  }
};

// Send a message
ws.send(JSON.stringify({
  type: 'message',
  conversation_id: 'conv-uuid',
  content: 'Hello!',
  client_id: 'client-123'
}));
```

## Testing

The test suite uses an in-memory SQLite database and does not require a running PostgreSQL or Redis instance.

```bash
# Run all tests
pytest -v

# Run with coverage
pytest --cov=app --cov-report=term-missing

# Run specific test file
pytest tests/test_auth.py -v
```

Test Results:

All 14 tests pass:
- Auth: register, duplicate register, login with invalid credentials (3 tests)
- Conversations: 1:1 messaging, authorization for non-members, user search (3 tests)
- Security: secret key validation, input validation, deleted message hiding, input sanitization (6 tests)
- WebSocket: connect+message flow, unauthorized connection rejection (2 tests)

## CI/CD

This project uses GitHub Actions for continuous integration. The pipeline runs on:
- `main` and `develop` branches
- Pull requests to `main` and `develop`

### CI Jobs

| Job | Description |
|-----|-------------|
| lint | Runs ruff linting and mypy type checking |
| test | Executes the test suite with pytest |
| build | Builds the Docker image |
| audit | Checks dependencies for security vulnerabilities |

### Running CI Locally

```bash
# Run linting
ruff check app/

# Run type checking
mypy app/ --ignore-missing-imports

# Run tests
python -m pytest tests/ -v

# Build Docker image
docker build -t realtime-chat-platform .
```

## Docker Instructions

### Build and Run

```bash
# Build and start all services
docker compose up --build

# Or run in detached mode
docker compose up -d --build
```

### Services

| Service | Port | Description |
|---------|------|-------------|
| `db` | 5432 | PostgreSQL database |
| `redis` | 6379 | Redis server |
| `api` | 8000 | FastAPI application |

### Docker Compose Configuration

```yaml
services:
  db:
    image: postgres:16
    environment:
      POSTGRES_USER: chat
      POSTGRES_PASSWORD: chat
      POSTGRES_DB: chat
    ports: ["5432:5432"]
    volumes: [pgdata:/var/lib/postgresql/data]

  redis:
    image: redis:7-alpine
    ports: ["6379:6379"]

  api:
    build: .
    ports: ["8000:8000"]
    environment:
      DATABASE_URL: postgresql://chat:chat@db:5432/chat
      REDIS_URL: redis://redis:6379/0
      SECRET_KEY: change-me
    depends_on: [db, redis]

volumes:
  pgdata:
```

### Stop Services

```bash
docker compose down
# With volume cleanup
docker compose down -v
```

## Deployment Guide

### Single-Worker Constraint

**Important**: This application's `ConnectionManager` is designed for single-process deployments. The in-memory connection registry does not support multi-worker setups without Redis Pub/Sub integration.

For production deployments:
1. Use a single uvicorn worker, or
2. Implement Redis Pub/Sub in the `ConnectionManager` for multi-worker support

### Production Configuration

```bash
# Set production environment
export APP_ENV=production

# Use a strong secret key
export SECRET_KEY=$(python -c 'import secrets; print(secrets.token_urlsafe(32))')

# Run with gunicorn + uvicorn workers
gunicorn app.main:app -w 1 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000
```

### Environmental Variables for Production

| Variable | Required | Description |
|----------|----------|-------------|
| `SECRET_KEY` | Yes | Strong random string for JWT signing |
| `DATABASE_URL` | Yes | PostgreSQL connection URL |
| `REDIS_URL` | Yes | Redis connection URL |
| `APP_ENV` | No | Set to "production" |

## Known Limitations

1. **Single-Worker Only**: The `ConnectionManager` uses in-process memory to track WebSocket connections. Multi-worker deployments require Redis Pub/Sub implementation.

2. **No Live Integration Tests**: The test suite uses an in-memory SQLite database and does not include integration tests against live PostgreSQL/Redis instances.

3. **Rate Limiting Not Enforced**: The `RATE_LIMIT_PER_MINUTE` configuration exists but is not implemented in the application logic.

4. **No Message Search**: Message history can only be fetched chronologically, not by content.

5. **Basic Authorization**: Conversation membership is the only authorization check; there's no role-based access control beyond admin/member distinction.

## Future Roadmap

- [ ] Redis Pub/Sub integration for multi-worker WebSocket broadcasting
- [ ] Rate limiting middleware implementation
- [ ] Message search with full-text indexing
- [ ] Media/file attachments support
- [ ] End-to-end encryption
- [ ] Push notifications for offline users
- [ ] Group admin roles (moderator, admin)
- [ ] Message reactions
- [ ] Integration tests with live PostgreSQL/Redis

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development guidelines.

## License

MIT License - see [LICENSE](LICENSE) for details.

---

For security vulnerabilities, please read [SECURITY.md](SECURITY.md).