"""Complete PAWhere mirror for Traccar tables outside the custom core schema.

Traccar source tables are always read-only. Missing pw_ tables inherit source
columns, defaults, checks, primary keys, and indexes through PostgreSQL LIKE.
"""
import psycopg
from psycopg import sql

from .config import settings
from .pw_database import connect


CORE_SOURCES = {"tc_devices", "tc_positions", "tc_users", "tc_geofences", "tc_events"}


def _source_tables(connection) -> list[str]:
    return [
        row["tablename"]
        for row in connection.execute(
            """
            SELECT tablename FROM pg_tables
            WHERE schemaname='public' AND tablename LIKE 'tc\\_%'
            ORDER BY tablename
            """
        ).fetchall()
        if row["tablename"] not in CORE_SOURCES
    ]


def _columns(connection, table: str) -> list[str]:
    return [
        row["column_name"]
        for row in connection.execute(
            """
            SELECT column_name FROM information_schema.columns
            WHERE table_schema='public' AND table_name=%s
            ORDER BY ordinal_position
            """,
            (table,),
        ).fetchall()
    ]


def _primary_key(connection, table: str) -> list[str]:
    return [
        row["attname"]
        for row in connection.execute(
            """
            SELECT a.attname
            FROM pg_index i
            JOIN LATERAL unnest(i.indkey) WITH ORDINALITY AS k(attnum, ord) ON TRUE
            JOIN pg_attribute a ON a.attrelid=i.indrelid AND a.attnum=k.attnum
            WHERE i.indrelid=%s::regclass AND i.indisprimary
            ORDER BY k.ord
            """,
            (table,),
        ).fetchall()
    ]


def _success(connection, resource: str, count: int, last_id: int = 0) -> None:
    connection.execute(
        """
        INSERT INTO pw_sync_state(
            resource, last_id, last_run_at, last_success_at,
            records_synced, last_error, updated_at
        ) VALUES (%s, %s, NOW(), NOW(), %s, NULL, NOW())
        ON CONFLICT (resource) DO UPDATE SET
            last_id=EXCLUDED.last_id, last_run_at=NOW(), last_success_at=NOW(),
            records_synced=pw_sync_state.records_synced + EXCLUDED.records_synced,
            last_error=NULL, updated_at=NOW()
        """,
        (resource, last_id, count),
    )


def _error(resource: str, error: Exception) -> None:
    try:
        with connect() as connection:
            connection.execute(
                """
                INSERT INTO pw_sync_state(resource, last_run_at, last_error, updated_at)
                VALUES (%s, NOW(), %s, NOW())
                ON CONFLICT (resource) DO UPDATE SET
                    last_run_at=NOW(), last_error=EXCLUDED.last_error, updated_at=NOW()
                """,
                (resource, f"{type(error).__name__}: {error}"[:2000]),
            )
    except Exception:
        pass


def _select_expressions(table: str, columns: list[str]):
    expressions = []
    for column in columns:
        # Never duplicate private keys or third-party API credentials into PAWhere.
        if table == "tc_keystore" and column == "privatekey":
            expressions.append(sql.SQL("decode('5245444143544544', 'hex')"))
        elif table == "tc_servers" and column == "bingkey":
            expressions.append(sql.SQL("NULL"))
        else:
            expressions.append(sql.Identifier(column))
    return sql.SQL(", ").join(expressions)


def migrate_mirror() -> int:
    created_or_verified = 0
    with connect() as connection:
        for source in _source_tables(connection):
            target = "pw_" + source[3:]
            connection.execute(
                sql.SQL(
                    "CREATE TABLE IF NOT EXISTS {} "
                    "(LIKE {} INCLUDING DEFAULTS INCLUDING CONSTRAINTS INCLUDING INDEXES)"
                ).format(sql.Identifier(target), sql.Identifier(source))
            )
            columns = _columns(connection, source)
            primary_key = _primary_key(connection, source)
            if not primary_key and "id" in columns:
                # tc_actions has an ID but no declared source primary key.
                duplicates = connection.execute(
                    sql.SQL(
                        "SELECT COUNT(*) AS count FROM "
                        "(SELECT id FROM {} GROUP BY id HAVING COUNT(*)>1) AS d"
                    ).format(sql.Identifier(source))
                ).fetchone()["count"]
                if duplicates == 0:
                    connection.execute(
                        sql.SQL("CREATE UNIQUE INDEX IF NOT EXISTS {} ON {} (id)").format(
                            sql.Identifier(f"idx_{target}_source_id"), sql.Identifier(target)
                        )
                    )
            connection.execute(
                "INSERT INTO pw_sync_state(resource) VALUES (%s) ON CONFLICT (resource) DO NOTHING",
                (f"mirror:{source}",),
            )
            created_or_verified += 1
    return created_or_verified


