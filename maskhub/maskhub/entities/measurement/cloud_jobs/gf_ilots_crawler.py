import asyncio
import datetime
import gzip
import io
import json
import tempfile
import time
import zipfile
import zoneinfo
from collections import defaultdict
from functools import wraps
from pathlib import Path
from typing import Any

import asyncssh
import numpy as np
import pandas as pd
import requests
from flask import current_app
from pyparsing import (
    And,
    Group,
    OneOrMore,
    Optional,
    Or,
    ParseResults,
    Regex,
    StringEnd,
    Suppress,
    White,
    Word,
    alphanums,
    nums,
    restOfLine,
)
from pyparsing import (
    pyparsing_common as ppc,
)

from maskhub import jobs, models
from maskhub.lambdas import get_lambda_context, lambda_background_job
from maskhub.lambdas.scheduled import send_mail_and_return_error_code

GFID = 6195  # Hardcoded attachment ID in production for storing meta


class RetryableStatusCode(Exception):
    pass


retryable_exceptions = (RetryableStatusCode, requests.exceptions.ConnectionError)


# If credentials are expired (90 days)
# Rotate password: https://fs.eusgfoundries.com/adfs/portal/updatepassword
# Update secrets: https://us-west-2.console.aws.amazon.com/secretsmanager/listsecrets?region=us-west-2&search=all%3Dmaskhub
async def get_ssh_connection():
    user = current_app.config["GF_SFTP_USER"]
    password = current_app.config["GF_SFTP_PASSWORD"]
    host = current_app.config["GF_SFTP_HOST"]
    host_key = current_app.config["GF_SFTP_HOST_KEY_ED25519"]
    known_hosts = asyncssh.import_known_hosts(f"{host} ssh-ed25519 {host_key}")

    ssh = await asyncssh.connect(host, username=user, password=password, known_hosts=known_hosts)

    current_app.logger.info(f"Connected to {host}")

    return ssh


def retry(
    max_attempts=5,
    base_delay=1,
    backoff=2,
    retryable_exceptions=retryable_exceptions,
):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(max_attempts):
                try:
                    return func(*args, **kwargs)
                except retryable_exceptions as e:
                    if attempt == max_attempts - 1:
                        current_app.logger.error(f"Retrying failed after max attempts: {e}")
                        raise e

                    current_app.logger.error(f"Retrying... attempt {attempt + 1}/{max_attempts} failed: {e}")
                    time.sleep(base_delay * backoff ** attempt)
                except Exception as e:
                    current_app.logger.error(f"Non-retryable exception: {e}")
                    raise e
        return wrapper
    return decorator


def raise_for_status_retryable(response: requests.Response):
    if response.status_code in (413, 429, 500, 502, 503, 504):
        raise RetryableStatusCode(f"[{response.status_code}] - {response.text[:100]}")
    response.raise_for_status()


@retry()
def get_gf_ilots_meta(session: requests.Session):
    res = session.get(
        f"{current_app.config.get('API_URL')}/attachments/{GFID}",  # Hardcoded attachment ID
        headers={"X-API-KEY": current_app.config.get("LAMBDA_API_TOKEN")},
    )
    raise_for_status_retryable(res)
    current_app.logger.info(f"Got GF ILOTS meta from Maskhub https://maskhub.psiquantum.com/attachments/{GFID}")
    return res.json()["meta"]


@retry()
def put_gf_ilots_meta(session: requests.Session, meta: dict[str, Any]):
    res = session.put(
        f"{current_app.config.get('API_URL')}/attachments/{GFID}",  # Hardcoded attachment ID
        data={"meta": json.dumps(meta)},
        headers={"X-API-KEY": current_app.config.get("LAMBDA_API_TOKEN")},
    )
    raise_for_status_retryable(res)
    j = res.json()
    current_app.logger.info(f"Put GF ILOTS meta to Maskhub: https://maskhub.psiquantum.com/attachments/{j['id']}")
    return j


