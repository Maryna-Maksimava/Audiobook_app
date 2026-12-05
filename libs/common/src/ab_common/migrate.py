"""Apply db/migrations/<schema>/NNNN_*.sql in order. Version table per schema.

usage: python -m ab_common.migrate <migrations_dir>      (env: MIGRATOR_DSN)
"""
import os
import pathlib
import sys

import psycopg


def run(root: pathlib.Path, dsn: str) -> int:
    n = 0
    with psycopg.connect(dsn, autocommit=True) as c:
        for sdir in sorted(p for p in root.iterdir() if p.is_dir()):
            schema = sdir.name
            c.execute(f'create table if not exists "{schema}".schema_migrations '
                      "(version text primary key, applied_at timestamptz not null default now())")
            done = {r[0] for r in c.execute(f'select version from "{schema}".schema_migrations')}
            for f in sorted(sdir.glob("*.sql")):
                if f.stem in done:
                    continue
                with c.transaction():
                    c.execute(f'set local search_path to "{schema}"')
                    c.execute(f.read_text())
                    c.execute(f'insert into "{schema}".schema_migrations(version) values (%s)', (f.stem,))
                print(f"applied {schema}/{f.name}")
                n += 1
    print(f"migrations: {n} applied")
    return 0


if __name__ == "__main__":
    sys.exit(run(pathlib.Path(sys.argv[1]), os.environ["MIGRATOR_DSN"]))
