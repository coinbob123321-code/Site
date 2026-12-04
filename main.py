from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import sqlite3

app = FastAPI()

# Разрешаем твоему сайту на GitHub Pages делать запросы
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # Пока разрешаем всем (для теста), потом можно сузить
    allow_methods=["*"],
    allow_headers=["*"],
)

# База данных (создастся сама)
conn = sqlite3.connect("leaderboard.db", check_same_thread=False)
conn.execute("""
CREATE TABLE IF NOT EXISTS scores (
    user_id TEXT PRIMARY KEY,
    name    TEXT NOT NULL,
    score   REAL NOT NULL
)
""")
conn.commit()

class ScoreIn(BaseModel):
    userId: str
    name: str
    score: float

@app.post("/api/score")
def submit_score(data: ScoreIn):
    cur = conn.execute("SELECT score FROM scores WHERE user_id = ?", (data.userId,))
    row = cur.fetchone()

    if row is None:
        conn.execute("INSERT INTO scores(user_id, name, score) VALUES(?,?,?)", (data.userId, data.name, data.score))
        conn.commit()
        return {"success": True}
        
    if data.score <= row[0]:
        return {"message": "Score not improved"}

    conn.execute("UPDATE scores SET name = ?, score = ? WHERE user_id = ?", (data.name, data.score, data.userId))
    conn.commit()
    return {"success": True}

@app.get("/api/leaderboard")
def get_leaderboard():
    cur = conn.execute("SELECT user_id, name, score FROM scores ORDER BY score DESC LIMIT 10")
    rows = cur.fetchall()
    return [{"userId": uid, "name": name, "score": score} for uid, name, score in rows]
