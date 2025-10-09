def init(bp):
    """Create user-related stuff"""
    bp.add_url_rule(
        "/health",
        endpoint="health",
        view_func=get_health_status,
        methods=["GET"],
    )


def get_health_status():
    """Just an endpoint for the load balancer to ping"""
    return {"statusCode": 200}
