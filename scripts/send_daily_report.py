"""Sends one daily report now (a test, or a manual re-send). Run inside the api container."""

from sqlmodel import Session

from app.db.session import engine
from app.jobs import build_report_service

USER_ID = 1

if __name__ == "__main__":
    with Session(engine) as session:
        message_id = build_report_service(session, USER_ID).send([])
    print(f"Report sent, Gmail message id {message_id}")
