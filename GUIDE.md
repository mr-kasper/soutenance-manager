# 🎓 Soutenance Manager - Project Guide

Welcome to the **Soutenance Manager** project. This application is designed to streamline the management of thesis defenses (soutenances), from student submission to professor evaluation and AI-assisted report analysis.

---

## � Prerequisites

Before you begin, ensure you have installed:
- **Docker Desktop** (Windows/Mac) or Docker Engine (Linux)
- **Docker Compose** (usually included with Docker Desktop)

---

## 🚀 Complete Setup Guide

### Step 1: Extract and Navigate to Project

1. Extract the project zip file
2. Open a terminal/PowerShell in the project root directory: `soutenance-manager/`

### Step 2: Configure Environment Variables

**Important:** You need to configure the backend environment file.

#### Option A: Quick Start (Default Configuration)
Copy the example file and use default values:

**Windows (PowerShell):**
```powershell
Copy-Item backend\.env.example backend\.env
```

**Linux/Mac:**
```bash
cp backend/.env.example backend/.env
```

#### Option B: Custom Configuration
1. Copy `backend/.env.example` to `backend/.env`
2. Open `backend/.env` in a text editor
3. **Optional:** Add your OpenRouter API key to enable AI features:
   ```
   OPENROUTER_API_KEY="your-openrouter-api-key"
   ```
   *(Note: The app will work without this, but AI features will return default values)*

### Step 3: Install Frontend Dependencies

Navigate to the frontend directory and install dependencies:

**Windows (PowerShell):**
```powershell
cd frontend
npm install
cd ..
```

**Linux/Mac:**
```bash
cd frontend
npm install
cd ..
```

### Step 4: Start Docker Services

From the project root directory, build and start all services:

```bash
docker-compose up --build
```

**What this does:**
- Creates a PostgreSQL database container
- Builds and starts the FastAPI backend server
- Builds and starts the Next.js frontend server
- Sets up networking between all containers

**Wait for:** You should see messages indicating all services are running:
- `backend-1  | INFO:     Application startup complete.`
- `frontend-1 | ✓ Ready in X.Xs`
- `db-1       | database system is ready to accept connections`

### Step 5: Access the Application

