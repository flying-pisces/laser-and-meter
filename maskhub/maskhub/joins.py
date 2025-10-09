"""
Functions for automatically generating joins between tables
TODO: add an option to restrict to non-nullable relationships?
"""

import sys
from maskhub import models
from sqlalchemy.inspection import inspect
from collections import defaultdict

# Stores the graph model of the schema
GRAPH = None

ALL_DIRECTIONS = {"MANYTOMANY", "ONETOMANY", "MANYTOONE"}

# When calculating children of an object, these models will be ignored
IGNORE_CHILDREN = {models.CellReference}

# These relationships won't be used for automatic multi-step joins
IGNORE_RELS = {
    models.CellReference.cell,
    models.MaskhubUser.favourites,
    models.TestRequest.compatible_stations,
    models.TestRequestStatusChange.user,
    models.SubassemblyTestRequestStatusChange.user,
    models.TestStation.test_requests,
    models.StandardTest.compatible_stations,
}

# These routes are a last resort
AVOID = {
    "Analysis.measurement",
    "Analysis.die",
    "Analysis.run",
    "Analysis.wafer",
    "Analysis.dataset",
    "Analysis.device",
    "Analysis.device_group",
    "Analysis.attachment",
    "Subdie.analysis",
    "Project.runs",
    "TestRequest.runs",
    "SubassemblyTestRequest.runs",
    "DataSet.measurements",
    "DataSet.analysis",
    "StandardTest.devices",
    "Wafer.heartbeats",
    "Heartbeat.wafer",
    "Die.heartbeats",
    "Heartbeat.die",
    "Subdie.chips",
    "TestStation.standard_tests",
    "TestStation.subassembly_standard_tests",
    "StandardTest.test_requests",
    "Run.test_request",
    "Run.subassembly_test_request",
    "TestRequest.data_sets",
    "DataSet.test_requests",
    "StandardTest.device_groups",
    "TestRequest.wafers",
    "TestRequest.dies",
    "Wafer.test_requests",
    "Die.test_requests",
    "StandardTest.subdies",
    "Subdie.standard_tests",
}


class JoinError(Exception):
    """Raised when we can't find a way to join"""


def init_app(app):
    """Initialize on an app context"""
    construct_lookup_tables()
    app.add_template_global(sys.modules[__name__], "joins")


def construct_lookup_tables():
    """Constructs a graph giving connections between models"""
    global GRAPH
    GRAPH = {}
    for mapper in models.db.Model.registry.mappers:
        model = mapper.class_
        if model:
            GRAPH[model] = defaultdict(set)
            for relationship in inspect(model).relationships.values():
                if relationship.class_attribute not in IGNORE_RELS:
                    GRAPH[model][relationship.entity.class_].add(relationship)


def allow_relationship(target, relationship, visited, forbid, allow_nulls=True):
    """Check if a relationship is a valid step when searching"""
    if target in visited:  # Don't move to sites that have already been visited
        return False
    if relationship.direction.name in forbid:  # Don't move along forbidden paths
        return False
    if not allow_nulls:  # If we are requiring that the path is not nullable
        if relationship.direction.name == "MANYTOMANY":
            return False
        if relationship.class_attribute.expression.right.nullable:
            return False
    return True


def bfs(a, b, forbid=None, allow_nulls=True, avoid_rels=None):
    """Finds a path from A to B, via breadth-first search"""
    visited = set([a])  # Keep track of sites that have been visited
    forbid = forbid or set()  # Sites that are forbidden
    avoid_rels = avoid_rels or set()
    queue = [(a, None)]  # Queue format is [(node, edge), (node, edge)...]
    route = {}  # Keeps a map of the path taken

    while queue:
        location, edge = queue.pop()
        if location is b:
            # Walk back along the route to the start
            path, site = [], b
            while site is not a:
                path.insert(0, route[site][1].class_attribute)
                site = route[site][0]
            return path

        # Try all allowed connections
        for target, rels in GRAPH[location].items():
            for rel in rels:
                if str(rel) not in avoid_rels:
                    if allow_relationship(target, rel, visited, forbid, allow_nulls):
                        if edge is None or allow_direction(edge, rel):
                            visited.add(target)
                            route[target] = (location, rel)
                            queue.insert(0, (target, rel))

    return None


def path(a, b, forbid=None, allow_nulls=True):
    """Uses BFS to find a 'nice" path from a to b"""
    # Try to find paths which avoid the bad routes
    for avoid_rels in AVOID, set():
        # First try to find a path without nulls in it
        path = bfs(a, b, forbid=None, allow_nulls=False, avoid_rels=avoid_rels)
        if path:
            return path

        # Then optionally try to find a path with nulls/many-to-manys in it
        if allow_nulls:
            path = bfs(a, b, forbid=None, allow_nulls=True, avoid_rels=avoid_rels)
            if path:
                return path

    raise JoinError(f"Can't find a way to join from {a.model_name} to {b.model_name}")


def allow_direction(first, second):
    """
    Checks if a path contains a forbidden change of direction.
    This removes path which would join in an unreasonably broad way.

    Changing direction from ONETOMANY -> MANYTOONE is allowed.
    For instance, Run -(12M)-> Measurement -(M21)-> Die -(M21)-> Wafer is allowed
    whereas, Run -(M21)-> Project -(M21)-> Lot -(12M)-> Wafer is not allowed

    Using shorter strings would be more efficient but has negligible impact on performance in practice.
    """
    return not (first.direction.name == "MANYTOONE" and second.direction.name == "ONETOMANY")


def query(model, *relatives, forbid=None):
    """Generate a query against A, joined to any number of other models"""
    q = model.query
    seen = set()
    for relative in relatives:
        for relationship in path(model, relative, forbid or set()):
            if relationship not in seen:
                q = q.join(relationship)
                seen.add(relationship)
    return q


def children(model, allow_nulls=True):
    """Finds all children of a model"""
    visited = set([model])  # Keep track of sites that have been visited
    queue = [(model, None)]  # Queue format is [(node, edge), (node, edge)...]

    while queue:
        location, edge = queue.pop()

        # Try all allowed connections
        for target, relationships in GRAPH[location].items():
            for rel in relationships:
                if rel.direction.name == "ONETOMANY":  # We don't use m2m for children
                    if allow_relationship(target, rel, visited, set(), allow_nulls):
                        visited.add(target)
                        queue.insert(0, (target, rel))

    return visited - set([model])


def breadcrumb(obj):
    """Gets all parents of a model, assumes that eager loading already happened"""
    model = obj.model
    visited = set([model])  # Keep track of sites that have been visited
    queue = [(model, None)]  # Queue format is [(node, edge), (node, edge)...]
    route = {}  # Keeps a map of the path taken

    while queue:
        location, edge = queue.pop()

        # Try all allowed connections
        dead_end = True
        for target, relationships in GRAPH[location].items():
            for rel in relationships:
                if rel.direction.name == "MANYTOONE":  # We don't use m2m for children
                    if allow_relationship(target, rel, visited, set(), False):
                        route[location] = (target, rel)
                        queue.insert(0, (target, rel))
                        dead_end = False

        # We are interested in dead ends as these correspond to the top of a tree
        if dead_end:
            # Walk back along the route to the start
            path, site = [obj], model
            crumb = obj
            while site in route:
                crumb = getattr(crumb, route[site][1].key)
                path.append(crumb)
                site = route[site][0]
            return path[::-1]

    raise JoinError("Couldn't construct a breadcrumb")
