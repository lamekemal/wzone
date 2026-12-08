import os
import re
import logging
from contextlib import asynccontextmanager
from datetime import date
from decimal import Decimal
from typing import List, Optional

import psycopg2
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field
from psycopg2.extras import RealDictCursor
from starlette.requests import Request
from starlette.responses import JSONResponse

from Api.usage import counter_delta, parse_routeros_uptime

load_dotenv()
logger = logging.getLogger("uvicorn.error")


def get_conn():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "hotspot_db"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD"),
        connect_timeout=5,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS tickets_vendus (
                    code VARCHAR(32) NOT NULL,
                    date_creation DATE NOT NULL,
                    date_premiere_sync DATE,
                    forfait VARCHAR(64) NOT NULL,
                    prix INTEGER NOT NULL,
                    commentaire VARCHAR(64),
                    uptime VARCHAR(32),
                    derniere_sync TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    duree_max_heures INTEGER DEFAULT 0,
                    uptime_secondes BIGINT,
                    upload_mo NUMERIC(20, 2),
                    download_mo NUMERIC(20, 2),
                    PRIMARY KEY (code, date_creation)
                );
                ALTER TABLE tickets_vendus
                    ADD COLUMN IF NOT EXISTS duree_max_heures INTEGER DEFAULT 0,
                    ADD COLUMN IF NOT EXISTS uptime_secondes BIGINT,
                    ADD COLUMN IF NOT EXISTS upload_mo NUMERIC(20, 2),
                    ADD COLUMN IF NOT EXISTS download_mo NUMERIC(20, 2),
                    ADD COLUMN IF NOT EXISTS date_premiere_sync DATE;
                UPDATE tickets_vendus
                SET duree_max_heures = CASE forfait
                    WHEN 'Forfait-25F-1H' THEN 1
                    WHEN '50F-WIFI-3H' THEN 3
                    WHEN 'Forfait-100f-12H' THEN 12
                    WHEN 'Forfait-300F-48H' THEN 48
                    WHEN 'Forfait-500F-7JRS' THEN 168
                    ELSE duree_max_heures
                END
                WHERE COALESCE(duree_max_heures, 0) = 0
                  AND forfait IN (
                      'Forfait-25F-1H',
                      '50F-WIFI-3H',
                      'Forfait-100f-12H',
                      'Forfait-300F-48H',
                      'Forfait-500F-7JRS'
                  );

                CREATE INDEX IF NOT EXISTS idx_date_creation
                    ON tickets_vendus(date_creation);

                CREATE TABLE IF NOT EXISTS ticket_usage_snapshots (
                    code VARCHAR(32) NOT NULL,
                    date_creation DATE NOT NULL,
                    uptime_secondes BIGINT,
                    upload_mo NUMERIC(20, 2),
                    download_mo NUMERIC(20, 2),
                    last_sync_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (code, date_creation)
                );

                CREATE TABLE IF NOT EXISTS ticket_usage_daily (
                    code VARCHAR(32) NOT NULL,
                    date_creation DATE NOT NULL,
                    jour DATE NOT NULL,
                    temps_utilise_secondes BIGINT NOT NULL DEFAULT 0,
                    upload_mo NUMERIC(20, 2) NOT NULL DEFAULT 0,
                    download_mo NUMERIC(20, 2) NOT NULL DEFAULT 0,
                    PRIMARY KEY (code, date_creation, jour)
                );
                CREATE INDEX IF NOT EXISTS idx_ticket_usage_daily_jour
                    ON ticket_usage_daily(jour);
            """)
    yield


app = FastAPI(title="API Hotspot Wi-Fi", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def log_request_validation_error(request: Request, exc: RequestValidationError):
    errors = [
        {
            "loc": error.get("loc"),
            "msg": error.get("msg"),
            "type": error.get("type"),
        }
        for error in exc.errors()
    ]
    logger.warning(
        "Requête rejetée (%s %s), erreurs de validation: %s",
        request.method,
        request.url.path,
        errors,
    )
    return JSONResponse(status_code=422, content={"detail": errors})


class TicketItem(BaseModel):
    code: str
    forfait: str
    prix: int
    date_creation: date
    commentaire: str
    uptime: Optional[str] = None
    duree_max_heures: Optional[int] = Field(default=None, ge=0)
    upload_mo: Optional[Decimal] = Field(default=None, ge=0)
    download_mo: Optional[Decimal] = Field(default=None, ge=0)


def parse_month(mois: str) -> tuple[date, date]:
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", mois):
        raise HTTPException(
            status_code=400,
            detail="Format invalide. Utilisez YYYY-MM (ex: 2026-12)",
        )
    year, month = map(int, mois.split("-"))
    try:
        start = date(year, month, 1)
        end = date(year + (month == 12), 1 if month == 12 else month + 1, 1)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Mois invalide") from exc
    return start, end


@app.post("/api/sync-tickets")
def sync_tickets(tickets: List[TicketItem]):
    if not tickets:
        return {"status": "ok", "tickets_synchronises": 0}

    parsed_uptimes = []
    for ticket in tickets:
        try:
            parsed_uptimes.append(parse_routeros_uptime(ticket.uptime))
        except ValueError as exc:
            logger.warning("Compteur uptime RouterOS invalide: %s", exc)
            raise HTTPException(
                status_code=422,
                detail=f"Uptime invalide pour le ticket {ticket.code}: {exc}",
            ) from exc

    usage_updates = 0
    with get_conn() as conn:
        with conn.cursor() as cur:
            for ticket, uptime_seconds in zip(tickets, parsed_uptimes):
                cur.execute(
                    """
                    INSERT INTO tickets_vendus (
                        code, date_creation, date_premiere_sync, forfait, prix,
                        commentaire, uptime,
                        duree_max_heures, uptime_secondes, upload_mo, download_mo
                    )
                    VALUES (%s, %s, CURRENT_DATE, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (code, date_creation) DO UPDATE SET
                        forfait = EXCLUDED.forfait,
                        prix = EXCLUDED.prix,
                        commentaire = EXCLUDED.commentaire,
                        uptime = COALESCE(EXCLUDED.uptime, tickets_vendus.uptime),
                        duree_max_heures = COALESCE(
                            EXCLUDED.duree_max_heures, tickets_vendus.duree_max_heures
                        ),
                        uptime_secondes = COALESCE(
                            EXCLUDED.uptime_secondes, tickets_vendus.uptime_secondes
                        ),
                        upload_mo = COALESCE(EXCLUDED.upload_mo, tickets_vendus.upload_mo),
                        download_mo = COALESCE(EXCLUDED.download_mo, tickets_vendus.download_mo),
                        derniere_sync = CURRENT_TIMESTAMP
                    """,
                    (
                        ticket.code,
                        ticket.date_creation,
                        ticket.forfait,
                        ticket.prix,
                        ticket.commentaire,
                        ticket.uptime if uptime_seconds is not None else None,
                        ticket.duree_max_heures,
                        uptime_seconds,
                        ticket.upload_mo,
                        ticket.download_mo,
                    ),
                )

                cur.execute(
                    """
                    SELECT uptime_secondes, upload_mo, download_mo, last_sync_at
                    FROM ticket_usage_snapshots
                    WHERE code = %s AND date_creation = %s
                    FOR UPDATE
                    """,
                    (ticket.code, ticket.date_creation),
                )
                previous = cur.fetchone()

                previous_uptime = previous[0] if previous else None
                previous_upload = previous[1] if previous else None
                previous_download = previous[2] if previous else None
                uptime_delta = counter_delta(previous_uptime, uptime_seconds)
                upload_delta = counter_delta(previous_upload, ticket.upload_mo)
                download_delta = counter_delta(previous_download, ticket.download_mo)

                if previous and any((uptime_delta, upload_delta, download_delta)):
                    usage_day = previous[3].date()
                    cur.execute(
                        """
                        INSERT INTO ticket_usage_daily (
                            code, date_creation, jour, temps_utilise_secondes,
                            upload_mo, download_mo
                        )
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (code, date_creation, jour) DO UPDATE SET
                            temps_utilise_secondes =
                                ticket_usage_daily.temps_utilise_secondes
                                + EXCLUDED.temps_utilise_secondes,
                            upload_mo = ticket_usage_daily.upload_mo + EXCLUDED.upload_mo,
                            download_mo = ticket_usage_daily.download_mo + EXCLUDED.download_mo
                        """,
                        (
                            ticket.code,
                            ticket.date_creation,
                            usage_day,
                            uptime_delta,
                            upload_delta,
                            download_delta,
                        ),
                    )
                    usage_updates += 1

                cur.execute(
                    """
                    INSERT INTO ticket_usage_snapshots (
                        code, date_creation, uptime_secondes, upload_mo, download_mo
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (code, date_creation) DO UPDATE SET
                        uptime_secondes = COALESCE(
                            EXCLUDED.uptime_secondes,
                            ticket_usage_snapshots.uptime_secondes
                        ),
                        upload_mo = COALESCE(
                            EXCLUDED.upload_mo, ticket_usage_snapshots.upload_mo
                        ),
                        download_mo = COALESCE(
                            EXCLUDED.download_mo, ticket_usage_snapshots.download_mo
                        ),
                        last_sync_at = CURRENT_TIMESTAMP
                    """,
                    (
                        ticket.code,
                        ticket.date_creation,
                        uptime_seconds,
                        ticket.upload_mo,
                        ticket.download_mo,
                    ),
                )

    return {
        "status": "ok",
        "tickets_synchronises": len(tickets),
        "tickets_avec_nouvelle_utilisation": usage_updates,
    }


@app.get("/api/stats/mois")
def stats_par_forfait(mois: str):
    start, end = parse_month(mois)
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT
                    forfait,
                    prix AS tarif_unitaire,
                    COUNT(*) AS nombre_vendus,
                    SUM(prix) AS montant_total
                FROM tickets_vendus
                WHERE COALESCE(date_premiere_sync, date_creation) >= %s
                  AND COALESCE(date_premiere_sync, date_creation) < %s
                GROUP BY forfait, prix
                ORDER BY prix ASC
                """,
                (start, end),
            )
            details_forfaits = cur.fetchall()

            cur.execute(
                """
                SELECT
                    COUNT(*) AS total_tickets,
                    COALESCE(SUM(prix), 0) AS chiffre_affaires_fcfa,
                    COALESCE(SUM(duree_max_heures), 0) AS temps_alloue_heures
                FROM tickets_vendus
                WHERE COALESCE(date_premiere_sync, date_creation) >= %s
                  AND COALESCE(date_premiere_sync, date_creation) < %s
                """,
                (start, end),
            )
            resume_global = cur.fetchone()

            cur.execute(
                """
                SELECT
                    COALESCE(SUM(temps_utilise_secondes), 0) AS temps_utilise_secondes,
                    COALESCE(SUM(download_mo), 0) AS download_mo,
                    COALESCE(SUM(upload_mo), 0) AS upload_mo
                FROM ticket_usage_daily
                WHERE jour >= %s AND jour < %s
                """,
                (start, end),
            )
            resume_utilisation = cur.fetchone()

    return {
        "mois": mois,
        "resume": resume_global,
        "par_forfait": details_forfaits,
        "utilisation": {
            **resume_utilisation,
            "temps_alloue_heures": resume_global["temps_alloue_heures"],
        },
    }


@app.get("/api/stats/jours")
def stats_journalieres(mois: str):
    start, end = parse_month(mois)
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT
                    COALESCE(date_premiere_sync, date_creation) AS jour,
                    COUNT(*) AS tickets,
                    SUM(prix) AS recette_fcfa,
                    COALESCE(SUM(duree_max_heures), 0) AS temps_alloue_heures
                FROM tickets_vendus
                WHERE COALESCE(date_premiere_sync, date_creation) >= %s
                  AND COALESCE(date_premiere_sync, date_creation) < %s
                GROUP BY COALESCE(date_premiere_sync, date_creation)
                ORDER BY COALESCE(date_premiere_sync, date_creation)
                """,
                (start, end),
            )
            sales_days = cur.fetchall()

            cur.execute(
                """
                SELECT
                    jour,
                    SUM(temps_utilise_secondes) AS temps_utilise_secondes,
                    SUM(download_mo) AS download_mo,
                    SUM(upload_mo) AS upload_mo
                FROM ticket_usage_daily
                WHERE jour >= %s AND jour < %s
                GROUP BY jour
                ORDER BY jour
                """,
                (start, end),
            )
            usage_days = cur.fetchall()

    days_by_date = {
        row["jour"]: {
            "jour": row["jour"].isoformat(),
            "tickets": row["tickets"],
            "recette_fcfa": row["recette_fcfa"],
            "temps_alloue_heures": row["temps_alloue_heures"],
            "temps_utilise_secondes": 0,
            "download_mo": Decimal(0),
            "upload_mo": Decimal(0),
        }
        for row in sales_days
    }
    for row in usage_days:
        day = days_by_date.setdefault(
            row["jour"],
            {
                "jour": row["jour"].isoformat(),
                "tickets": 0,
                "recette_fcfa": 0,
                "temps_alloue_heures": 0,
                "temps_utilise_secondes": 0,
                "download_mo": Decimal(0),
                "upload_mo": Decimal(0),
            },
        )
        day["temps_utilise_secondes"] = row["temps_utilise_secondes"]
        day["download_mo"] = row["download_mo"]
        day["upload_mo"] = row["upload_mo"]

    return {"mois": mois, "jours": [days_by_date[key] for key in sorted(days_by_date)]}
