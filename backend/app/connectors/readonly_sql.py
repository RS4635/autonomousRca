"""SQLGlot validation and transaction-level read-only execution for SQL sources."""

from dataclasses import dataclass
import hashlib
import json
import logging
from typing import Any

import sqlglot
from sqlalchemy import Engine, text
from sqlglot import exp

from app.connectors.http import ConnectorError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ReadOnlySqlPolicy:
    allowed_tables: frozenset[str]
    max_rows: int = 1000
    timeout_ms: int = 5000
    allowed_functions: frozenset[str] = frozenset({
        "count", "sum", "avg", "min", "max", "lower", "upper", "coalesce",
        "nullif", "date_trunc", "current_timestamp",
    })

    def __post_init__(self) -> None:
        if not self.allowed_tables:
            raise ValueError("at least one source table must be allowlisted")
        if not 1 <= self.max_rows <= 10_000:
            raise ValueError("max_rows must be between 1 and 10000")
        if not 100 <= self.timeout_ms <= 30_000:
            raise ValueError("timeout_ms must be between 100 and 30000")

    def validate(self, query: str) -> str:
        if not query or len(query) > 100_000:
            raise ConnectorError("sql_query_size_rejected")
        try:
            parsed = sqlglot.parse(query, read="postgres")
        except sqlglot.errors.ParseError as exc:
            raise ConnectorError("sql_parse_rejected") from exc
        if len(parsed) != 1 or not isinstance(parsed[0], exp.Select):
            raise ConnectorError("sql_read_only_select_required")
        statement = parsed[0]
        if statement.find(exp.Into) or statement.find(exp.Lock) or statement.find(exp.Command):
            raise ConnectorError("sql_unsafe_clause_rejected")
        for function in statement.find_all(exp.Func):
            name = function.sql_name().casefold()
            if name not in self.allowed_functions:
                raise ConnectorError("sql_function_not_allowlisted")

        cte_names = {cte.alias_or_name.casefold() for cte in statement.find_all(exp.CTE)}
        for table in statement.find_all(exp.Table):
            name = table.name.casefold()
            if name in cte_names:
                continue
            qualified = ".".join(part.casefold() for part in (table.db, table.name) if part)
            if name not in self.allowed_tables and qualified not in self.allowed_tables:
                raise ConnectorError("sql_table_not_allowlisted")

        limit = statement.args.get("limit")
        if limit is None:
            statement = statement.limit(self.max_rows)
        else:
            try:
                requested = int(limit.expression.this)
            except (AttributeError, TypeError, ValueError):
                requested = self.max_rows
            if requested > self.max_rows:
                statement = statement.limit(self.max_rows)
        return statement.sql(dialect="postgres")


class ReadOnlySqlExecutor:
    """Execute validated SELECTs in PostgreSQL read-only transactions only."""

    def __init__(self, engine: Engine, policy: ReadOnlySqlPolicy) -> None:
        if engine.dialect.name != "postgresql":
            raise ValueError("read-only SQL execution requires a PostgreSQL engine")
        self.engine = engine
        self.policy = policy

    def execute(self, query: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        query_digest = hashlib.sha256(query.encode("utf-8")).hexdigest()
        try:
            safe_query = self.policy.validate(query)
        except ConnectorError:
            logger.warning(json.dumps({"event": "source_sql_read_rejected", "query_sha256": query_digest},
                                      separators=(",", ":"), sort_keys=True))
            raise
        query_digest = hashlib.sha256(safe_query.encode("utf-8")).hexdigest()
        try:
            with self.engine.connect() as connection:
                transaction = connection.begin()
                try:
                    connection.exec_driver_sql("SET TRANSACTION READ ONLY")
                    connection.exec_driver_sql(
                        f"SET LOCAL statement_timeout = {self.policy.timeout_ms}"
                    )
                    result = connection.execute(text(safe_query), params or {})
                    rows = [dict(row) for row in result.mappings().fetchmany(self.policy.max_rows)]
                    logger.info(json.dumps({"event": "source_sql_read_completed", "query_sha256": query_digest,
                                            "result_count": len(rows)}, separators=(",", ":"), sort_keys=True))
                    return rows
                finally:
                    transaction.rollback()
        except ConnectorError:
            raise
        except Exception as exc:
            logger.warning(json.dumps({"event": "source_sql_read_failed", "query_sha256": query_digest},
                                      separators=(",", ":"), sort_keys=True))
            raise ConnectorError("sql_read_failed") from exc