def _sync_table(connection, source: str) -> int:
    target = "pw_" + source[3:]
    with connection.transaction():
        columns = _columns(connection, source)
        primary_key = _primary_key(connection, source)
        if not primary_key and "id" in columns:
            primary_key = ["id"]
        identifiers = sql.SQL(", ").join(map(sql.Identifier, columns))
        expressions = _select_expressions(source, columns)
        last_id = 0

        if primary_key:
            key_identifiers = sql.SQL(", ").join(map(sql.Identifier, primary_key))
            non_key_columns = [column for column in columns if column not in primary_key]
            if non_key_columns:
                assignments = sql.SQL(", ").join(
                    sql.SQL("{}=EXCLUDED.{}").format(sql.Identifier(column), sql.Identifier(column))
                    for column in non_key_columns
                )
                conflict_action = sql.SQL("DO UPDATE SET {}").format(assignments)
            else:
                conflict_action = sql.SQL("DO NOTHING")
            result = connection.execute(
                sql.SQL(
                    "INSERT INTO {} ({}) SELECT {} FROM {} "
                    "ON CONFLICT ({}) {}"
                ).format(
                    sql.Identifier(target), identifiers, expressions,
                    sql.Identifier(source), key_identifiers, conflict_action,
                )
            )
            comparisons = sql.SQL(" AND ").join(
                sql.SQL("source.{}=target.{}").format(sql.Identifier(column), sql.Identifier(column))
                for column in primary_key
            )
            connection.execute(
                sql.SQL("DELETE FROM {} AS target WHERE NOT EXISTS "
                        "(SELECT 1 FROM {} AS source WHERE {})").format(
                    sql.Identifier(target), sql.Identifier(source), comparisons
                )
            )
            if "id" in columns:
                last_id = int(
                    connection.execute(
                        sql.SQL("SELECT COALESCE(MAX(id), 0) AS value FROM {}").format(
                            sql.Identifier(source)
                        )
                    ).fetchone()["value"]
                )
        else:
            # Traccar relationship tables have no primary key. Replace each small
            # relationship set atomically instead of risking duplicate NULL keys.
            connection.execute(sql.SQL("DELETE FROM {}").format(sql.Identifier(target)))
            result = connection.execute(
                sql.SQL("INSERT INTO {} ({}) SELECT {} FROM {}").format(
                    sql.Identifier(target), identifiers, expressions, sql.Identifier(source)
                )
            )

        _success(connection, f"mirror:{source}", result.rowcount, last_id)
        return result.rowcount


def _fingerprints(connection, tables: list[str]) -> dict:
    if not tables:
        return {}
    selections = []
    for table in tables:
        if table in {"tc_keystore", "pw_keystore"}:
            row_json = sql.SQL(
                "json_build_object('id', t.id, 'publickey', t.publickey, "
                "'privatekey', decode('5245444143544544', 'hex'))"
            )
        else:
            row_json = sql.SQL("row_to_json(t)")
        selections.append(
            sql.SQL(
                "SELECT {} AS name, COUNT(*) AS rows, "
                "COALESCE(SUM(hashtext({}::text)), 0) AS hash FROM {} AS t"
            ).format(sql.Literal(table), row_json, sql.Identifier(table))
        )
    query = sql.SQL(" UNION ALL ").join(selections)
    return {
        row["name"]: (row["rows"], row["hash"])
        for row in connection.execute(query).fetchall()
    }


def sync_all_mirrors() -> dict:
    results = {}
    with connect() as connection:
        sources = _source_tables(connection)
        source_fingerprints = _fingerprints(connection, sources)
        targets = ["pw_" + source[3:] for source in sources]
        target_fingerprints = _fingerprints(connection, targets)
        changed = 0
        for source in sources:
            target = "pw_" + source[3:]
            if source_fingerprints.get(source) == target_fingerprints.get(target):
                results[target] = "unchanged"
                continue
            try:
                results[target] = _sync_table(connection, source)
                changed += 1
            except (psycopg.Error, RuntimeError, OSError) as error:
                _error(f"mirror:{source}", error)
                results[target] = f"ERROR: {error}"
        _success(connection, "mirror:all", changed, 0)
    return results
