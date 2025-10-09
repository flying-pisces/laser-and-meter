from maskhub.core.auth.providers import okta, keycloak

scopes = {"keycloak": "openid profile email", "okta": "openid profile email groups"}
providers = {"okta": okta, "keycloak": keycloak}
