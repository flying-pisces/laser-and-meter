"""
Code to run arbitrary SQL queries.
This is dangerous, we take the following measures to mitigate risk:
- The query is rolled back and never comitted
- If we are running against postgres, we run the transaction in readonly mode
- We set a conservative timeout to prevent long blocking operations
"""

from flask import render_template, current_app, url_for, redirect, send_file, request
import io
from maskhub import forms
from maskhub import models
import sqlalchemy
import hashlib
import pandas as pd
from werkzeug.datastructures import MultiDict
from sqlalchemy import create_engine

MAX_RESULTS = 10000


def init(bp):
    """Add my URL rules to a blueprint"""
    bp.add_url_rule("/sql", endpoint="sql", view_func=sql, methods=["GET", "POST"])
    bp.add_url_rule("/sql/<sql_hash>", endpoint="sql_hash", view_func=sql_hash)
    bp.add_url_rule("/sql/<sql_hash>/csv", endpoint="sql_csv", view_func=sql_csv)


def get_results(query):
    """Gets results in a transaction, being careful to be readonly"""
    # Check config
    readonly_uri = current_app.config["SQLALCHEMY_DATABASE_URI_READONLY"]
    if not readonly_uri:
        return [], "No readonly credentials configured"

    # Connect to the database with readonly credentials
    engine = create_engine(readonly_uri)
    with engine.connect() as con:
        con.execute(sqlalchemy.text("BEGIN TRANSACTION"))

        # If we are using postgres we can be safer
        if models.db.engine.name == "postgresql":
            timeout = current_app.config["USER_SQL_TIMEOUT"]
            con.execute(sqlalchemy.text("SET TRANSACTION READ ONLY"))
            con.execute(sqlalchemy.text(f"SET statement_timeout={timeout}"))

        # Handle a diversity of errors
        try:
            results, error = con.execute(sqlalchemy.text(query.replace("\r", " ").replace("\n", " "))), None
            columns = results.keys()
            results = [dict(zip(columns, row)) for row in results.fetchall()]
            results = results[:MAX_RESULTS]
        except sqlalchemy.exc.ProgrammingError as e:
            results, error = [], e.orig
        except sqlalchemy.exc.OperationalError as e:
            results, error = [], e.orig
        except sqlalchemy.exc.ResourceClosedError as e:
            results, error = [], e
        except Exception as e:
            results, error = [], e

        con.execute(sqlalchemy.text("ROLLBACK"))

    engine.dispose()
    return results, error


def sql():
    """Run arbitrary sql"""
    form = forms.SQLForm(request.form if request.method == "POST" else request.args)
    raw_sql = form.query.data
    if raw_sql:
        sql_hash = hashlib.md5(raw_sql.encode()).hexdigest()
        current_app.redis.set(f"sql/{sql_hash}", raw_sql)
        return redirect(url_for("frontend.sql_hash", sql_hash=sql_hash))
    return render_template("sql/view.html", form=form)


def sql_hash(sql_hash):
    """Given a hash, run the query and render it"""
    raw_sql = current_app.redis.get(f"sql/{sql_hash}").decode()
    row_count = len(raw_sql.split("\n")) + 1
    form = forms.SQLForm(MultiDict(dict(query=raw_sql)))
    results, error = get_results(form.query.data)
    return render_template(
        "sql/view.html",
        form=form,
        results=results,
        error=error,
        row_count=row_count,
        sql_hash=sql_hash,
    )


def sql_csv(sql_hash):
    """Given a hash, run the query and render it"""
    raw_sql = current_app.redis.get(f"sql/{sql_hash}").decode()
    results, error = get_results(raw_sql)
    return download_as_csv(results)


def download_as_csv(results):
    df = pd.DataFrame(results)
    outfile = io.BytesIO()
    df.to_csv(outfile, index=False)
    outfile.seek(0)
    return send_file(
        outfile,
        mimetype="text/csv",
        as_attachment=True,
        download_name="results.csv",
    )
