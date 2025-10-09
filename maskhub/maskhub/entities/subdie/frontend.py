import io
import pandas as pd
from typing import Optional
import json
import ast
import sqlalchemy
from flask import send_file, request, flash, redirect, url_for, current_app

from maskhub import models
from maskhub.analysis_functions.utils.queries import (
    get_latest_por_analyses_for_subdie_id,
)
from maskhub.core.associations import (
    associate_dependents_to_reference_model,
)
from maskhub.mes.queries import execute_mes_query
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.entities.chip.search import get_screening_analysis_mapping
from maskhub.entities.subdie.forms import SubdieForm, SubdieScreeningForm
from maskhub.analysis_functions.screening.binning import extract_specs


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_url_rule(
            "/subdie/<int:subdie_id>/die_ranking_download",
            endpoint="subdie_die_ranking_download",
            view_func=die_ranking_download,
            methods=["GET"],
        )
        bp.add_crud_class(SubdieCrud)


class AnalysesScrollCard(cards.InfiniteScrollCard):
    name = "Subdie Analyses"

    def query(self, subdie):
        return get_latest_por_analyses_for_subdie_id(subdie.id)


class AnalysesTab(tabs.InfiniteScrollTab):
    target_model = models.Analysis

    def get_cards(self):
        yield AnalysesScrollCard(target_model=self.target_model)

    def count(self, subdie):
        return get_latest_por_analyses_for_subdie_id(subdie.id).count()


class DieRankingCard(cards.Card):
    template = "subdie/die_ranking.html"

    def load(self, subdie):
        screening_results = _get_subdie_die_ranking_results(subdie)
        return dict(screening_results=screening_results)


class DieRanking(tabs.BasicTab):
    title = "Die Ranking"
    icon = "fas fa-list-ol"
    name = "die_ranking"

    def get_cards(self):
        yield cards.Card(template="subdie/info.html")
        yield DieRankingCard()


class SubdieCrud(crud.Crud):
    model = models.Subdie
    form = SubdieForm

    def get_tabs(self):
        """Generates all the tabs"""
        yield SubdieOverviewTab()
        yield tabs.InfiniteScrollTab(models.Port)
        yield tabs.InfiniteScrollTab(models.Circuit)
        yield tabs.InfiniteScrollTab(models.SubassemblyDefinition, row_template="subassembly_definition/preview.html")
        yield tabs.InfiniteScrollTab(models.Chip, extra_data=get_screening_analysis_mapping)
        yield tabs.EditTab(form=self.form)
        yield AnalysesTab()
        yield DieRanking()
        yield tabs.InfiniteScrollTab(models.StandardTest, row_template="standard_test/preview.html")

    def edit(self, obj, form, *args, **kwargs):
        try:
            for key, val in form.data.items():
                if hasattr(obj, key) and val and val != getattr(obj, key):
                    setattr(obj, key, val)
            models.db.session.add(obj)

            standard_test_ids = [int(sti) for sti in form.data["standard_test_ids"]]
            association_rows = [{"dependent_model": models.StandardTest, "dependent_ids": standard_test_ids}]
            associate_dependents_to_reference_model(obj, association_rows)

            models.db.session.commit()
            flash(f"Updated {obj.model_name}: {obj.name}")
            return redirect(self.url("overview", obj.id))
        except (LookupError, sqlalchemy.exc.IntegrityError) as e:
            models.db.session.rollback()
            flash(f"Error creating {self.model_name}")
            flash(str(e))
            return redirect(request.referrer)


class PortGroupCard(cards.Card):
    template = "port/port_group.html"
    empty_message = "No port groups are defined for this subdie."

    def load(self, subdie):
        if subdie:
            port_group_data = _get_port_group_data(subdie)
            return dict(port_group_data=port_group_data)
        return dict()

    def is_empty(self, obj, data):
        return not bool(data.get("port_group_data"))


def _get_port_group_data(subdie: models.Subdie) -> None:
    ports = models.Port.query.filter(models.Port.subdie_id == subdie.id).all()

    port_group_data = {}

    for port in ports:
        if port.port_group_name in port_group_data:
            port_group_data[port.port_group_name].append(port)

        else:
            port_group_data[port.port_group_name] = [port]

    return port_group_data


def text_input_to_json(value):
    s = value.strip()
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        pass

    try:
        obj = ast.literal_eval(s)
    except Exception as e:
        raise ValueError(f"Invalid JSON/Python literal: {e}") from e

    return obj


