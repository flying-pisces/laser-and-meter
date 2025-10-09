import pkgutil
from flask import current_app
from maskhub import models
from maskhub.lambdas import get_lambda_context
from maskhub.lambdas.scheduled import send_mail_and_return_error_code
import psiqtest
from sqlalchemy import func


def lambda_handler(event, context):
    """
    Function that runs every day to sync test methods from Psiqtest into MaskHub.
    """
    with get_lambda_context():
        try:
            current_app.logger.info("Importing test methods from Psiqtest")
            full_package_path = "/".join([psiqtest.__path__[0], "test_methods"])
            modules = get_modules([full_package_path])
            module_names = ["_".join([m.module_finder.path[len(full_package_path)+1:].replace("/", "_"), m.name]) if m.module_finder.path[len(full_package_path)+1:] else m.name for m in modules] # noqa
            current_app.logger.info(f"Comparing ({len(module_names)}) records from Psiqtest with existing Test Methods")
            db_modules = models.TestMethod.query.all()
            db_module_names = [tm.name for tm in db_modules]
            new_methods = [
                models.TestMethod(
                    name=name,
                    is_active=True
                )
                for name in module_names if name not in db_module_names
            ]
            deprecated_methods = [tm for tm in db_modules if tm.name in db_module_names and tm.name not in module_names]
            for tm in deprecated_methods:
                tm.updated_date = func.now()
                tm.is_active = False

            activated_methods = [tm for tm in db_modules if tm.name in db_module_names and tm.name in module_names and not tm.is_active] # noqa
            for tm in activated_methods:
                tm.updated_date = func.now()
                tm.is_active = True

            current_app.logger.info(f"Creating ({len(new_methods)}) new test methods and deprecating ({len(deprecated_methods)}) old test methods") # noqa
            models.db.session.add_all(new_methods)
            models.db.session.add_all(deprecated_methods)
            models.db.session.add_all(activated_methods)
            models.db.session.commit()
            return {"statusCode": 200}

        except Exception as e:
            current_app.logger.error(str(e))
            return send_mail_and_return_error_code(
                job_name="maskhub-update-testmethods"
            )

        finally:
            models.db.session.close()


def get_modules(paths):
    all_modules = list(pkgutil.iter_modules(paths))
    modules = [m for m in all_modules if not m.ispkg]
    for path in paths:
        modules += get_modules([path + f"/{m.name}" for m in all_modules if m.ispkg])
    return modules