@retry()
def post_run(
    session: requests.Session,
    name: str,
    description: str,
    mask_id: int,
    config: str,
):
    current_app.logger.info(f"Post run {name}")
    res = session.post(
        f"{current_app.config.get('API_URL')}/runs",
        json={
            "name": name,
            "description": description,
            "mask_id": mask_id,
            "config": config,
        },
        headers={"X-API-KEY": current_app.config.get("LAMBDA_API_TOKEN")},
    )
    raise_for_status_retryable(res)
    j = res.json()
    current_app.logger.info(f"Posted run https://maskhub.psiquantum.com/runs/{j['id']}")
    return j


@retry()
def post_attachment(
    session: requests.Session,
    f: io.BytesIO,
    name: str,
    target_model_name: str,
    target_model_id: int,
    meta: str | None = None
):
    current_app.logger.info(f"Post attachment {name} to {target_model_name} {target_model_id}")
    if current_app.config["TESTING"]:
        return {}
    else:
        res = session.post(
            f"{current_app.config.get('API_URL')}/attachments",
            data={
                "name": name,
                "target_model_id": target_model_id,
                "target_model_name": target_model_name,
                "meta": meta,
            },
            files={"files": (name, f)},
            headers={"X-API-KEY": current_app.config.get("LAMBDA_API_TOKEN")},
        )
        raise_for_status_retryable(res)
        j = res.json()

        current_app.logger.info(
            f"Posted {len(j)} attachment{'s' if len(j) != 1 else ''} to target"
            f"https://maskhub.psiquantum.com/{target_model_name}s/{target_model_id}/attachments"
        )
        for a in j:
            current_app.logger.info(f"Posted attachment https://maskhub.psiquantum.com/attachments/{a['id']}")
        return j


@retry()
def get_attachments(
    session: requests.Session,
    target_model_name: str,
    target_model_id: int,
):
    res = session.get(
        f"{current_app.config.get('API_URL')}/attachments",
        params={"target_model_id": target_model_id, "target_model_name": target_model_name},
    )
    raise_for_status_retryable(res)
    current_app.logger.info(f"Got attachments https://maskhub.psiquantum.com/{target_model_name}s/{target_model_id}/attachments")
    return res.json()


def post_analysis_attachment(
    session: requests.Session,
    z: zipfile.ZipFile,
    fzi: zipfile.ZipInfo,
    package_name: str,
    data_name: str,
    run_id: int,
    mask_id: int,
) -> int:
    with io.BytesIO(z.read(fzi)) as b:
        attachment_meta = {
            "package_name": package_name,
            "data_name": data_name,
            "file_name": fzi.filename,
            "mask_id": mask_id,
        }
        r = post_attachment(
            session,
            b,
            "vendored_analysis.csv",
            models.Run.model_name,
            run_id,
            meta=json.dumps(attachment_meta),
        )
        a_id = r[0]["id"]
        current_app.logger.info(f"Posted attachment https://maskhub.psiquantum.com/attachments/{a_id}")
        return a_id


def post_data_attachment(
    session: requests.Session,
    z: zipfile.ZipFile,
    fzi: zipfile.ZipInfo,
    package_name: str,
    data_name: str,
    run_id: int,
    mask_id: int,
) -> int:
    with io.BytesIO() as b:
        with gzip.GzipFile(fileobj=b, mode="wb") as gz:
            gz.write(z.read(fzi))
        b.seek(0)
        attachment_meta = {
            "package_name": package_name,
            "data_name": data_name,
            "file_name": fzi.filename,
            "mask_id": mask_id,
            "trigger_gf_ilots_uploader": True,
        }
        r = post_attachment(
            session,
            b,
            f"{package_name}---{fzi.filename.replace('/', '-')}.gz",
            models.Run.model_name,
            run_id,
            meta=json.dumps(attachment_meta),
        )
        a_id = r[0]["id"]
        current_app.logger.info(f"Posted attachment https://maskhub.psiquantum.com/attachments/{a_id}")
        return a_id


@retry()
def get_run(session: requests.Session, run_id: int):
    res = session.get(f"{current_app.config.get('API_URL')}/runs/{run_id}")
    raise_for_status_retryable(res)
    current_app.logger.info(f"Got run https://maskhub.psiquantum.com/runs/{run_id}")
    return res.json()


