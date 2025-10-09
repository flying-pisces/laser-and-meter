from datetime import datetime, timedelta, timezone
from flask import current_app
from maskhub.core.aws import get_s3_client

BUCKET = "analytics-mbe-data-warehouse"
MAX_AGE_WEEKS = 20.0
THREE_DAYS_IN_WEEKS = 3 / 7


def s3_files_matching_station(station_name: str, num_weeks=MAX_AGE_WEEKS):
    return [
        file_metadata["Key"]
        for file_metadata in s3_file_metadata_matching_station(station_name, num_weeks)
    ]


def recently_updated_s3_files(stations, num_weeks=THREE_DAYS_IN_WEEKS):
    return {
        station: s3_file_metadata_matching_station(station.name, num_weeks)
        for station in stations
    }


def s3_file_metadata_matching_station(station_name: str, num_weeks=MAX_AGE_WEEKS):
    client = get_s3_client(current_app)
    prefix = f"{station_name}/"
    response = client.list_objects(Bucket=BUCKET, Prefix=prefix, Delimiter="/")
    date_cutoff = datetime.utcnow() - timedelta(weeks=num_weeks)
    date_cutoff = date_cutoff.replace(tzinfo=timezone.utc)
    return [
        f
        for f in response.get("Contents", [])
        if f["LastModified"] > date_cutoff and f["Key"][-1] != "/"
    ]


def get_metrology_data_file_contents(filename):
    client = get_s3_client(current_app)
    s3_obj = client.get_object(Bucket=BUCKET, Key=filename)
    return s3_obj["Body"]
