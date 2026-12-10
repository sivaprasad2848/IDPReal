
"""
Central catalog of supported external services.

The dependency analyzer identifies packages.
This catalog maps packages to deployable services.
The Compose generator consumes this metadata.
"""

SERVICE_CATALOG = {

    "postgresql": {
        "name": "PostgreSQL",
        "service_name": "db",
        "image": "postgres:16-alpine",
        "port": 5432,

        "container_environment": {
            "POSTGRES_DB": "${POSTGRES_DB:?Set POSTGRES_DB in .env}",
            "POSTGRES_USER": "${POSTGRES_USER:?Set POSTGRES_USER in .env}",
            "POSTGRES_PASSWORD": "${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD in .env}"
        },

        "environment": [
            "POSTGRES_DB",
            "POSTGRES_USER",
            "POSTGRES_PASSWORD"
        ],

        "app_environment": {
            "DB_HOST": "db",
            "DB_PORT": "5432",
            "DB_NAME": "${POSTGRES_DB:?Set POSTGRES_DB in .env}",
            "DB_USER": "${POSTGRES_USER:?Set POSTGRES_USER in .env}",
            "DB_PASSWORD": "${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD in .env}"
        },

        "volume": "/var/lib/postgresql/data",

        "healthcheck": [
            "CMD-SHELL",
            "pg_isready -U $${POSTGRES_USER} -d $${POSTGRES_DB}"
        ]
    },

    "mysql": {
        "name": "MySQL",
        "service_name": "mysql",
        "image": "mysql:8",
        "port": 3306,

        "container_environment": {
            "MYSQL_DATABASE": "${MYSQL_DATABASE:?Set MYSQL_DATABASE in .env}",
            "MYSQL_USER": "${MYSQL_USER:?Set MYSQL_USER in .env}",
            "MYSQL_PASSWORD": "${MYSQL_PASSWORD:?Set MYSQL_PASSWORD in .env}",
            "MYSQL_ROOT_PASSWORD": "${MYSQL_ROOT_PASSWORD:?Set MYSQL_ROOT_PASSWORD in .env}"
        },

        "environment": [
            "MYSQL_DATABASE",
            "MYSQL_USER",
            "MYSQL_PASSWORD",
            "MYSQL_ROOT_PASSWORD"
        ],

        "app_environment": {
            "DB_HOST": "mysql",
            "DB_PORT": "3306",
            "DB_NAME": "${MYSQL_DATABASE:?Set MYSQL_DATABASE in .env}",
            "DB_USER": "${MYSQL_USER:?Set MYSQL_USER in .env}",
            "DB_PASSWORD": "${MYSQL_PASSWORD:?Set MYSQL_PASSWORD in .env}"
        },

        "volume": "/var/lib/mysql",

        "healthcheck": [
            "CMD",
            "mysqladmin",
            "ping",
            "-h",
            "localhost"
        ]
    },

    "mongodb": {
        "name": "MongoDB",
        "service_name": "mongodb",
        "image": "mongo:7",
        "port": 27017,

        "container_environment": {},

        "environment": [],

        "app_environment": {
            "MONGO_URL": "mongodb://mongodb:27017/preview_db"
        },

        "volume": "/data/db",

        "healthcheck": [
            "CMD",
            "mongosh",
            "--quiet",
            "--eval",
            "db.adminCommand('ping')"
        ]
    },

    "redis": {
        "name": "Redis",
        "service_name": "redis",
        "image": "redis:7-alpine",
        "port": 6379,

        "container_environment": {},

        "environment": [],

        "app_environment": {
            "REDIS_HOST": "redis",
            "REDIS_PORT": "6379"
        },

        "volume": None,

        "healthcheck": [
            "CMD",
            "redis-cli",
            "ping"
        ]
    }
}


# Package-to-service detection rules.

PACKAGE_RULES = {

    "postgresql": {
        "python": [
            "psycopg2",
            "psycopg2-binary",
            "asyncpg"
        ],
        "node": [
            "pg",
            "postgres"
        ]
    },

    "mysql": {
        "python": [
            "mysqlclient",
            "pymysql",
            "aiomysql",
            "asyncmy"
        ],
        "node": [
            "mysql",
            "mysql2"
        ]
    },

    "mongodb": {
        "python": [
            "pymongo",
            "motor"
        ],
        "node": [
            "mongodb",
            "mongoose"
        ]
    },

    "redis": {
        "python": [
            "redis"
        ],
        "node": [
            "redis",
            "ioredis"
        ]
    }
}


def detect_services(python_packages, node_packages):

    detected_services = []

    for service_key, ecosystems in PACKAGE_RULES.items():

        matched_packages = []

        for package in ecosystems.get("python", []):
            if package in python_packages:
                matched_packages.append(package)

        for package in ecosystems.get("node", []):
            if package in node_packages:
                matched_packages.append(package)

        if not matched_packages:
            continue

        service = SERVICE_CATALOG[service_key].copy()

        service["key"] = service_key

        service["reason"] = (
            "Detected dependency: "
            + ", ".join(sorted(set(matched_packages)))
        )

        detected_services.append(service)

    return detected_services