@retry()
def get_attachment(session: requests.Session, attachment_id: int):
    res = session.get(
        f"{current_app.config.get('API_URL')}/attachments/{attachment_id}",
    )
    raise_for_status_retryable(res)
    current_app.logger.info(f"Got attachment https://maskhub.psiquantum.com/attachments/{attachment_id}")
    return res.json()


@retry()
def get_attachment_file(session: requests.Session, attachment_id: int):
    res = session.get(
        f"{current_app.config.get('API_URL')}/attachments/{attachment_id}/file",
    )
    raise_for_status_retryable(res)
    current_app.logger.info(f"Got file from attachment https://maskhub.psiquantum.com/attachments/{attachment_id}")
    return res


@retry()
def delete_attachment(session: requests.Session, attachment_id: int):
    res = session.delete(
        f"{current_app.config.get('API_URL')}/attachments/{attachment_id}",
        headers={"X-API-KEY": current_app.config.get("LAMBDA_API_TOKEN")},
    )
    raise_for_status_retryable(res)
    j = res.json()
    current_app.logger.info(f"Deleted attachment https://maskhub.psiquantum.com/attachments/{attachment_id}")
    return j


@retry()
def post_measurement(session: requests.Session, data: dict[str, Any], files: dict[str, tuple[str, io.BytesIO]]):
    """Post a measurement to Maskhub API.

    Retries multiple times on 5xx errors. For use in a single lambda that uploads multiple
    measurements where setting retry for the lambda as a whole isn't reasonable
    """
    res = session.post(
        f"{current_app.config.get('API_URL')[:-3]}/v3/measurements",
        data=data,
        files=files,
        headers={"X-API-KEY": current_app.config.get("LAMBDA_API_TOKEN")},
    )
    # Don't raise on e.g. duplicate measurements, just move on
    if res.status_code in (409,):
        current_app.logger.info(f"[{res.status_code}] - {res.text[:100]}")
        return {}
    raise_for_status_retryable(res)
    return res.json()


@retry()
def get_measurement(session: requests.Session, measurement_id: int):
    res = session.get(
        f"{current_app.config.get('API_URL')}/measurements/{measurement_id}",
    )
    raise_for_status_retryable(res)
    return res.json()


@retry()
def post_heartbeat(
    session: requests.Session,
    teststation_id: int = 11,
    status: str = "FINISHED",
    code: int = 0,
    wafer_id: int | None = None,
    die_id: int | None = None,
):
    res = session.post(
        f"{current_app.config.get('API_URL')}/heartbeats",
        json={
            "teststation_id": teststation_id,
            "status": status,
            "code": code,
            "wafer_id": wafer_id,
            "die_id": die_id,
        },
        headers={"X-API-KEY": current_app.config.get("LAMBDA_API_TOKEN")},
    )
    raise_for_status_retryable(res)
    j = res.json()
    current_app.logger.info(f"Posted heartbeat https://maskhub.psiquantum.com/heartbeats/{j['id']}")
    return j


@retry()
def trigger_maaf(session: requests.Session, run_id: int):
    res = session.post(
        f"{current_app.config.get('API_URL')}/runs/{run_id}/trigger_die_analysis_by_id",
        headers={"X-API-KEY": current_app.config.get("LAMBDA_API_TOKEN")},
    )
    raise_for_status_retryable(res)
    j = res.json()
    current_app.logger.info(f"Triggered MAAF for run https://maskhub.psiquantum.com/runs/{run_id}: {j}")
    return j


def lambda_handler(event, context):
    asyncio.run(gf_ilots_crawler(event, context))


