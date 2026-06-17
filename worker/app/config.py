import os

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://pm25:pm25@localhost:5432/pm25geo")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
PM25_STREAM = os.getenv("PM25_STREAM", "pm25_jobs")
CONSUMER_GROUP = os.getenv("CONSUMER_GROUP", "pm25_processors")
CONSUMER_NAME = os.getenv("CONSUMER_NAME", "worker-1")
