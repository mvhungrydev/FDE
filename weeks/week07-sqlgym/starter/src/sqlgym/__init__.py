"""sqlgym: SQL practice on the ShipFast dataset."""

import os

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://sqlgym:sqlgym@localhost:5432/sqlgym")