async def gf_ilots_crawler(event, context):
    """Crawl the GF ILOTS SFTP server for new packages and mark them for ingestion into Maskhub.

    This function should strive to be simple and never fail, leaving the heavy lifting to later
    ingenstion functions.

    Scope: compare the subdirectories of `inbox` ("packages") with a list of already-processed
    packages on Maskhub. Each new package has a list of zip files which correspond to data for one
    wafer. A run is created in maskhub for each package, and an event lambda is queued for each
    data file in the package.
    """
    with get_lambda_context():
        try:
            session = requests.Session()

            meta = get_gf_ilots_meta(session)
            packages = meta.get("packages", [])
            in_progress = meta.get("in_progress", {})
            ignore = meta.get("ignore", [])
            failed = meta.get("failed", [])
            mask_id_map = meta["mask_id_map"]  # e.g. {"TS4QD03": 1205, ...} for Captain America
            disabled = meta.get("disabled")

            if disabled:
                current_app.logger.info("GF ILOTS crawler is disabled")
                return {"statusCode": 200}

            ssh = await get_ssh_connection()
            sftp = await ssh.start_sftp_client()
            await sftp.chdir("inbox")
            remote_packages = [q for q in await sftp.listdir() if q not in ['.', '..']]

            new_packages = []
            for p in remote_packages:
                if (
                    p not in packages and
                    p not in in_progress and
                    p not in ignore and
                    p not in failed
                ):
                    current_app.logger.info(f"Found new package: {p}")
                    new_packages.append(p)

            new_wafers = defaultdict(list)
            for p in new_packages:
                current_app.logger.info(f"Processing package {p}")
                await sftp.chdir(p)
                wafers = [v for v in await sftp.readdir() if v not in ['.', '..']]
                for w in wafers:
                    # packages have a weird metadata directory
                    if w.filename == "#INFO#":
                        continue
                    # we occasionally get empty zip files that won't work in the pipeline
                    if w.attrs.size > 0 and w.filename.endswith(".zip"):
                        new_wafers[p].append(w.filename)
                        current_app.logger.info(f"Found data {w}")
                    else:
                        current_app.logger.warning(f"Unexpected file in package {p}: {w}")
                await sftp.chdir("..")

            new_runs = {}
            for p, ws in new_wafers.items():
                # want "TS4QD__" from e.g. WTS2602-8XYA21423.015-51533881SVA0-TS4QD05-A2FAAU.AA01-20250203-175340.zip
                test_program_id = ws[0].split("-")[3]
                if "TS4QD" not in test_program_id:
                    current_app.logger.warning(f"Unexpected test program ID '{test_program_id}' from data file {ws[0]}")
                mask_id = mask_id_map.get(test_program_id)
                if not mask_id:
                    msg = (
                        f"Test program ID '{test_program_id}' not found in mask_id_map: "
                        f"https://maskhub.psiquantum.com/attachments/{GFID}/metadata"
                    )
                    current_app.logger.error(msg)
                    raise ValueError(msg)
                config = {"expected_wafers": len(ws)}
                ts = datetime.datetime.now(datetime.UTC).strftime("%Y%m%d%H%M%S")
                empty = "_EMPTY" if not ws else ""
                run_name = f"GF_ILOTS_{p}{empty}_{ts}"
                description = "GF ILOTS Crawler found no data in this package" if not ws else None
                r = post_run(
                    session,
                    run_name,
                    description=description,
                    mask_id=mask_id,
                    config=json.dumps(config),
                )
                run_id = r["id"]
                new_runs[p] = run_id

                # each (large, slow to download) zip file is processed in its own lambda
                for w in ws:
                    message_body = dict(
                        job_type=models.CloudJobType.storage.value,
                        target_model=models.Run.model_name,
                        package_name=p,
                        data_name=w,
                        run_id=run_id,
                        mask_id=mask_id,
                    )
                    jobs.enqueue_or_trigger(
                        gf_ilots_ingester,
                        name=f"Ingest GF ILOTS data {p}",
                        message_body=message_body,
                    )
            current_app.logger.info("Updated Maskhub with new packages and data to ingest")

            triggered = []
            for p, run_id in in_progress.items():
                all_attachments = get_attachments(session, models.Run.model_name, run_id)
                attachments = [a for a in all_attachments if a["meta"].get("trigger_gf_ilots_uploader")]
                if not attachments:
                    trigger_maaf(session, run_id)
                    triggered.append(p)
                    current_app.logger.info(f"Triggered MAAF for package {p}, https://maskhub.psiquantum.com/runs/{run_id}")
                else:
                    failed.append(p)
                    current_app.logger.error(f"Run failed ingestion/upload: https://maskhub.psiquantum.com/runs/{run_id}")

            meta["packages"] = list(set(packages) | set(triggered))
            meta["in_progress"] = new_runs
            meta["failed"] = failed
            put_gf_ilots_meta(session, meta)
            return {"statusCode": 200}

        except Exception:
            return send_mail_and_return_error_code(job_name="gf-ilots-crawler")
        finally:
            try:
                ssh.close()
                await ssh.wait_closed()
            except NameError:
                pass


