import json
from pathlib import Path

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    HTTPException,
    Request,
    status,
)
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.orm import Session, sessionmaker

from app.core.dependencies import get_db, is_super_admin, require_role
from app.core.security import (
    generate_sensor_token,
    hash_sensor_token,
    sensor_token_hint,
    verify_sensor_token,
)
from app.models.factory import Factory
from app.models.factory_sensor import FactorySensor
from app.models.user import User
from app.schemas.sensor import SensorRegistrationResponse
from app.services.data_ingestion_service import DATASET_SCHEMAS
from app.services.live_ingestion_service import (
    MAX_BATCH_BYTES,
    analyze_live_records,
    batch_limiter,
    model_is_configured,
    store_batch,
    validate_batch,
)


router = APIRouter(tags=["Live ingestion"])

COLLECTOR_PATH = (
    Path(__file__).resolve().parents[2] / "collector" / "indushield_collector.py"
)


def authenticate_connection(
    db: Session, token: str | None
) -> tuple[FactorySensor, Factory]:
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sensor token is required",
        )

    sensor = db.query(FactorySensor).filter(
        FactorySensor.token_hash == hash_sensor_token(token),
        FactorySensor.is_active.is_(True),
    ).first()

    if sensor is None or not verify_sensor_token(token, sensor.token_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid sensor token",
        )

    factory = db.query(Factory).filter(
        Factory.id == sensor.factory_id, Factory.is_active.is_(True)
    ).first()

    if factory is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sensor factory is inactive or unavailable",
        )

    return sensor, factory


@router.post("/sensors/batches", status_code=status.HTTP_201_CREATED)
async def receive_batch(
    request: Request,
    background_tasks: BackgroundTasks,
    x_sensor_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    """Receive a batch of records from a factory connection.

    Body: ``{"records": [{...}, ...]}`` (at most 500 records, 1 MB).
    Factory, company and data type come from the token, never the body.
    """

    sensor, factory = authenticate_connection(db, x_sensor_token)

    retry_after = batch_limiter.acquire(sensor.id)

    if retry_after:
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"detail": "Too many batches; slow down"},
            headers={"Retry-After": str(retry_after)},
        )

    declared = request.headers.get("content-length")

    if declared and declared.isdigit() and int(declared) > MAX_BATCH_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Batch is larger than 1 MB",
        )

    body = b""

    async for chunk in request.stream():
        body += chunk

        if len(body) > MAX_BATCH_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Batch is larger than 1 MB",
            )

    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Body must be UTF-8 JSON",
        )

    if not isinstance(payload, dict) or set(payload) != {"records"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail='Body must be {"records": [...]}',
        )

    try:
        records = validate_batch(payload["records"], sensor.data_type)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        )

    dataset, start_index = store_batch(db, sensor, factory, records)

    analysis = "model_not_configured"

    if model_is_configured():
        background_tasks.add_task(
            analyze_live_records,
            sessionmaker(bind=db.get_bind()),
            dataset.id,
            start_index,
            len(records),
        )
        analysis = "queued"

    return {
        "accepted": len(records),
        "dataset_id": dataset.id,
        "analysis": analysis,
    }


@router.post(
    "/sensors/{sensor_id}/rotate-token",
    response_model=SensorRegistrationResponse,
)
def rotate_connection_token(
    sensor_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("Admin")),
):
    """Issue a new token; the old one stops working at once."""

    query = db.query(FactorySensor).join(
        Factory, Factory.id == FactorySensor.factory_id
    ).filter(FactorySensor.id == sensor_id)

    if not is_super_admin(current_user, db):
        query = query.filter(Factory.company_id == current_user.company_id)

    sensor = query.first()

    if sensor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Sensor not found"
        )

    token = generate_sensor_token()
    sensor.token_hash = hash_sensor_token(token)
    sensor.token_hint = sensor_token_hint(token)
    db.commit()
    db.refresh(sensor)

    return SensorRegistrationResponse(
        id=sensor.id,
        name=sensor.name,
        factory_id=sensor.factory_id,
        is_active=sensor.is_active,
        created_at=sensor.created_at,
        data_type=sensor.data_type,
        token_hint=sensor.token_hint,
        sensor_token=token,
    )


@router.get("/sensors/data-types")
def list_connection_data_types(
    current_user: User = Depends(require_role("Admin")),
):
    """Columns each kind of data must have, for setting up a collector."""

    return [
        {
            "data_type": data_type,
            "required": schema["required"],
            "optional": schema["optional"],
        }
        for data_type, schema in DATASET_SCHEMAS.items()
    ]


@router.get("/sensors/collector/download")
def download_collector(
    current_user: User = Depends(require_role("Admin")),
):
    """The collector program to run inside a factory."""

    return FileResponse(
        COLLECTOR_PATH,
        media_type="text/x-python",
        filename="indushield_collector.py",
    )
