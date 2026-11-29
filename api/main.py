"""FastAPI application exposing the Email Assistant as a REST API.

Run locally:
    uvicorn api.main:app --reload
Interactive docs: http://localhost:8000/docs
"""
from contextlib import asynccontextmanager
from types import ModuleType

from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api import schemas
from api.database import Base, SessionLocal, engine, get_db
from api.models import Draft, Email, EmailTag, Prompt
from api.seed import seed_database


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_database(db)
    yield


app = FastAPI(
    title="Email Assistant API",
    version="1.0.0",
    description="LLM-powered email categorization, action extraction, replies and drafting.",
    lifespan=lifespan,
)


# ---------- dependencies & helpers ----------

def get_llm() -> ModuleType:
    """The LLM service layer. Overridden with a fake in tests, so tests never call Groq."""
    from services import llm_services
    return llm_services


def format_email(email: Email) -> str:
    return (
        f"Sender's_name : {email.name}\nSender's email : {email.sender}\n"
        f"Recieved at : {email.received_at:%Y-%m-%d %H:%M:%S}\n"
        f"Subject : {email.subject}\nBody : {email.body}"
    )


def call_llm(fn, *args, **kwargs):
    """Map LLM failures to clear HTTP errors instead of a generic 500."""
    try:
        return fn(*args, **kwargs)
    except RuntimeError as exc:  # raised by llm_services when GROQ_API_KEY is missing
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"LLM not configured: {exc}") from exc
    except Exception as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"LLM provider error: {exc}") from exc


def get_email_or_404(db: Session, email_id: str) -> Email:
    email = db.get(Email, email_id)
    if email is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Email '{email_id}' not found")
    return email


def get_prompt_text(db: Session, key: str) -> str:
    prompt = db.get(Prompt, key)
    return prompt.text if prompt else ""


def analyse_email(email: Email, db: Session, llm: ModuleType) -> None:
    """Categorize an email and extract its action item, updating it in place."""
    text = format_email(email)
    tags = call_llm(llm.categorize_email, text, get_prompt_text(db, "categorization"))
    action = call_llm(llm.extract_action_items, text, get_prompt_text(db, "action_extraction"))
    if isinstance(action, dict) and "error" in action:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "LLM returned an unparseable action item")
    email.set_tags(tags)
    email.action_item = action


# ---------- health ----------

@app.get("/health", tags=["meta"])
def health(db: Session = Depends(get_db)):
    db.execute(select(1))
    return {"status": "ok"}


# ---------- emails ----------

@app.get("/emails", response_model=schemas.EmailList, tags=["emails"])
def list_emails(
    unread_only: bool = False,
    tag: str | None = Query(None, description="Only emails with this tag, e.g. Important"),
    sender: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = select(Email)
    if unread_only:
        stmt = stmt.where(Email.is_read.is_(False))
    if sender:
        stmt = stmt.where(Email.sender == sender)
    if tag:
        stmt = stmt.join(EmailTag).where(EmailTag.tag == tag)

    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = db.scalars(stmt.order_by(Email.received_at.desc()).limit(limit).offset(offset)).all()
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@app.get("/emails/{email_id}", response_model=schemas.EmailOut, tags=["emails"])
def get_email(email_id: str, db: Session = Depends(get_db)):
    return get_email_or_404(db, email_id)


@app.patch("/emails/{email_id}", response_model=schemas.EmailOut, tags=["emails"])
def update_email(email_id: str, update: schemas.EmailUpdate, db: Session = Depends(get_db)):
    email = get_email_or_404(db, email_id)
    email.is_read = update.is_read
    db.commit()
    return email


@app.post("/emails/{email_id}/process", response_model=schemas.EmailOut, tags=["emails"])
def process_email(email_id: str, db: Session = Depends(get_db), llm: ModuleType = Depends(get_llm)):
    email = get_email_or_404(db, email_id)
    analyse_email(email, db, llm)
    db.commit()
    return email


@app.post("/emails/process", response_model=schemas.BatchResult, tags=["emails"])
def process_all_emails(db: Session = Depends(get_db), llm: ModuleType = Depends(get_llm)):
    """Process every email. One failing email doesn't stop the batch; failures are reported."""
    processed, failed = 0, []
    for email in db.scalars(select(Email)).all():
        try:
            analyse_email(email, db, llm)
            db.commit()
            processed += 1
        except HTTPException as exc:
            db.rollback()
            if exc.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
                raise  # misconfiguration: every email would fail, so stop now
            failed.append(email.id)
    return {"processed": processed, "failed": failed}


@app.post("/emails/{email_id}/reply", response_model=schemas.EmailOut, tags=["emails"])
def generate_reply(email_id: str, db: Session = Depends(get_db), llm: ModuleType = Depends(get_llm)):
    email = get_email_or_404(db, email_id)
    email.reply = call_llm(llm.generate_auto_reply, format_email(email), get_prompt_text(db, "auto_reply"))
    db.commit()
    return email


# ---------- global agent ----------

@app.post("/agent/query", response_model=schemas.AgentAnswer, tags=["agent"])
def query_agent(body: schemas.AgentQuery, db: Session = Depends(get_db), llm: ModuleType = Depends(get_llm)):
    emails = db.scalars(select(Email).order_by(Email.received_at.desc())).all()
    context = [
        {
            "id": e.id, "name": e.name, "sender": e.sender, "subject": e.subject, "body": e.body,
            "tags": e.tags, "action_item": e.action_item, "is_read": e.is_read,
        }
        for e in emails
    ]
    history = [turn.model_dump() for turn in body.history]
    answer = call_llm(llm.process_global_query, context, body.query, history)
    return {"answer": answer, "emails_considered": len(context)}


# ---------- prompts ----------

@app.get("/prompts", response_model=list[schemas.PromptOut], tags=["prompts"])
def list_prompts(db: Session = Depends(get_db)):
    return db.scalars(select(Prompt).order_by(Prompt.key)).all()


@app.put("/prompts/{key}", response_model=schemas.PromptOut, tags=["prompts"])
def update_prompt(key: str, update: schemas.PromptUpdate, db: Session = Depends(get_db)):
    prompt = db.get(Prompt, key)
    if prompt is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Prompt '{key}' not found")
    prompt.text = update.text
    db.commit()
    return prompt


# ---------- drafts ----------

@app.get("/drafts", response_model=list[schemas.DraftOut], tags=["drafts"])
def list_drafts(db: Session = Depends(get_db)):
    return db.scalars(select(Draft).order_by(Draft.created_at.desc(), Draft.id.desc())).all()


@app.post("/drafts/generate", response_model=schemas.GeneratedDraft, tags=["drafts"])
def generate_draft(body: schemas.DraftGenerate, llm: ModuleType = Depends(get_llm)):
    """Ask the LLM for a draft. Nothing is saved until the client POSTs it to /drafts."""
    text = call_llm(llm.generate_draft, body.instruction, body.recipient_name or "",
                    body.recipient_email, body.subject)
    return {"recipient_name": body.recipient_name, "recipient_email": body.recipient_email,
            "subject": body.subject, "body": text}


@app.post("/drafts", response_model=schemas.DraftOut, status_code=status.HTTP_201_CREATED, tags=["drafts"])
def create_draft(body: schemas.DraftCreate, db: Session = Depends(get_db)):
    draft = Draft(**body.model_dump())
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return draft


@app.delete("/drafts/{draft_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["drafts"])
def delete_draft(draft_id: int, db: Session = Depends(get_db)):
    draft = db.get(Draft, draft_id)
    if draft is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Draft {draft_id} not found")
    db.delete(draft)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
