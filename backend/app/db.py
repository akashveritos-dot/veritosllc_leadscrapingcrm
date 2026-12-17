from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from . import config

engine = create_engine(config.env('DATABASE_URL'), pool_pre_ping=True)
Session = sessionmaker(engine)