@lambda_background_job(logger_name=__name__)
def event_lambda_handler(message_body, job_id):
    package_name = message_body["package_name"]
    data_name = message_body["data_name"]
    run_id = message_body["run_id"]
    mask_id = message_body["mask_id"]
    gf_ilots_ingester(package_name, data_name, run_id, mask_id, job_id=job_id)


def gf_ilots_ingester(
    package_name: str,
    data_name: str,
    run_id: int,
    mask_id: int,
    job_id=None,
):
    asyncio.run(
        gf_ilots_ingester_async(package_name, data_name, run_id, mask_id, job_id=job_id)
    )


async def gf_ilots_ingester_async(
    package_name: str,
    data_name: str,
    run_id: int,
    mask_id: int,
    job_id=None,
):
    try:
        jobs.set_progress(0, "Downloading data via SFTP", job_id)
        current_app.logger.info(f"Downloading {data_name} as part of https://maskhub.psiquantum.com/runs/{run_id}")
        session = requests.Session()
        ssh = await get_ssh_connection()
        sftp = await ssh.start_sftp_client()
        await sftp.chdir("inbox")
        await sftp.chdir(package_name)
        with tempfile.TemporaryDirectory() as _tmpdir:
            tmpdir = Path(_tmpdir)
            local_file = tmpdir / data_name
            await sftp.get(data_name, local_file)
            jobs.set_progress(10, "Downloaded data via SFTP", job_id)
            current_app.logger.info(f"Downloaded {package_name}/{data_name}")
            with open(local_file, "rb") as f:
                with zipfile.ZipFile(f, "r") as z:
                    n = len(z.filelist)
                    for i, fzi in enumerate(z.filelist):
                        current_app.logger.info(f"Processing file {i + 1}/{n}")
                        if fzi.filename.endswith(".csv"):
                            post_analysis_attachment(session, z, fzi, package_name, data_name, run_id, mask_id)
                        elif fzi.filename.endswith(".txt"):
                            post_data_attachment(session, z, fzi, package_name, data_name, run_id, mask_id)
                            # the attachment endpoint triggers processing on the attachment
                        else:
                            current_app.logger.warning(f"Unexpected file in package {package_name} - {data_name}: {fzi.filename}")
                        jobs.set_progress(10 + int(80 * i / n), f"Processed file {i + 1}/{n}", job_id)
        current_app.logger.info(f"Processed {package_name}/{data_name}")
        jobs.set_progress(100, "Done", job_id)
        return {"statusCode": 200}
    except Exception:
        return send_mail_and_return_error_code(job_name="gf-ilots-ingester")
    finally:
        try:
            ssh.close()
            await ssh.wait_closed()
        except NameError:
            pass


def trigger_gf_ilots_uploader(attachment: models.Attachment):
    if attachment.meta.get("trigger_gf_ilots_uploader"):
        message_body = dict(
            job_type=models.CloudJobType.storage.value,
            target_model=models.Run.model_name,
            attachment_id=attachment.id,
        )
        jobs.enqueue_or_trigger(
            gf_ilots_uploader,
            name=f"Upload GF ILOTS data {attachment.meta['data_name']}",
            message_body=message_body,
        )


