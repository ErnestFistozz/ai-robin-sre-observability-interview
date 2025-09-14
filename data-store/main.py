import logging
import time

import models
from database import engine, get_db
from fastapi import Depends, FastAPI, HTTPException, Request
from models import DocumentMetadata
from schemas import DocumentMetadataCreate, DocumentMetadataResponse
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry import trace
from opentelemetry.trace import get_current_span
from sqlalchemy.orm import Session

# Create tables
models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="Data Store API", version="1.0.0")
FastAPIInstrumentor.instrument_app(app)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

init_time = time.time()

@app.get("/health")
async def health_check():
    uptime = time.time() - init_time
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "data-store",
        "uptime": uptime
        }


@app.post("/clients/{client_id}/documents", response_model=DocumentMetadataResponse)
async def create_client_document_metadata(
    client_id: str, document: DocumentMetadataCreate, db: Session = Depends(get_db)
):
    """Store document metadata for a specific client"""
    try:
        document_data = document.dict()
        document_data["client_id"] = client_id

        db_document = DocumentMetadata(**document_data)
        db.add(db_document)
        db.commit()
        db.refresh(db_document)

        logger.info(
            f"Stored metadata for document: {db_document.filename} (client: {client_id})"
        )
        return db_document
    except Exception as e:
        logger.error(f"Error storing document metadata: {str(e)}")
        db.rollback()
        raise HTTPException(status_code=500, detail="Failed to store document metadata")


@app.get(
    "/clients/{client_id}/documents/{document_id}",
    response_model=DocumentMetadataResponse,
)
async def get_document_metadata(
    client_id: str, document_id: int, db: Session = Depends(get_db)
):
    """Retrieve document metadata by client ID and document ID"""
    document = (
        db.query(DocumentMetadata)
        .filter(
            DocumentMetadata.client_id == client_id, DocumentMetadata.id == document_id
        )
        .first()
    )
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    return document

@app.middleware("http")
async def request_logs(r: Request, call_next):
    current_span = get_current_span()
    trace_id = current_span.get_span_context().trace_id if current_span else None
    logger.info(f"Request: {r.method} {r.url} trace_id={trace_id}")
    response = await call_next(r)
    logger.info(f"Response: {r.status_code} trace_id={trace_id}")
    return response

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
