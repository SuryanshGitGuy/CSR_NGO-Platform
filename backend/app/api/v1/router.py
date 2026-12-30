from fastapi import APIRouter

from app.api.v1 import (
    anomalies,
    audit,
    auth,
    documents,
    engagements,
    evidence,
    metrics,
    milestones,
    ngos,
    orgs,
    reviews,
    tickets,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(orgs.router)
api_router.include_router(metrics.router)
api_router.include_router(ngos.router)
api_router.include_router(documents.router)
api_router.include_router(engagements.router)
api_router.include_router(milestones.router)
api_router.include_router(evidence.router)
api_router.include_router(reviews.router)
api_router.include_router(anomalies.router)
api_router.include_router(tickets.router)
api_router.include_router(audit.router)
