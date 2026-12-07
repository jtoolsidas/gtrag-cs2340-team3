"""
A tiny numpy-backed stand-in for the part of a ChromaDB collection this
project uses: count, get, delete, upsert and query (cosine distance).
Everything is stored in a single file, collection.npz.
"""

import json
import os
import threading

import numpy as np


class SimpleCollection:
    def __init__(self, path):
        self.path = path
        self.file = os.path.join(path, "collection.npz")
        self._lock = threading.RLock()
        self._stamp = None
        self._reset()
        os.makedirs(path, exist_ok=True)
        self._refresh()

    # ----- storage -----
    def _reset(self):
        self._ids = []
        self._documents = []
        self._metadatas = []
        self._vectors = np.zeros((0, 0), dtype=np.float32)

    def _refresh(self):
        """Reload from disk if another process changed the file."""
        try:
            stamp = os.stat(self.file).st_mtime_ns
        except FileNotFoundError:
            self._reset()
            self._stamp = None
            return

        if stamp == self._stamp:
            return

        with np.load(self.file, allow_pickle=False) as data:
            records = json.loads(str(data["records"]))
            self._vectors = data["vectors"].astype(np.float32)

        self._ids = records["ids"]
        self._documents = records["documents"]
        self._metadatas = records["metadatas"]
        self._stamp = stamp

    def _save(self):
        records = json.dumps({
            "ids": self._ids,
            "documents": self._documents,
            "metadatas": self._metadatas,
        })
        tmp = self.file + ".tmp"
        with open(tmp, "wb") as handle:
            np.savez(handle, vectors=self._vectors, records=np.array(records))
        os.replace(tmp, self.file)
        self._stamp = os.stat(self.file).st_mtime_ns

    # ----- filters -----
    @staticmethod
    def _matches(metadata, where):
        if not where:
            return True
        if "$and" in where:
            return all(
                SimpleCollection._matches(metadata, part)
                for part in where["$and"]
            )
        for key, value in where.items():
            if key.startswith("$") or isinstance(value, dict):
                raise ValueError("Unsupported filter: {!r}".format(where))
            if metadata.get(key) != value:
                return False
        return True

    def _mask(self, where=None, where_document=None):
        contains = (where_document or {}).get("$contains")
        return [
            index
            for index in range(len(self._ids))
            if self._matches(self._metadatas[index], where)
            and (contains is None or contains in self._documents[index])
        ]

    # ----- Chroma-style API -----
    def count(self):
        with self._lock:
            self._refresh()
            return len(self._ids)

    def get(self, ids=None, where=None, include=None):
        with self._lock:
            self._refresh()
            wanted = set(ids) if ids is not None else None
            rows = [
                index for index in self._mask(where)
                if wanted is None or self._ids[index] in wanted
            ]
            result = {"ids": [self._ids[i] for i in rows]}
            include = include or []
            if "documents" in include:
                result["documents"] = [self._documents[i] for i in rows]
            if "metadatas" in include:
                result["metadatas"] = [self._metadatas[i] for i in rows]
            return result

    def delete(self, ids=None, where=None):
        if ids is None and where is None:
            raise ValueError("delete() needs ids or where.")
        with self._lock:
            self._refresh()
            wanted = set(ids) if ids is not None else None
            doomed = {
                index for index in self._mask(where)
                if wanted is None or self._ids[index] in wanted
            }
            if not doomed:
                return
            keep = [i for i in range(len(self._ids)) if i not in doomed]
            self._ids = [self._ids[i] for i in keep]
            self._documents = [self._documents[i] for i in keep]
            self._metadatas = [self._metadatas[i] for i in keep]
            self._vectors = self._vectors[keep]
            self._save()

    def upsert(self, ids, documents, embeddings, metadatas):
        with self._lock:
            self._refresh()
            vectors = np.asarray(embeddings, dtype=np.float32)
            if vectors.ndim != 2 or len(vectors) != len(ids):
                raise ValueError("embeddings must be one vector per id.")
            norms = np.linalg.norm(vectors, axis=1, keepdims=True)
            vectors = vectors / np.where(norms == 0, 1, norms)

            if self._ids and self._vectors.shape[1] != vectors.shape[1]:
                raise ValueError(
                    "Embedding size changed ({} -> {}). Clear the vector "
                    "store and re-index.".format(
                        self._vectors.shape[1], vectors.shape[1]
                    )
                )
            if not self._ids:
                self._vectors = np.zeros((0, vectors.shape[1]), np.float32)

            position = {value: i for i, value in enumerate(self._ids)}
            new_rows = []
            for i, chunk_id in enumerate(ids):
                if chunk_id in position:
                    row = position[chunk_id]
                    self._vectors[row] = vectors[i]
                    self._documents[row] = documents[i]
                    self._metadatas[row] = dict(metadatas[i])
                else:
                    position[chunk_id] = len(self._ids) + len(new_rows)
                    new_rows.append(i)

            if new_rows:
                self._vectors = np.vstack([self._vectors, vectors[new_rows]])
                for i in new_rows:
                    self._ids.append(ids[i])
                    self._documents.append(documents[i])
                    self._metadatas.append(dict(metadatas[i]))

            self._save()

    def query(
        self,
        query_embeddings,
        n_results=10,
        where=None,
        where_document=None,
        include=None,
    ):
        with self._lock:
            self._refresh()
            out = {"ids": [], "documents": [], "metadatas": [], "distances": []}
            rows = self._mask(where, where_document)

            for query in query_embeddings:
                if not rows:
                    for key in out:
                        out[key].append([])
                    continue

                q = np.asarray(query, dtype=np.float32)
                norm = np.linalg.norm(q)
                q = q / (norm if norm else 1.0)
                distances = 1.0 - self._vectors[rows] @ q
                order = np.argsort(distances)[:n_results]
                picked = [rows[i] for i in order]

                out["ids"].append([self._ids[i] for i in picked])
                out["documents"].append([self._documents[i] for i in picked])
                out["metadatas"].append([self._metadatas[i] for i in picked])
                out["distances"].append([float(distances[i]) for i in order])

            return out