Once all services are running:
- **Frontend:** [http://localhost:3000](http://localhost:3000)
- **Backend API (Swagger):** [http://localhost:8000/docs](http://localhost:8000/docs)
- **Backend Interactive Docs:** [http://localhost:8000/redoc](http://localhost:8000/redoc)

---

## 🧪 Seed Test Data (Optional but Recommended)

To populate the database with sample data for testing:

**In a new terminal window** (while Docker services are running), execute:

```bash
docker compose exec backend python scripts/seed_comprehensive_data.py
```

**What this creates:**
- **1 Manager account** (manager@example.com)
- **4 Student accounts** with various thesis defense requests
- **3 Professor accounts** assigned to juries
- **Sample Reports** with AI summaries and domains
- **Thesis defenses** in different states: pending, scheduled, accepted, declined

---

## 🔑 Login Credentials

All seeded accounts use the password: **`password`**

| Role | Email | Password |
| :--- | :--- | :--- |
| **Manager** | `manager@example.com` | `password` |
| **Student** | `student@example.com` | `password` |
| **Student** | `bob.student@example.com` | `password` |
| **Professor** | `professor@example.com` | `password` |
| **Professor** | `prof.smith@example.com` | `password` |

---

## 🧪 Testing the Application

### 1. Manager Dashboard
1. Navigate to [http://localhost:3000](http://localhost:3000)
2. Click **"Login"**
3. Login as `manager@example.com` / `password`
4. Explore:
   - View overall statistics (Total defenses, Pending, Scheduled)
   - Navigate to **Students** page to see all registered students
   - Navigate to **Professors** page to view all professors
   - Navigate to **Defenses** page to manage thesis defense requests
   - Accept/decline defense requests
   - Schedule defenses and assign jury members

### 2. Student Portal
1. Logout (if logged in)
2. Login as `student@example.com` / `password`
3. Test features:
   - View your dashboard with request statistics
   - Click **"Submit New Request"** to create a thesis defense request
   - Upload a PDF file (max 10MB)
   - Enter title and select domain
   - Submit and view the AI-generated summary (if API key is configured)
   - Check your request history and status

### 3. Professor Interface
1. Logout and login as `professor@example.com` / `password`
2. Explore:
   - View assigned thesis defenses
   - Click on a defense to see details
   - Download student reports
   - Submit evaluations with scores and comments
   - Check notifications for new assignments

---

## 🤖 OpenRouter AI Integration Features

The app uses OpenRouter free models for intelligent features:
- **Automated Report Summaries:** Generates concise summaries when students upload PDFs
- **Domain Detection:** Automatically categorizes thesis topics (AI, Web, IoT, Security, etc.)
- **Similarity Analysis:** Checks for potential plagiarism
- **Jury Suggestions:** Recommends professors based on expertise and thesis domain

**Note:** AI features require a valid `OPENROUTER_API_KEY` in `backend/.env`. Without it, the app returns fallback values.

---

## 🛑 Stopping the Application

To stop all Docker services:

**In the terminal running docker-compose:**
Press `Ctrl + C` (or `Cmd + C` on Mac)

Then clean up containers:
```bash
docker-compose down
```

To also remove volumes (database data):
```bash
docker-compose down -v
```

---

## 🔧 Troubleshooting

### Port Already in Use
If you see "port is already allocated" errors:
- **Port 3000 (Frontend):** Another app is using this port. Stop it or change `docker-compose.yml`
- **Port 8000 (Backend):** FastAPI port conflict. Stop other services or modify the port
- **Port 5432 (Database):** PostgreSQL is running locally. Stop it or change the port

**Fix:** Stop conflicting services or edit `docker-compose.yml` to use different ports.

### Frontend Shows Errors
If the frontend displays TypeScript errors:
1. Stop Docker services
2. Navigate to `frontend/` directory
3. Run `npm install` again
4. Restart Docker with `docker-compose up --build`

### Database Connection Failed
- Ensure Docker containers are running: `docker ps`
- Check if the database container is healthy
- Verify `backend/.env` has correct `DATABASE_URL`

### AI Features Not Working
- Verify `OPENROUTER_API_KEY` is set in `backend/.env`
- Check backend logs for API errors: `docker compose logs backend`

---

## 📁 Project Structure

```
soutenance-manager/
├── backend/                    # FastAPI backend
│   ├── .env.example           # IMPORTANT: Copy to .env and configure
│   ├── .env                   # Your configuration (create this)
│   ├── app/
│   │   ├── api/              # API endpoints (auth, student, professor, manager, etc.)
│   │   ├── models/           # SQLAlchemy database models
│   │   ├── schemas/          # Pydantic validation schemas
│   │   ├── crud/             # Database operations
│   │   ├── services/         # Business logic (AI integration, etc.)
│   │   ├── core/             # Security, config, JWT
│   │   └── main.py           # FastAPI application entry point
│   ├── scripts/              # Database seeding scripts
│   ├── storage/              # PDF report storage
│   ├── requirements.txt      # Python dependencies
│   └── Dockerfile
├── frontend/                   # Next.js frontend
│   ├── app/                  # Next.js 14 app router pages
│   ├── components/           # React components
│   ├── services/             # API client (axios)
│   ├── hooks/                # React hooks (useAuth, etc.)
│   ├── types/                # TypeScript type definitions
│   ├── package.json          # Node dependencies
│   └── Dockerfile
├── .env.example               # Docker Compose environment (optional)
├── docker-compose.yml         # Docker services configuration
├── GUIDE.md                   # This file
└── README.md                  # Project documentation
```

**Key Files to Know:**
- **`backend/.env`**: Backend configuration (DATABASE_URL, SECRET_KEY, OPENROUTER_API_KEY)
- **`docker-compose.yml`**: Defines all services (database, backend, frontend)
- **`backend/scripts/seed_comprehensive_data.py`**: Populates test data

---

## 🛠️ Technical Stack

- **Frontend:** Next.js 14, TypeScript, Tailwind CSS, Shadcn UI, Axios, React Hook Form
- **Backend:** FastAPI, SQLAlchemy, Pydantic, Python 3.10+, JWT Authentication
- **Database:** PostgreSQL 15+
- **AI:** OpenRouter free chat models + local sentence embeddings
- **DevOps:** Docker, Docker Compose

---

## 📚 Additional Resources

- **API Documentation:** [http://localhost:8000/docs](http://localhost:8000/docs) (Interactive Swagger UI)
- **Alternative API Docs:** [http://localhost:8000/redoc](http://localhost:8000/redoc) (ReDoc format)
- **Test API with Postman:** Import `Postman_Collection.json` from the project root

---

*Developed as part of the S3 project - December 2025*