class ScreeningSpecsCard(cards.Card):
    name = "screening_specs"
    template = "subdie/screening_binning_card.html"
    empty_message = "FOM Netlist and Bins are not set or not a compatible format"

    def load(self, subdie: models.Subdie):
        spec_dict = {}
        if subdie and subdie.fom_netlist and subdie.bins:
            try:
                fnd = text_input_to_json(subdie.fom_netlist)
                bins = text_input_to_json(subdie.bins)
                spec_dict = extract_specs(bins, fnd)
            except Exception:
                current_app.logger.warning("Cannot parse bin and fom for screening spec for (subdie=%s)", getattr(subdie, "id", None))
        return dict(spec_dict=spec_dict)

    def is_empty(self, obj, data):
        return len(data["spec_dict"]) == 0


class ConfigureScreeningFunctionCard(cards.FormCard):
    form = SubdieScreeningForm
    allow_post = True
    has_endpoint = True
    name = "configure_screening_function_card"
    template = "subdie/screening_card.html"

    def get_form(self, subdie: models.Subdie):
        standard_tests_ids_data = [str(st.id) for st in subdie.standard_tests]

        choices = models.StandardTest.query.filter(models.StandardTest.mask_id == subdie.mask_id).all()
        return self.form(
            analysis_configs=subdie.analysis_configs,
            fom_netlist=subdie.fom_netlist,
            bins=subdie.bins,
            standard_test_ids_selection=standard_tests_ids_data,
            standard_test_choices=choices,
        )

    def action(self, subdie: models.Subdie, form, **kwargs):
        subdie.analysis_configs = form.analysis_configs.data or {}
        subdie.fom_netlist = form.fom_netlist.data or {}
        subdie.bins = form.bins.data or {}
        standard_test_ids = [int(sti) for sti in form.data["standard_test_ids"]]
        association_rows = [{"dependent_model": models.StandardTest, "dependent_ids": standard_test_ids}]
        associate_dependents_to_reference_model(subdie, association_rows)
        try:
            models.db.session.add(subdie)
            models.db.session.commit()
        except Exception as e:
            flash(str(e), category="warning")
        return redirect(url_for("frontend.subdie", subdie_id=subdie.id))


class SubdieOverviewTab(tabs.OverviewTab):
    def get_cards(self):
        yield cards.Card("subdie/info.html")
        yield ScreeningSpecsCard()
        yield ConfigureScreeningFunctionCard()
        yield PortGroupCard()
        yield cards.InfiniteScrollCard(models.OpticalPath, row_template="optical_path/preview.html")


def die_ranking_download(subdie_id: int):
    subdie = models.Subdie.query.get_or_404(subdie_id)
    screening_results = _get_subdie_die_ranking_results(subdie)
    table = pd.DataFrame(screening_results)
    return send_file(
        io.BytesIO(table.to_csv(index=False).encode()),
        mimetype="text/csv",
        as_attachment=True,
        download_name=f"die_ranking_subdie_{subdie_id}.csv",
    )


