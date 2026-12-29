import logging

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.core.dependencies import (
    get_current_user,
    get_db,
    require_role
)
from app.models.factory import Factory
from app.models.user import User
from app.models.uploaded_dataset import UploadedDataset
from app.schemas.prediction import PredictionCreate, PredictionResponse
from app.services.ml_inference_service import (
    get_ml_pipeline_status,
    run_inference,
    validate_inference_results,
    MLDataTypeNotSupportedError,
    MLInferenceOutputError,
    MLRecordNotSupportedError,
    MLModelNotConfiguredError,
    MLModelUnavailableError
)
from app.services.prediction_service import save_prediction_and_notification

router = APIRouter(prefix="/ml", tags=["Machine Learning"])

logger = logging.getLogger(__name__)


class MLPredictionRequest(BaseModel):
    dataset_id: int = Field(gt=0)
    record_index: int = Field(ge=0)


@router.get("/status")
def get_ml_status(
    current_user: User = Depends(get_current_user)
):
    return get_ml_pipeline_status()


@router.post("/predict")
def predict_dataset_record(
    request: MLPredictionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role("Admin", "Security Analyst")
    )
):
    query = db.query(UploadedDataset).filter(
        UploadedDataset.id == request.dataset_id
    )

    dataset = query.first()

    if dataset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dataset not found"
        )

    # The dataset must belong to an existing factory.
    # Inactive factories are allowed on purpose: historical datasets stay
    # available for security analysis and forensic investigation.
    factory = db.query(Factory).filter(
        Factory.id == dataset.factory_id
    ).first()

    if factory is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Dataset is not linked to a valid factory"
        )

    # Validate the requested record.
    if not isinstance(dataset.records, list):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dataset records are not available in the expected format"
        )

    if request.record_index >= len(dataset.records):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Record index is outside the dataset range"
        )

    record = dataset.records[request.record_index]

    if not isinstance(record, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selected dataset record has an invalid format"
        )

    # Run inference only through the trusted backend service.
    try:
        raw_results = run_inference([record], dataset.dataset_type)

    except MLModelUnavailableError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ML model is unavailable"
        )

    except MLDataTypeNotSupportedError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No ML model is available for this data type yet"
        )

    except MLRecordNotSupportedError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error)
        )

    except MLModelNotConfiguredError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ML model is not configured yet"
        )

    except Exception as error:
        # Log the type only: messages may contain record data.
        logger.error(
            "ML inference failed for dataset %s: %s",
            request.dataset_id,
            type(error).__name__
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="ML inference failed"
        )

    # Validate the model output before anything is saved.
    try:
        result = validate_inference_results(
            raw_results,
            expected_count=1
        )[0]

    except MLInferenceOutputError as error:
        logger.error(
            "ML inference returned an invalid result for dataset %s: %s",
            request.dataset_id,
            error
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="ML inference returned an invalid result"
        )

    # Factory and dataset IDs come from the dataset row,
    # never from the request.
    prediction_data = PredictionCreate(
        uploaded_dataset_id=dataset.id,
        record_index=request.record_index,
        model_name=result.model_name,
        model_version=result.model_version,
        prediction_label=result.prediction_label,
        confidence_score=result.confidence_score,
        shap_explanation=result.explanation,
        prediction_output=result.raw_output
    )

    # Prediction and notification are saved in one transaction.
    try:
        prediction = save_prediction_and_notification(
            db=db,
            dataset=dataset,
            prediction_data=prediction_data
        )

    except Exception as error:
        logger.error(
            "Could not save prediction for dataset %s: %s",
            request.dataset_id,
            type(error).__name__
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save prediction"
        )

    # The save is committed from here on, so the response must report
    # success even if the saved row cannot be read back.
    prediction_id = inspect(prediction).identity[0]

    try:
        prediction_response = PredictionResponse.model_validate(prediction)

    except Exception as error:
        logger.warning(
            "Prediction %s was saved but could not be loaded: %s",
            prediction_id,
            type(error).__name__
        )
        prediction_response = None

    return {
        "dataset_id": request.dataset_id,
        "record_index": request.record_index,
        "result": result.model_dump(),
        "prediction_id": prediction_id,
        "prediction": prediction_response
    }
