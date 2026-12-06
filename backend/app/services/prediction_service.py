
from sqlalchemy.orm import Session

from app.models.prediction import Prediction
from app.models.uploaded_dataset import UploadedDataset
from app.schemas.prediction import PredictionCreate

from app.services.notification_service import create_company_notification
from app.services.prediction_evaluator import evaluate_prediction_severity


def save_prediction_and_notification(
    db: Session,
    dataset: UploadedDataset,
    prediction_data: PredictionCreate
) -> Prediction:
    """Save a prediction and its notification in one transaction."""

    new_prediction = Prediction(
        **prediction_data.model_dump(
            exclude={"uploaded_dataset_id"}
        ),
        company_id=dataset.company_id,
        factory_id=dataset.factory_id,
        uploaded_dataset_id=dataset.id
    )

    try:
        db.add(new_prediction)
        db.flush()

        severity = evaluate_prediction_severity(new_prediction)

        if severity is not None:
            label = (
                new_prediction.prediction_label
                or (
                    new_prediction.prediction_output.get("status")
                    if isinstance(new_prediction.prediction_output, dict)
                    else None
                )
                or "Unknown"
            )

            title = (
                "Critical Security Threat Detected"
                if severity == "critical"
                else "Suspicious Activity Detected"
            )

            message = (
                f"Security analysis detected '{label}' "
                f"at factory ID {dataset.factory_id}. "
                f"Prediction ID: {new_prediction.id}."
            )

            create_company_notification(
                db=db,
                company_id=dataset.company_id,
                title=title,
                message=message,
                notification_type=severity,
                prediction_id=new_prediction.id
            )

        db.commit()
        db.refresh(new_prediction)

        return new_prediction

    except Exception:
        db.rollback()
        raise
