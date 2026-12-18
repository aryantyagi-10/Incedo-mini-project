"""Phase 2 unit tests: knowledge docs, SQLite seed, and hybrid retriever."""

from __future__ import annotations

from pathlib import Path

import pytest
from src.db.database import get_connection
from src.db.seed import seed_database
from src.knowledge.retriever import HashingEmbedder, HybridRetriever


@pytest.mark.unit
def test_knowledge_docs_count_and_facts() -> None:
    docs = sorted(Path("data/knowledge").glob("*.md"))
    assert 12 <= len(docs) <= 15


@pytest.mark.unit
def test_seed_database_idempotent_and_customer_4821(tmp_path: Path) -> None:
    db_path = tmp_path / "acme.db"
    seed_database(db_path)
    seed_database(db_path)  # idempotent second run

    with get_connection(db_path) as conn:
        cust = conn.execute("SELECT * FROM customers WHERE customer_id = ?", ("4821",)).fetchone()
        assert cust is not None
        assert cust["plan"] == "Pro"

        payments = conn.execute(
            "SELECT * FROM payments WHERE customer_id = ? AND status = 'succeeded'",
            ("4821",),
        ).fetchall()
        assert len(payments) == 2
        assert payments[0]["amount_usd"] == 299.00
        assert payments[1]["amount_usd"] == 299.00


@pytest.mark.unit
def test_hybrid_retriever_relevant_and_irrelevant(tmp_path: Path) -> None:
    index_dir = tmp_path / "index"
    retriever = HybridRetriever(
        knowledge_dir=Path("data/knowledge"),
        index_dir=index_dir,
        similarity_threshold=0.30,
        embedder=HashingEmbedder(),
    )
    count = retriever.build_index()
    assert count >= 20

    # Reload from disk
    reloaded = HybridRetriever(
        knowledge_dir=Path("data/knowledge"),
        index_dir=index_dir,
        similarity_threshold=0.30,
        embedder=HashingEmbedder(),
    )
    assert reloaded.load_or_build() == count

    # Relevant query: refund policy
    res_refund = reloaded.search("double-charged duplicate charge refund policy", top_k=3)
    assert not res_refund.low_confidence
    assert any("refund_policy.md" in c.doc_name for c in res_refund.chunks)

    # Relevant query: SLA credit
    res_sla = reloaded.search("Pro plan 99.9% uptime SLA credit downtime", top_k=3)
    assert not res_sla.low_confidence
    assert any("sla_uptime_credits.md" in c.doc_name for c in res_sla.chunks)

    # Irrelevant query -> low_confidence=True
    res_none = reloaded.search("quantum teleportation recipe for mars colony", top_k=3)
    assert res_none.low_confidence is True
    assert res_none.chunks == []
