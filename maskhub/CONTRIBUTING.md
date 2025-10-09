## General Guidelines

* It must always be possible to run the application on a laptop without an internet connection. Do not introduce changes that would break this. It's okay if we lose some functionality - e.g. calls to third-party APIs or tests that depend on the production database - but the app must start and be usable with local mock data.

* Prefer boring functions over OOP abstractions, within reason

* Try not to introduce PsiQuantum-specific terminology and structure into the codebase. Building complex semiconductor chips is not a PsiQuantum-specific activity, and so our naming, datastructures and so on should be as Platonic as possible. This will make it easier for new users and contributors to understand the codebase, and will help to avoid too much strong coupling of subsystems.

* Names are not identifiers. Names are not metadata. NAMES ARE NOT IDENTIFIERS. NAMES ARE NOT METADATA. Refer to things by the primary key, which is always unique, always immutable, and always an integer. Names should default to being mutable and untrusted, even if you sometimes pretend that they are unique or create database constraints which try to make them unique. API endpoints and frontend views should us the integer ID in the URL, like `/run/123/overview`. NOT `run/pete's special run/overview`. "I don't know the ID of the object" - in that case, look it up using the API. I cannot stress this enough.

* There is a very consistent underlying structure in pretty much all of the data that we process, where objects have an auto-incrementing integer ID (`id`), a human-readable `name` and `description`, and often some free-form JSONB metadata (`meta`). Maskhub is set up to make it easy to do CRUD operations on these things. Don't reinvent the wheel!

* Avoid integrating parallel universes. As an example, the legacy analysis platform, PsiDa, is a parallel universe with its own infrastructure which MaskHub needs to support. This creates a huge overhead and should be a last resort. Try to integrate the code in MaskHub and use its infrastructure.

* Avoid workarounds. Especially with naming and data structures - try to implement things "the obvious way" rather than working around existing mess or redundant conventions.

* `models.py` is sacrosanct. Changes to `models.py` are very difficult to revert, because they get frozen into the database.
   * When making changes in `models.py`, think really, really hard about how you are naming things and the general data structure that you are adopting. Get it right the first time.
   * Please read [the top comment in models.py](https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/models.py)

* Maskhub tries to avoid Javascript. This is not because we dislike Javascript (we [love](https://gitlab.psiquantum.com/hardware/tm/maskhub/-/blob/master/maskhub/static/js/gdsview.js) Javascript) but is simply because we want to write less code, because we have a small team. We use [HTMX](https://htmx.org/essays/hateoas/) for interactivity, which hopefully limits our dependencies and means that we can mostly just write Python and Jinja templates.
* API and frontend are separate systems. The frontend code serves HTML. The API code serves JSON. The frontend does not consume the API. This is a [deliberate design decision](https://max.engineer/server-informed-ui).

## Repository Structure

MaskHub is transitioning to a new repository structure to improve branch management and simplify rebasing as our team grows.

In the updated structure, core functionalities leveraged across all models and views will be housed in the `maskhub/core` directory.

As part of this transition, analytics developers should organize their models into individual folders within `maskhub/entities`. Each folder should contain all data modules, classes, and functions relevant to that specific database model.

Tests should also follow a similar structure.

To streamline development and keep branches isolated, MaskHub now automatically registers your model's API endpoints, frontend blueprints, and search engine. For it to work properly, **you need to ensure specific modules are placed at the top level of your model’s folder and the file contain the correct class names within them**. Below is an example of the required structure:

    maskhub/
    └── entities/
        └── <model_name>/
            ├── __init__.py
            ├── frontend.py
            ├── apiv2.py  (and/or apiv3.py)
            └── search.py

### Frontend Blueprints
Include a `frontend.py` file with a class named `Blueprints` which inherits from `maskhub.core.frontend.ModelBlueprints`. This class should include your CRUD class and URL rules.

`frontend.py`:

    from maskhub.core import frontend


    class Blueprints(frontend.ModelBlueprints):
        def init(bp):
            bp.add_crud_class(<ModelCrud>)
            bp.add_url_rule(...)

### API Endpoints
Include a `apiv2.py` and/or `apiv3.py` file which contains a class named `APIEndpoints` which inherits from `maskhub.core.api.v2.ModelAPIv2` or `maskhub.core.api.v3.ModelAPIv3` classes.

`apiv2.py`:

    from maskhub.core.api.v2 import ModelAPIv2
    from maskhub.core.api.v2 import crud


    class APIEndpoints(ModelAPIv2):
        def init(api):
            api.add_namespace(...)
            crud.autocrud(...)

`apiv3.py`:

    from maskhub.core.api.v3 import ModelAPIv3


    class APIEndpoints(ModelAPIv3):
        def init(api):
            api.add_namespace(...)

We are hoping to consolidate both these files into `api.py` in the future.

### Search Navigation

Include a `search.py` file which contains a class named `Search` which inherits from `maskhub.core.search.Search`.

`search.py`:

    from maskhub import models
    from maskhub.core import search


    class Search(search.Search):
        model = models.<Model>

These files can contain other classes or functions, but you must not change the file names or the class names. Only the top-level modules in each model folder are considered for automatic imports.

## Deep-Dives

* [Quickstart](README.md##core-devs-quickstart)
* [Application Configuration](maskhub/core/configs/README.md)
* [Database Migrations](migrations/README.md)
