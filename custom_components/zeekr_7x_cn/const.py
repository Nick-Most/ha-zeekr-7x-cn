"""Constants for the Zeekr (China / zeekrlife) integration."""
from __future__ import annotations

DOMAIN = "zeekr_7x_cn"

# --- api-gw-toc.zeekrlife.com (auth gateway — fully reversed & working) ---
BASE_URL = "https://api-gw-toc.zeekrlife.com"
APP_VERSION = "5.0.8"
APP_TYPE = "android"
APP_CODE = "toc_android_zeekrapp"
X_CA_KEY = "APP-SIGN-SECRET-KEY"
PLATFORM = "ANDROID"
REQUEST_ORIGINAL = "zeekr-app"
RISK_VERSION = "1"
# prod MSE token (Network.MSE); EnvUtilsKt.setEnvironmentParam always returns the prod lambda.
MSE_TOKEN = (
    "MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCz09z6e9WOcNq+nUMX8Vq1Xe2EmJxuR3Xbture"
    "DCS90dfkok"
)

SECRET_CONFIG_URL = "/zeekrlife-app-user/v1/user/pub/secretConfig"
SMS_CODE_URL = "/zeekrlife-app-user/v1/user/pub/sms/authCode"
LOGIN_URL = "/zeekrlife-app-user/v1/user/pub/login/mobile"
LOGIN_CHECK_URL = "/zeekrlife-app-user/v1/user/check/logined"

# --- config entry keys ---
CONF_MOBILE = "mobile"
CONF_REGION_CODE = "region_code"
CONF_UTDID = "utdid"
CONF_JWT = "jwt_token"
CONF_MODEL = "model"
CONF_SDK = "android_sdk"
CONF_IP = "ip"

# --- auth method: SMS/SNC (default) vs GRIC ---
CONF_AUTH_METHOD = "auth_method"
AUTH_SMS = "sms"
AUTH_GRIC = "gric"
# GRIC entry: owner-pasted refreshToken + per-car x-vehicle-identifier
CONF_GRIC_REFRESH_TOKEN = "gric_refresh_token"
CONF_GRIC_ACCESS_TOKEN = "gric_access_token"
CONF_VEHICLE_IDENTIFIER = "vehicle_identifier"
# SMS/SNC entry: the GW3 token pair, so a restart (or a kicked GW1 jwt) does not
# force a new SMS login. The refresh token ROTATES -- persist it every time.
CONF_TSP_ACCESS_TOKEN = "tsp_access_token"
CONF_TSP_REFRESH_TOKEN = "tsp_refresh_token"

DEFAULT_REGION = "86"
DEFAULT_MODEL = "Pixel 6"
DEFAULT_SDK = "34"
DEFAULT_IP = "192.168.1.100"

UPDATE_INTERVAL_SECONDS = 300

# --- galaxy TSP telemetry gateway (NOT yet reversed — see STATUS.md) ---
GALAXY_BASE_URL = "https://galaxy-api-gw-toc.geely.com"
