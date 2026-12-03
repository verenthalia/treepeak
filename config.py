"""Tree Peak settings and source mappings.

No passwords/tokens are baked into this repository. Use .env locally.
periode, nama negara, nama driver, jumlah fitur, konfigurasi mysql
"""
from pathlib import Path
import os
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / '.env')

DB_HOST = os.getenv('DB_HOST','127.0.0.1')
DB_PORT = int(os.getenv('DB_PORT','3307'))
DB_USER = os.getenv('DB_USER','root')
DB_PASSWORD = os.getenv('DB_PASSWORD','')
DB_NAME = os.getenv('DB_NAME','dw_treepeak_fact_dim_only')
CLOUD_MODE = os.getenv('TREEPEAK_CLOUD','false').lower() in ('1','true','yes')
AUTH_DB_NAME = os.getenv('AUTH_DB_NAME','treepeak_auth')
DB_SSL_CA = os.getenv('DB_SSL_CA','')
DB_SSL_CA_PEM = os.getenv('DB_SSL_CA_PEM','')

def db_connect_args():
    if not CLOUD_MODE:
        return {}
    if DB_HOST.lower() in ('localhost','127.0.0.1','::1') or DB_USER.lower() == 'root' or not DB_PASSWORD:
        raise RuntimeError('Cloud memerlukan host MySQL online, akun non-root dan password.')
    import certifi
    import ssl
    context = ssl.create_default_context(cafile=DB_SSL_CA or certifi.where())
    if DB_SSL_CA_PEM:
        context.load_verify_locations(cadata=DB_SSL_CA_PEM)
    return {'connect_timeout': 12, 'ssl': context}

SMTP_HOST = os.getenv('SMTP_HOST','')
SMTP_PORT = int(os.getenv('SMTP_PORT','587'))
SMTP_USER = os.getenv('SMTP_USER','')
SMTP_PASSWORD = os.getenv('SMTP_PASSWORD','')
SMTP_FROM = os.getenv('SMTP_FROM','')
APP_BASE_URL = os.getenv('APP_BASE_URL','http://localhost:8506').rstrip('/')
ALLOW_SIGNUP = os.getenv('ALLOW_SIGNUP','true').lower() in ('1','true','yes')
ADMIN_SIGNUP_CODE = os.getenv('ADMIN_SIGNUP_CODE', '').strip()

YEARS = list(range(2001,2025))
CARBON_THRESHOLD = 'umd_tree_cover_density_2000__threshold'
CARBON_PREFIX = 'gfw_forest_carbon_gross_emissions_'
DRIVER_MAP = {
    'Logging': 'logging',
    'Wildfire': 'wildfire',
    'Hard commodities': 'hard_commodities',
    'Permanent agriculture': 'permanent_agriculture',
    'Shifting cultivation': 'shifting_cultivation',
    'Settlements & Infrastructure': 'settlements_infrastructure',
    'Other natural disturbances': 'other_natural_disturbances',
}
DRIVER_NAMES = list(DRIVER_MAP.values())
DRIVER_KEYS = {v:k for k,v in DRIVER_MAP.items()}
YEAR_METRICS = [f'{x}_ha' for x in DRIVER_NAMES] + ['gross_emissions_mg_co2e','export_value_1000_usd']
WIDE_NAMES = [f'{d}_{year}' for d in DRIVER_NAMES for year in YEARS] + [f'carbon_{y}' for y in YEARS] + [f'export_{y}' for y in YEARS]

# Explicit one-to-one aliases provided by the three source publishers.
COUNTRY_ALIAS = {
 'Brunei Darussalam':'Brunei',
 'China, Taiwan Province of':'Taiwan',
 "Democratic People's Republic of Korea":'North Korea',
 'Iran (Islamic Republic of)':'Iran',
 "Lao People's Democratic Republic":'Laos',
 'Republic of Korea':'South Korea',
 'Syrian Arab Republic':'Syria',
 'Türkiye':'Turkey',
 'Viet Nam':'Vietnam',
}
ISO3 = {
 'Brunei':'BRN','Taiwan':'TWN','North Korea':'PRK','South Korea':'KOR',
 'Iran':'IRN','Laos':'LAO','Syria':'SYR','Turkey':'TUR',
 'Vietnam':'VNM',
}

EXPECTED_COLS = {
 'drivers': ['country','subnational1','threshold','driver','year','tc_loss_ha'],
 'carbon': ['country','subnational1',CARBON_THRESHOLD,'umd_tree_cover_extent_2000__ha',
            'gfw_aboveground_carbon_stocks_2000__Mg_C',
            'avg_gfw_aboveground_carbon_stocks_2000__Mg_C_ha-1',
            'gfw_forest_carbon_gross_emissions__Mg_CO2e_yr-1',
            'gfw_forest_carbon_gross_removals__Mg_CO2_yr-1',
            'gfw_forest_carbon_net_flux__Mg_CO2e_yr-1']
            + [f'{CARBON_PREFIX}{y}__Mg_CO2e' for y in range(2001,2026)],
 'export': ['Domain Code','Domain','Area Code (M49)','Area','Element Code','Element',
            'Item Code','Item','Year Code','Year','Unit','Value',
            'Flag','Flag Description','Note']
}

# Reference-only environmental subset; active K-Means uses WIDE_NAMES (all 3 datasets).
ENV_WIDE_NAMES = [f"{d}_{y}" for d in DRIVER_NAMES for y in YEARS] + [f"carbon_{y}" for y in YEARS]
ENV_YEAR_METRICS = [f"{d}_ha" for d in DRIVER_NAMES] + ["gross_emissions_mg_co2e"]

# 38-country study population from the previous FAOSTAT Asia input.
ASIA_STUDY_COUNTRIES = ('Afghanistan', 'Armenia', 'Azerbaijan', 'Bangladesh', 'Bhutan', 'Brunei', 'Cambodia', 'China', 'Cyprus', 'Georgia', 'India', 'Indonesia', 'Iran', 'Israel', 'Japan', 'Jordan', 'Kazakhstan', 'Kyrgyzstan', 'Laos', 'Lebanon', 'Malaysia', 'Mongolia', 'Myanmar', 'Nepal', 'North Korea', 'Pakistan', 'Philippines', 'Singapore', 'South Korea', 'Sri Lanka', 'Syria', 'Taiwan', 'Tajikistan', 'Thailand', 'Turkey', 'Turkmenistan', 'Uzbekistan', 'Vietnam')
