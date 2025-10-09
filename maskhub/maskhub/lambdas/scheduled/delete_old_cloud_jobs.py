from maskhub.lambdas.scheduled import run_job_query


def lambda_handler(event, context):
    return run_job_query(
        job_name="delete_old_cloud_jobs",
        query=(
            """
            DELETE FROM cloud_job
            WHERE submitted_at <= NOW() - INTERVAL '3 months'
            """
        ),
    )
