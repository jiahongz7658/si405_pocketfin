# 💼 PocketFin

Financial documents made simple — for small business owners.

---

## 📁 Folder Structure

```
pocketfin/
├── public/                  # HTML entry point
├── src/                     # React frontend
│   ├── App.js
│   ├── App.css
│   ├── charts.js
│   ├── data.js
│   └── index.js
├── backend/                 # Python FastAPI backend
│   ├── main.py
│   ├── requirements.txt
│   ├── .env.example
│   ├── agents/
│   ├── tools/
│   └── schemas/
├── package.json
└── README.md
```

---

## 🚀 Running the App

### Terminal 1 — Start the Backend

```bash
cd backend
pip install -r requirements.txt
copy .env.example .env
# Edit .env and add your Anthropic API key
uvicorn main:app --reload --port 8000
```

### Terminal 2 — Start the Frontend

```bash
# From the pocketfin/ root folder
npm install
npm start
```

Frontend:        http://localhost:3000
Backend API docs: http://localhost:8000/docs

---

## 🔑 Get an Anthropic API Key

1. Go to https://console.anthropic.com
2. Sign up for free
3. Create an API key
4. Paste it into backend/.env

---

## ⚠️ Disclaimer

PocketFin is for informational purposes only.
Always consult a qualified accountant or tax professional.
