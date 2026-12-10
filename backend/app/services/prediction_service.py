
import logging

from sqlalchemy.orm import Session

from app.models.prediction import Prediction
from app.models.uploaded_dataset import UploadedDataset
from app.schemas.prediction import PredictionCreate

from app.services.alert_service import create_alert_for_prediction
from app.services.notification_service import create_company_notification
from app.services.prediction_evaluator import evaluate_prediction_severity


logger = logging.getLogger(__name__)


def save_prediction_and_notification(
    db: Session,
    dataset: UploadedDataset,
    prediction_data: PredictionCreate
) -> Prediction:
    """Save a prediction and its notification in one transaction.

    Company, factory and dataset IDs always come from ``dataset``.
    Raises ValueError, before anything is written, when the prediction
    names a different dataset or a record outside it.
    """

    if prediction_data.uploaded_dataset_id != dataset.id:
        raise ValueError("Prediction does not belong to this dataset")

    if prediction_data.record_index is not None:
        record_count = (
            len(dataset.records)
            if isinstance(dataset.records, list)
            else dataset.records_count
        )

        if prediction_data.record_index >= record_count:
            raise ValueError("Record index is outside the dataset range")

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

        prediction_id = new_prediction.id

        # Severity comes only from the validated label.
        severity = evaluate_prediction_severity(new_prediction)

        if severity is not None:
            create_alert_for_prediction(db, new_prediction, severity)

            label = new_prediction.prediction_label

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

    except Exception:
        db.rollback()
        raise

    # The transaction is committed. A failure to re-read the row must
    # not be reported as a failed save, or a retry would duplicate it.
    try:
        db.refresh(new_prediction)

    except Exception as error:
        logger.warning(
            "Prediction %s was saved but could not be reloaded: %s",
            prediction_id,
            type(error).__name__
        )

    return new_prediction
