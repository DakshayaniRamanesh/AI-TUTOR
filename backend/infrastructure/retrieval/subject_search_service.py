from __future__ import annotations
from contextlib import closing
from pathlib import Path
import sqlite3
import threading
from typing import TYPE_CHECKING, List, Dict, Optional

from backend.infrastructure.persistence.database import get_db_path
if TYPE_CHECKING:
    from .subject_vector_store import SubjectVectorStore

class SubjectSearchService:
    """
    Canonical subject search service implementing Hybrid Search (Exact Title + FTS + Vector).
    Results are strictly subject-scoped, merged, and deduplicated.
    """
    
    def __init__(self, vector_store: Optional[SubjectVectorStore] = None, db_path=None, *, strict_lexical=False):
        if vector_store is None:
            from .subject_vector_store import SubjectVectorStore
            vector_store = SubjectVectorStore()
        self.vector_store = vector_store
        self.strict_lexical = strict_lexical
        self.db_path = db_path or get_db_path()
        self._diagnostics = threading.local()

    def _connect(self):
        if self.strict_lexical:
            return sqlite3.connect(Path(self.db_path).resolve().as_uri() + '?mode=ro', uri=True)
        return sqlite3.connect(self.db_path)

    @property
    def last_retrieval_mode(self):
        return getattr(self._diagnostics, 'mode', 'not_searched')

    @last_retrieval_mode.setter
    def last_retrieval_mode(self, mode):
        self._diagnostics.mode = mode
        
    def _exact_title_search(self, subject_id: str, query_text: str, top_k: int = 5, material_id=None) -> List[Dict]:
        """Check if query explicitly refers to an uploaded material by title/filename (e.g. 'Tutorial 1')."""
        results = []
        try:
            with closing(self._connect()) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                cursor.execute("""SELECT id, filename FROM materials
                    WHERE subject_id = ? AND (? IS NULL OR id = ?) ORDER BY id""",
                    (subject_id, material_id, material_id))
                materials = cursor.fetchall()
                matched_mat_ids = []
                q_lower = query_text.lower()

                for m in materials:
                    fname = (m["filename"] or "").lower()
                    base_name = fname.rsplit(".", 1)[0]
                    if base_name and len(base_name) >= 3 and base_name in q_lower:
                        matched_mat_ids.append(m["id"])
                    elif "tutorial 1" in q_lower and ("tutorial" in fname or "tut1" in fname or "1" in fname):
                        matched_mat_ids.append(m["id"])

                # Also search chunk document titles
                cursor.execute("""
                    SELECT DISTINCT c.material_id, c.document_title
                    FROM subject_chunks c JOIN materials m ON m.id = c.material_id AND m.subject_id = c.subject_id
                    WHERE c.subject_id = ? AND c.document_title IS NOT NULL
                        AND (? IS NULL OR c.material_id = ?) ORDER BY c.material_id, c.document_title
                """, (subject_id, material_id, material_id))
                for row in cursor.fetchall():
                    dtitle = (row["document_title"] or "").lower()
                    if dtitle and len(dtitle) >= 3 and dtitle in q_lower:
                        if row["material_id"] not in matched_mat_ids:
                            matched_mat_ids.append(row["material_id"])

                for mat_id in matched_mat_ids:
                    cursor.execute("""
                        SELECT id as chunk_id, text, document_title, chapter, section, 
                               content_type, page_number, material_id
                        FROM subject_chunks
                        WHERE material_id = ? AND subject_id = ?
                        ORDER BY page_number ASC, id
                        LIMIT ?
                    """, (mat_id, subject_id, top_k))
                    for row in cursor.fetchall():
                        results.append({
                            "id": row["chunk_id"],
                            "text": row["text"],
                            "document_title": row["document_title"],
                            "chapter": row["chapter"],
                            "section": row["section"],
                            "page_number": row["page_number"],
                            "content_type": row["content_type"],
                            "material_id": row["material_id"],
                            "subject_id": subject_id,
                            "source": "exact_title",
                            "score": 2.0
                        })
        except Exception as e:
            if self.strict_lexical:
                raise
            print(f"[SubjectSearchService] Exact title search error: {e}")
        return results

    def _fts_search(self, subject_id: str, query_text: str, top_k: int = 5, material_id=None) -> List[Dict]:
        """Perform SQLite FTS5 lexical search strictly scoped to subject_id."""
        results = []
        try:
            safe_query = ''.join(c if c.isalnum() else ' ' for c in query_text).strip()
            if not safe_query:
                return results
                
            match_query = ' OR '.join([f'"{word}"*' for word in safe_query.split() if len(word) >= 2])
            if not match_query:
                return results
            
            with closing(self._connect()) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                
                sql = """
                    SELECT c.id AS chunk_id, c.text, c.document_title, c.chapter, c.section,
                           c.content_type, c.page_number, c.material_id
                    FROM subject_chunks_fts f
                    JOIN subject_chunks c ON f.chunk_id = c.id AND f.subject_id = c.subject_id
                    JOIN materials m ON m.id = c.material_id AND m.subject_id = c.subject_id
                    WHERE subject_chunks_fts MATCH ? AND c.subject_id = ?
                        AND (? IS NULL OR c.material_id = ?)
                        AND COALESCE(f.text, '') = COALESCE(c.text, '')
                        AND COALESCE(f.document_title, '') = COALESCE(c.document_title, '')
                        AND COALESCE(f.chapter, '') = COALESCE(c.chapter, '')
                        AND COALESCE(f.section, '') = COALESCE(c.section, '')
                    ORDER BY rank, c.id
                    LIMIT ?
                """
                cursor.execute(sql, (match_query, subject_id, material_id, material_id, top_k))
                for row in cursor.fetchall():
                    results.append({
                        "id": row["chunk_id"],
                        "text": row["text"],
                        "document_title": row["document_title"],
                        "chapter": row["chapter"],
                        "section": row["section"],
                        "page_number": row["page_number"],
                        "content_type": row["content_type"],
                        "material_id": row["material_id"],
                        "subject_id": subject_id,
                        "source": "lexical",
                        "score": 1.0
                    })
        except Exception as e:
            if self.strict_lexical:
                raise
            print(f"[SubjectSearchService] FTS error: {e}")
            
        return results

    def search(
        self, 
        subject_id: str, 
        query_text: str, 
        content_type: Optional[str] = None, 
        top_k: int = 5,
        *,
        material_id: Optional[str] = None,
    ) -> List[Dict]:
        """
        Hybrid search: Exact Title + FTS + Qdrant.
        Deduplicates by chunk ID and encourages material diversity.
        """
        if not subject_id:
            return []

        scope = {'material_id': material_id} if material_id is not None else {}
        # 1. Check for exact material title references
        exact_results = self._exact_title_search(subject_id, query_text, top_k=top_k, **scope)

        # 2. Lexical Search (FTS)
        fts_results = self._fts_search(subject_id, query_text, top_k=top_k, **scope)
        
        # 3. Vector Search (if embeddings available)
        vector_results = []
        if getattr(self.vector_store.embeddings, "_available", False) and not getattr(self.vector_store, 'degraded_reason', None):
            try:
                v_hits = self.vector_store.search(subject_id, query_text, top_k=top_k, content_type=content_type)
                # A derived vector index cannot invent stale/deleted source evidence.
                with closing(self._connect()) as connection:
                    connection.row_factory = sqlite3.Row
                    for h in v_hits:
                        row = connection.execute('''SELECT id, subject_id, material_id, text,
                            document_title, chapter, section, page_number, content_type
                            FROM subject_chunks WHERE id = ? AND subject_id = ?''',
                            (h.get('id') or h.get('chunk_id'), subject_id)).fetchone()
                        if row is not None and (material_id is None or row['material_id'] == material_id):
                            verified = dict(row)
                            verified.update(source='vector', score=h.get('score', 0.0))
                            vector_results.append(verified)
            except Exception as e:
                print(f"[SubjectSearchService] Vector search error: {e}")

        # Apply the same subject/content constraints to every search branch.
        exact_results = [r for r in exact_results if r.get('subject_id') == subject_id and (not content_type or r.get('content_type') == content_type)]
        fts_results = [r for r in fts_results if r.get('subject_id') == subject_id and (not content_type or r.get('content_type') == content_type)]
        vector_results = [r for r in vector_results if r.get('subject_id') == subject_id and (not content_type or r.get('content_type') == content_type)]
        self.last_retrieval_mode = "hybrid" if vector_results else "lexical_only"
        # 4. Deduplicate and Fuse by chunk ID
        fused = {}
        # Exact title hits receive top priority
        for i, r in enumerate(exact_results):
            cid = r.get("id") or r.get("chunk_id")
            r["rr_score"] = 2.0 + (1.0 / (i + 1))
            fused[cid] = r

        for i, r in enumerate(fts_results):
            cid = r.get("id") or r.get("chunk_id")
            if cid not in fused:
                r["rr_score"] = 1.0 / (i + 1)
                fused[cid] = r
            else:
                fused[cid]["rr_score"] += (1.0 / (i + 1))
            
        for i, r in enumerate(vector_results):
            cid = r.get("id") or r.get("chunk_id")
            rr_score = 1.0 / (i + 1)
            if cid in fused:
                fused[cid]["rr_score"] += rr_score
                if fused[cid].get("source") != "exact_title":
                    fused[cid]["source"] = "hybrid"
            else:
                r["rr_score"] = rr_score
                fused[cid] = r
                
        # Sort by fused score
        final_list = sorted(list(fused.values()), key=lambda x: x["rr_score"], reverse=True)
        
        # Enforce material diversity: max 2 chunks from same material if others available
        diverse_list = []
        material_counts = {}
        for r in final_list:
            mat = r.get("material_id") or "unknown"
            cnt = material_counts.get(mat, 0)
            if cnt < 2 or len(diverse_list) + (len(final_list) - len(diverse_list)) <= top_k:
                diverse_list.append(r)
                material_counts[mat] = cnt + 1
            if len(diverse_list) >= top_k:
                break

        # Fallback to remaining if diverse_list is smaller than top_k
        if len(diverse_list) < top_k:
            for r in final_list:
                if r not in diverse_list:
                    diverse_list.append(r)
                if len(diverse_list) >= top_k:
                    break

        for r in diverse_list:
            r["score"] = r["rr_score"]
            
        return diverse_list[:top_k]