def _get_subdie_die_ranking_results(subdie: models.Subdie) -> Optional[dict]:
    dfs = []
    analyses = get_latest_por_analyses_for_subdie_id(subdie.id).all()
    for analysis in analyses:
        analysis_df = analysis.output.get("df")
        if not analysis_df:
            continue
        else:
            try:
                df = pd.DataFrame(analysis_df)
                if "bin" in df.columns:
                    df = df[["die_x", "die_y", "ranking_overall", "bin"]]
                    df["passed_specs"] = df.apply(lambda x: False if x["bin"] == "C" or x["bin"] == "B" else True, axis=1)
                else:
                    df["bin"] = None
                    df = df[["die_x", "die_y", "ranking_overall", "bin"]]
                    df["passed_specs"] = df.apply(lambda x: False if pd.isna(x["ranking_overall"]) else True, axis=1)
            except Exception:
                continue

            df["analysis_id"] = analysis.id
            df["vendor_lot_name"] = analysis.wafer.lot.name
            df["lot_id"] = analysis.wafer.lot.id
            df["wafer_name"] = analysis.wafer.name
            df["wafer_id"] = analysis.wafer_id
            df["subdie_id"] = subdie.id
            df["subdie_name"] = subdie.name
            df["mes_id"] = subdie.mes_id
            df["mask_id"] = subdie.mask.id
            df["mask_name"] = subdie.mask.name
            df["project_id"] = subdie.mask.project.id
            df["project_name"] = subdie.mask.project.name
            df["reviewed_by_engineering"] = True if analysis.is_por else False
            dfs.append(df)
    if dfs:
        screening_df = pd.concat(dfs)
        wafer_names = screening_df.wafer_name.unique().tolist()
        mes_dic_list = _get_wafer_chip_statuses_from_mes(wafer_names)
        if mes_dic_list is None:
            screening_df["mes_status"] = "mes_down"
        else:
            if mes_dic_list != []:
                mes_df = pd.DataFrame(mes_dic_list)
                mes_df["wafer_name"] = mes_df.wafer_name.astype(str)
                mes_df["die_x"] = mes_df.die_x.astype(int)
                mes_df["die_y"] = mes_df.die_y.astype(int)
                mes_df["mes_id"] = mes_df.mes_id.astype(str)
                screening_df = pd.merge(
                    screening_df,
                    mes_df,
                    on=["wafer_name", "die_x", "die_y", "mes_id"],
                    how="left",
                )
            else:
                screening_df["mes_status"] = "undiced"

        screening_df["mes_status"] = screening_df.apply(
            lambda row: row["mes_status"] if pd.notna(row["mes_status"]) else "undiced",
            axis=1,
        )
        die_lookup = (
            models.Die.query.join(models.Wafer)
            .filter(models.Wafer.name.in_(wafer_names))
            .with_entities(models.Wafer.id, models.Die.id, models.Die.x, models.Die.y)
            .all()
        )
        die_dict = {(wafer_id, die_x, die_y): die_id for wafer_id, die_id, die_x, die_y in die_lookup}
        screening_df["die_id"] = screening_df.apply(lambda row: _get_die_id(row, die_dict), axis=1)
        screening_df = screening_df[screening_df["die_id"].notna()]
        screening_df = screening_df[
            [
                "vendor_lot_name",
                "wafer_name",
                "mes_id",
                "die_x",
                "die_y",
                "ranking_overall",
                "bin",
                "passed_specs",
                "reviewed_by_engineering",
                "project_name",
                "mask_name",
                "subdie_name",
                "lot_id",
                "wafer_id",
                "die_id",
                "mes_status",
                "analysis_id",
            ]
        ]
        screening_results = screening_df.sort_values(by=["vendor_lot_name", "wafer_name", "ranking_overall"]).to_dict(orient="records")
        return screening_results


def _get_wafer_chip_statuses_from_mes(wafer_names: list[str]) -> Optional[list]:
    query = """
            WITH Chipcount AS (
              SELECT
                C1.ContainerName,
                C.OriginalContainerId,
                COUNT(C.ContainerId) AS CHIPCOUNT
              FROM
                Cammes.Container C
              LEFT JOIN Cammes.psiContainerType CT
                ON CT.psiContainerTypeId = C.psiContainerTypeId
              LEFT JOIN Cammes.Container C1
                ON C1.ContainerId = C.OriginalContainerId
              WHERE
                CT.psiContainerTypeName = 'CHIP'
              GROUP BY
                C.OriginalContainerId,
                C1.ContainerName
            )
            SELECT
              CC.ContainerName AS wafer_name,
              REVERSE(
                PARSENAME(
                  REPLACE(
                    REVERSE(C.psiDieCoordinates), ',', '.'
                  ), 1
                )
              ) AS die_x,
              REVERSE(
                PARSENAME(
                  REPLACE(
                    REVERSE(C.psiDieCoordinates),',','.'
                  ), 2
                )
              ) AS die_y,
              C.psichipid AS mes_id,
              CASE
                WHEN C.Status = '1' THEN 'active'
                WHEN C.Status = '2' THEN 'closed'
                WHEN C.Status = '3' THEN 'shipped'
                WHEN C.Status = '4' THEN 'issued_component'
              END AS mes_status
            FROM
              Cammes.Container C
            LEFT JOIN Cammes.psiContainerType CT
              ON CT.psiContainerTypeId = C.psiContainerTypeId
            RIGHT JOIN Chipcount CC
              ON CC.OriginalContainerId = C.OriginalContainerId
            WHERE
              C.psiDieCoordinates IS NOT NULL AND
              CC.ContainerName IN %s
            """
    return execute_mes_query(query, (tuple(wafer_names),))


def _get_die_id(row: pd.Series, die_dict: dict) -> int:
    return die_dict.get((row["wafer_id"], row["die_x"], row["die_y"]))
