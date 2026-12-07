import os
from contextlib import asynccontextmanager
from datetime import date
from typing import List

import psycopg2
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from psycopg2.extras import RealDictCursor, execute_values
from pydantic import BaseModel

# Charge les variables depuis le fichier .env
load_dotenv()

def get_conn():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "hotspot_db"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD"),
        connect_timeout=5,
    )

# Création automatique de la table au démarrage
@asynccontextmanager
async def lifespan(app: FastAPI):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS tickets_vendus (
                    code VARCHAR(32) NOT NULL,
                    date_creation DATE NOT NULL,
                    forfait VARCHAR(64) NOT NULL,
                    prix INTEGER NOT NULL,
                    commentaire VARCHAR(64),
                    uptime VARCHAR(32),
                    derniere_sync TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (code, date_creation)
                );
                CREATE INDEX IF NOT EXISTS idx_date_creation ON tickets_vendus(date_creation);
            """)
    yield

app = FastAPI(title="API Hotspot Wi-Fi", lifespan=lifespan)

class TicketItem(BaseModel):
    code: str
    forfait: str
    prix: int
    date_creation: date
    commentaire: str
    uptime: str

# 1. Endpoint appelé par le MikroTik chaque jour à 00h00 (Zéro doublon)
@app.post("/api/sync-tickets")
def sync_tickets(tickets: List[TicketItem]):
    if not tickets:
        return {"status": "ok", "tickets_synchronises": 0}

    rows = [
        (t.code, t.date_creation, t.forfait, t.prix, t.commentaire, t.uptime)
        for t in tickets
    ]

    sql = """
        INSERT INTO tickets_vendus (code, date_creation, forfait, prix, commentaire, uptime)
        VALUES %s
        ON CONFLICT (code, date_creation) DO UPDATE SET
            uptime = EXCLUDED.uptime,
            derniere_sync = CURRENT_TIMESTAMP;
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            execute_values(cur, sql, rows)

    return {"status": "ok", "tickets_synchronises": len(rows)}

# 2. Statistiques mensuelles différenciées par forfait
@app.get("/api/stats/mois")
def stats_par_forfait(mois: str):  # Format attendu : "2026-12"
    try:
        annee, num_mois = map(int, mois.split("-"))
    except ValueError:
        raise HTTPException(status_code=400, detail="Format invalide. Utilisez YYYY-MM (ex: 2026-12)")

    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT 
                    forfait,
                    prix AS tarif_unitaire,
                    COUNT(*) AS nombre_vendus,
                    SUM(prix) AS montant_total
                FROM tickets_vendus
                WHERE EXTRACT(YEAR FROM date_creation) = %s
                  AND EXTRACT(MONTH FROM date_creation) = %s
                GROUP BY forfait, prix
                ORDER BY prix ASC;
            """, (annee, num_mois))
            details_forfaits = cur.fetchall()

            cur.execute("""
                SELECT 
                    COALESCE(COUNT(*), 0) AS total_tickets,
                    COALESCE(SUM(prix), 0) AS chiffre_affaires_fcfa
                FROM tickets_vendus
                WHERE EXTRACT(YEAR FROM date_creation) = %s
                  AND EXTRACT(MONTH FROM date_creation) = %s;
            """, (annee, num_mois))
            resume_global = cur.fetchone()

    return {
        "mois": mois,
        "resume": resume_global,
        "par_forfait": details_forfaits
    }

# 3. Historique journalier du mois
@app.get("/api/stats/jours")
def stats_journalieres(mois: str):
    try:
        annee, num_mois = map(int, mois.split("-"))
    except ValueError:
        raise HTTPException(status_code=400, detail="Format invalide. Utilisez YYYY-MM (ex: 2026-12)")

    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT 
                    date_creation AS jour,
                    COUNT(*) AS tickets,
                    SUM(prix) AS recette_fcfa
                FROM tickets_vendus
                WHERE EXTRACT(YEAR FROM date_creation) = %s
                  AND EXTRACT(MONTH FROM date_creation) = %s
                GROUP BY date_creation
                ORDER BY date_creation ASC;
            """, (annee, num_mois))
            return {"mois": mois, "jours": cur.fetchall()}