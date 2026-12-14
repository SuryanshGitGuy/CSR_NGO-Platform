from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import MetricSet
from app.schemas.common import MetricSetOut

router = APIRouter(prefix="/metrics", tags=["Metrics"])


@router.get("/sets", response_model=list[MetricSetOut])
def list_metric_sets(db: Session = Depends(get_db)) -> list[MetricSetOut]:
    rows = db.execute(
        select(MetricSet).order_by(MetricSet.effective_date.desc())
    ).scalars().all()
    return [MetricSetOut.model_validate(r) for r in rows]


@router.get("/sets/{version}", response_model=MetricSetOut)
def get_metric_set(version: str, db: Session = Depends(get_db)) -> MetricSetOut:
    row = db.get(MetricSet, version)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"MetricSet '{version}' not found",
        )
    return MetricSetOut.model_validate(row)
