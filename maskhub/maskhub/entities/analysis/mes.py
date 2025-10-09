import json
import pandas as pd
import requests
import simplejson
from flask import current_app
from maskhub import models
from maskhub.entities.analysis.decoder import NaNEncoder
from maskhub.mes.auth import get_basic_auth
from sqlalchemy import tuple_


def push_chip_ranking_data_to_mes(analysis: models.Analysis) -> int | None:
    server = current_app.config.get("MES_CONTAINER_SERVER")
    chip_ranking_array = _denormalize_chip_ranking_analysis(analysis)
    if server and current_app.config.get("MES_USER") and chip_ranking_array:
        url = f"{server}/api/psiDieRankingUpdate/SubmitpsiChipRanking".replace(":8081/", ":9095/")
        params = {
            "wafer_name": analysis.wafer.name,
            "analysis_id": analysis.id,
            "chip_ranking": json.loads(simplejson.dumps(chip_ranking_array, ignore_nan=True, cls=NaNEncoder)),
        }
        response = requests.post(url, json=params, auth=get_basic_auth())
        return response


def _denormalize_chip_ranking_analysis(analysis) -> list:
    analysis_df = analysis.output.get("df")
    if analysis_df:
        try:
            df = pd.DataFrame(analysis_df)
            available_columns = df.columns
            bin_col = "bin" if "bin" in available_columns else "bins"
            if "ranking_overall" in available_columns:
                df = df[["die_x", "die_y", "ranking_overall", bin_col]]
                df.rename(columns={"ranking_overall": "ranking"}, inplace=True)
                df["ranking"] = df["ranking"].astype("Int64")
            else:
                df = df[["die_x", "die_y", bin_col]]
            df["subdie_mes_id"] = analysis.subdie.mes_id
            df["passed_specs"] = df[bin_col].apply(lambda x: 1 if x == "A" else 0)
            df["reviewed_by_engineering"] = 1 if analysis.is_por is True else 0
            if "bin" != bin_col:
                df.rename(columns={bin_col: "bin"}, inplace=True)
            df = df.drop_duplicates()
            df.fillna({"bin": ""}, inplace=True)
            _create_missing_dies(analysis, df)
            return df.to_dict(orient="records")
        except Exception as e:
            current_app.logger.warning(f"Could not denormalize chip ranking analysis to push to MES: {str(e)}")
            return []

    return []


def _create_missing_dies(analysis: models.Analysis, analysis_df: pd.DataFrame):
    die_pairs = [(row.die_x, row.die_y) for _, row in analysis_df.iterrows()]

    existing_dies = (
        models.Die.query.join(models.Wafer)
        .filter(models.Wafer.id == analysis.wafer.id)
        .filter(tuple_(models.Die.x, models.Die.y).in_(die_pairs))
        .all()
    )

    existing_die_pairs = {(die.x, die.y) for die in existing_dies}
    missing_die_pairs = set(die_pairs) - existing_die_pairs

    if missing_die_pairs:
        dies_to_create = [
            models.Die(name=f"Die_{die_x}_{die_y}", wafer_id=analysis.wafer.id, x=die_x, y=die_y) for die_x, die_y in missing_die_pairs
        ]
        models.db.session.add_all(dies_to_create)
        models.db.session.commit()
