import redis
from datetime import timedelta
from flask_caching import Cache
from flask_session import Session

cache = Cache(config={"CACHE_TYPE": "RedisCache"})


def init_app(app):
    """Configures redis and flask_caching"""
    # If testing, use a fake redis instance
    if app.config["TESTING"]:
        import fakeredis

        app.redis = fakeredis.FakeStrictRedis()

    else:
        # if local or testing disabled auth in staging or production, there is no elasticache configuration
        if app.config.get("DISABLE_AUTH"):
            password = None
        else:
            password = app.config.get("CACHE_REDIS_PASSWORD", None)

        redis_config = {
            "host": app.config.get("CACHE_REDIS_HOST", "localhost"),
            "port": app.config.get("CACHE_REDIS_PORT", 6379),
        }
        # for staging and production, we need to encrypt requests - auth token setup needed for ssl
        # https://gitlab.psiquantum.com/hardware/tm/maskhub/-/snippets/120

        if password:
            redis_config["password"] = password
            redis_config["ssl"] = True

        app.redis = redis.StrictRedis(**redis_config, ssl_check_hostname=False)

        # Set CACHE_OPTIONS for flask_caching accordingly for decorator - auth token setup needed for ssl
        app.config["CACHE_OPTIONS"] = {"ssl": True} if password else {}

        # Share sessions via redis and/or elasticache
        app.config["SESSION_TYPE"] = "redis"
        app.config["SESSION_REDIS"] = app.redis
        app.config["SESSION_PERMANENT"] = False
        app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=24)
        Session(app)

    cache.init_app(app)