def gf_ilots_uploader(
    attachment_id: int,
    job_id=None,
):
    jobs.set_progress(0, "Retrieving attachment data", job_id)
    session = requests.Session()
    r_attachment = get_attachment(session, attachment_id)
    data_name = r_attachment["meta"]["data_name"]
    file_name = r_attachment["meta"]["file_name"]
    mask_id = r_attachment["meta"]["mask_id"]
    run_id = r_attachment["target_model_id"]
    run_name = get_run(session, run_id)["name"]
    r_file = get_attachment_file(session, attachment_id)
    with io.BytesIO() as dl:
        for chunk in r_file.iter_content(chunk_size=8192):
            dl.write(chunk)
        dl.seek(0)
        jobs.set_progress(10, "Decompressing attachment data", job_id)
        with io.BytesIO() as b:
            with gzip.GzipFile(fileobj=dl) as gz:
                b.write(gz.read())
            b.seek(0)
            text = b.read().decode("utf-8")
    jobs.set_progress(20, "Decompressed attachment data", job_id)
    # data_name like WTS2602-8XYA21423.015-51533881SVA0-TS4QD05-A2FAAU.AA01-20250203-175340
    lot_name = data_name.split("-")[1]
    wafer_name = data_name.split("-")[2]
    site_xy = Path(file_name).stem
    site_x, site_y = map(lambda x: int(x[1:]), site_xy.split("_"))
    jobs.set_progress(30, "Getting GF ILOTS metadata from mask", job_id)
    mask_attachments = get_attachments(session, models.Mask.model_name, mask_id)
    try:
        ilots_attachment = [a for a in mask_attachments if a["name"] == "GF ILOTS"][0]
    except IndexError:
        raise ValueError(f"No 'GF ILOTS' attachment found for mask {mask_id}: https://maskhub.psiquantum.com/masks/{mask_id}")
    macro_to_device = ilots_attachment["meta"].get("macro_to_device", {})
    try:
        coordinate_transform = ilots_attachment["meta"]["coordinate_transform"]
    except KeyError:
        raise ValueError(
            f"No 'coordinate_transform' found in 'GF ILOTS' attachment for mask {mask_id}: "
            f"https://maskhub.psiquantum.com/masks/{mask_id}"
        )
    notch_down = ilots_attachment["meta"].get("notch_down", False)
    (
        gf_x_offset,
        gf_x_mult,
        x_center_offset,
        gf_y_offset,
        gf_y_mult,
        y_center_offset,
    ) = coordinate_transform
    die_x, die_y = (
        ((site_x - gf_x_offset) // gf_x_mult) + x_center_offset,
        ((site_y - gf_y_offset) // gf_y_mult) + y_center_offset,
    )
    if not notch_down:
        die_x, die_y = -die_y, die_x

    die_id = process_gf_die_data(
        session,
        text,
        mask_id,
        macro_to_device,
        run_name,
        lot_name,
        wafer_name,
        die_x,
        die_y,
        job_id=job_id,
    )

    # mark die completion
    jobs.set_progress(80, "Posting die completion heartbeat", job_id)
    post_heartbeat(session, die_id=die_id)

    jobs.set_progress(90, "Deleting attachment", job_id)
    delete_attachment(session, attachment_id)

    jobs.set_progress(100, "Done", job_id)
    return {"statusCode": 200}


def process_gf_die_data(
    session: requests.Session,
    text: str,
    mask_id: int,
    macro_to_device: dict[str, str],
    run_name: str,
    lot_name: str,
    wafer_name: str,
    die_x: int,
    die_y: int,
    test_station_name: str = "ILOTS Runner",
    job_id=None,
) -> int:
    jobs.set_progress(40, "Parsing data", job_id)
    parser = get_gf_datafile_parser()
    parsed_file = parser.parseString(text)
    d = defaultdict(list)
    for meas in parsed_file.whole_file:
        d[meas.macro].append(data_to_df(meas))
    for macro, dflist in d.items():
        d[macro] = pd.concat(dflist)
    jobs.set_progress(50, "Posting measurements", job_id)
    for macro, df in d.items():
        # Get device name
        if macro not in macro_to_device:
            device_name = macro
            current_app.logger.info(f"Macro {macro} not found in macro_to_device map; assuming device name is the same")
        else:
            device_name = macro_to_device[macro]
            current_app.logger.info(f"Macro's device name resolved to {macro_to_device[macro]}")

        with io.BytesIO(json.dumps({"data": df.to_dict(orient="split")}).encode()) as b:
            data = {
                "mask_id": mask_id,
                "run_name": run_name,
                "lot_name": lot_name,
                "wafer_name": wafer_name,
                "die_x": die_x,
                "die_y": die_y,
                "device_name": device_name,
                "type": "Spectrum",
                "test_station_name": test_station_name,
                "meta": {},
                "test_meta": {},
            }
            files = {"raw_data": ("raw_data.json", b)}
            r = post_measurement(session, data, files)
    # return die_id for die completion heartbeat
    return r["dies"][0]


def data_to_df(data):
    opt_in = data.device_in
    opt_out = data.device_out
    df = pd.DataFrame(
        {
            "optical_in": opt_in,
            "optical_out": opt_out,
            "wavelength_m": data.wavelength,
            "optical_power_dBm": linear_to_truncated_dBm(data.power),
        }
    )
    df["optical_in"] = df["optical_in"] - 1001
    df["optical_out"] = df["optical_out"] - 1001
    return df


def linear_to_truncated_dBm(t):
    t = np.array(t)
    # map any values of 0 to 1e-23 to avoid divide by zero errors
    t[t == 0] = 1e-23
    return 10 * np.log10(np.array(t) * 1000)


def get_gf_datafile_parser():
    identifier_chars = alphanums + "_"

    # BUGFIX: pyparsing_common.fnumber does not handle nan/inf
    float_str = Regex(r"(?i)[+-]?(\d+\.?\d*([e][+-]?\d+)?)|nan|inf").set_name("float_str").set_parse_action(ppc.convert_to_float)

    ident = Word(identifier_chars)

    sweep_settings = And(
        [
            ppc.number.setResultsName("wavelength_start"),
            "-",
            ppc.number.setResultsName("wavelength_stop"),
            "nm",
            "at",
            ppc.number.setResultsName("sweep_speed"),
            "nm/s,",
            ppc.fnumber.setResultsName("wavelength_step"),
            "nm,",
            ppc.fnumber.setResultsName("optical_power"),
            "W",
            Optional("," + ppc.fnumber.setResultsName("optical_power_dB") + "dB"),
            # TODO accept any number of fields here
        ]
    )

    def localized_datetime(*args):
        eastern_time = datetime.datetime(*args, tzinfo=zoneinfo.ZoneInfo("America/New_York"))
        utc_time = eastern_time.astimezone(zoneinfo.ZoneInfo("UTC"))
        return utc_time

    timestamp = And(
        [
            Word(nums),
            "/",
            Word(nums),
            "/",
            Word(nums),
            Word(nums),
            ":",
            Word(nums),
            ":",
            Word(nums),
        ]
    ).setParseAction(lambda t: localized_datetime(*map(int, [t[4], t[0], t[2], t[5], t[7], t[9]])))

    def transform_data(pr):
        wavelength, power = zip(*pr.asList())
        results = ParseResults()
        results["wavelength"] = wavelength
        results["power"] = power
        return results

    dataheader = Suppress("Ws`" + White() + "," + White() + "Pout")

    spectrum_data = float_str + Suppress(",") + float_str

    tech = "Tech:" + ident.setResultsName("tech")
    wafer = "Wafer:" + ident.setResultsName("wafer")
    macro = "Macro:" + ident.setResultsName("macro")
    device = (
        "Device:" + Suppress("port_") + ppc.integer.setResultsName("device_in") + Suppress("_") + ppc.integer.setResultsName("device_out")
    )
    dimen = "Dimen:" + ident.setResultsName("dimen")
    test = "Test:" + ident.setResultsName("test")
    plan = "Plan:" + ident.setResultsName("plan")
    job = "Job:" + ident.setResultsName("job")
    temp = "Temp:" + ppc.number.setResultsName("temp")
    comments = "Comments:" + sweep_settings
    measure_date = "MeasureDate:" + timestamp.setResultsName("measure_date")
    constants = "Constants:" + restOfLine.setResultsName("constants")
    loop_bias_conditions = "Loop Bias Conditions:" + Optional(ppc.fnumber).setResultsName("loop_bias_conditions")
    site = "Site:" + ppc.integer.setResultsName("site_x") + "," + ppc.integer.setResultsName("site_y")
    data = dataheader + OneOrMore(Group(spectrum_data), stopOn=Or(StringEnd(), "Tech:")).setParseAction(lambda t: transform_data(t))

    header = And(
        [
            tech,
            wafer,
            macro,
            device,
            dimen,
            test,
            plan,
            job,
            temp,
            comments,
            measure_date,
            constants,
            loop_bias_conditions,
            site,
        ]
    )

    dataset = header + data

    datafile = OneOrMore(Group(dataset), stopOn=StringEnd()).setResultsName("whole_file")

    return datafile
