from maskhub import (
    jobs,
    measurement_plots,
    models,
    storage
)


def render_measurement_thumbnail(measurement_id, job_id=None):
    """Renders a thumbnail with progress updates"""
    jobs.set_progress(0, "Rendering...", job_id)
    measurement = models.Measurement.query.get_or_404(measurement_id)
    image = measurement_plots.get_measurement_plot(measurement)

    if image:
        jobs.set_progress(50, "Storing...", job_id)
        storage.store_measurement_thumbnail(measurement_id, image)

    jobs.set_progress(100, "Done.", job_id)


def trigger_render_measurement_thumbnail(measurement):
    """Launch a background job to render the thumbnail to S3"""
    job_type = models.CloudJobType.storage.value

    message_body = dict(
        measurement_id=measurement.id,
        job_type=job_type,
        target_model=models.Measurement.model_name,
    )
    jobs.enqueue_or_trigger(
        render_measurement_thumbnail,
        name=f"Rendering thumbnail for measurement #{measurement.id}",
        message_body=message_body,
    )
