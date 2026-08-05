#!/usr/bin/env python3
"""Build or resume the MedKnowledge GCN Chroma vector collection."""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Iterator

import chromadb
from dotenv import load_dotenv
from langchain_openai import AzureOpenAIEmbeddings
from tqdm import tqdm


DEFAULT_SOURCE = (
    "output/medknowledge_mapping/assessment/vector_retrieval/documents/"
    "medknowledge_gcn_vector_documents.jsonl"
)
DEFAULT_CHROMA_PATH = "output/medknowledge_mapping/vector_store/chroma"
DEFAULT_COLLECTION = "medknowledge_gcn_textembedding3large_1536_v1"
DEFAULT_EXPECTED_RECORDS = 78981
DEFAULT_BATCH_SIZE = 256
DEFAULT_DIMENSIONS = 1536


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default=DEFAULT_SOURCE)
    parser.add_argument("--chroma-path", default=DEFAULT_CHROMA_PATH)
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--dimensions", type=int, default=DEFAULT_DIMENSIONS)
    parser.add_argument("--expected-records", type=int, default=DEFAULT_EXPECTED_RECORDS)
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--max-retries", type=int, default=5)
    parser.add_argument("--retry-base-seconds", type=float, default=5.0)
    parser.add_argument(
        "--request-delay-seconds",
        type=float,
        default=1.0,
        help="Pause after each successful Azure embedding request.",
    )
    return parser.parse_args()


def require_environment() -> dict[str, str]:
    load_dotenv(dotenv_path=Path(".env"), override=True)
    names = (
        "AZURE_OPENAI_API_KEY",
        "AZURE_OPENAI_API_BASE",
        "AZURE_DEPLOYMENT_NAME",
        "AZURE_API_VERSION",
    )
    values = {name: str(os.getenv(name) or "").strip() for name in names}
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise SystemExit("Missing environment variables: " + ", ".join(missing))
    return values


def iter_jsonl(path: Path, limit: int | None = None) -> Iterator[dict[str, Any]]:
    yielded = 0
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(
                    f"{path}: invalid JSON on line {line_number}: {exc}"
                ) from exc
            if not isinstance(record, dict):
                raise SystemExit(f"{path}: line {line_number} is not a JSON object.")
            yield record
            yielded += 1
            if limit is not None and yielded >= limit:
                return


def count_jsonl(path: Path) -> int:
    with path.open(encoding="utf-8") as handle:
        return sum(1 for line in handle if line.strip())


def batched(iterator: Iterator[dict[str, Any]], batch_size: int):
    batch = []
    for record in iterator:
        batch.append(record)
        if len(batch) >= batch_size:
            yield batch
            batch = []
    if batch:
        yield batch


def scalar_metadata(record: dict[str, Any]) -> dict[str, str | int | bool]:
    return {
        "gcn_seqno": int(record["gcn_seqno"]),
        "generic_name": str(record.get("generic_name") or ""),
        "dose_form": str(record.get("dose_form") or ""),
        "route": str(record.get("route") or ""),
        "ingredient_count": int(record.get("ingredient_count") or 0),
        "has_strength": bool(record.get("strengths")),
        "manual_review_required": bool(record.get("manual_review_required")),
    }


def collection_existing_ids(collection: Any, batch_size: int = 5000) -> set[str]:
    total = collection.count()
    ids: set[str] = set()
    for offset in range(0, total, batch_size):
        result = collection.get(limit=batch_size, offset=offset, include=[])
        ids.update(str(value) for value in result.get("ids") or [])
    return ids


def embed_with_retry(
    model: AzureOpenAIEmbeddings,
    texts: list[str],
    max_retries: int,
    retry_base_seconds: float,
) -> list[list[float]]:
    last_error: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            vectors = model.embed_documents(texts)
            if len(vectors) != len(texts):
                raise RuntimeError("Embedding response count does not match input count.")
            return vectors
        except Exception as exc:
            last_error = exc

            if attempt >= max_retries:
                break

            error_text = str(exc)

            retry_match = re.search(
                r"retry after\s+(\d+)\s+seconds?",
                error_text,
                flags=re.IGNORECASE,
            )

            server_delay = (
                float(retry_match.group(1)) + 1.0
                if retry_match
                else 0.0
            )

            exponential_delay = (
                retry_base_seconds * (2 ** attempt)
            )

            delay = max(
                server_delay,
                exponential_delay,
            )

            print(
                f"\nEmbedding attempt {attempt + 1} failed: {exc}\n"
                f"Retrying in {delay:.1f} seconds..."
            )

            time.sleep(delay)
    raise RuntimeError("Embedding batch failed after retries.") from last_error


def main() -> int:
    args = parse_args()
    if args.batch_size < 1:
        raise SystemExit("--batch-size must be at least 1.")

    source = Path(args.source)
    chroma_path = Path(args.chroma_path)
    if not source.exists():
        raise SystemExit(f"Source not found: {source}")

    source_count = count_jsonl(source)
    if args.limit is None and source_count != args.expected_records:
        raise SystemExit(
            f"Expected {args.expected_records:,} source records, found {source_count:,}."
        )

    env = require_environment()
    embedding_model = AzureOpenAIEmbeddings(
        api_key=env["AZURE_OPENAI_API_KEY"],
        azure_endpoint=env["AZURE_OPENAI_API_BASE"],
        azure_deployment=env["AZURE_DEPLOYMENT_NAME"],
        api_version=env["AZURE_API_VERSION"],
        dimensions=args.dimensions,
        chunk_size=args.batch_size,
        max_retries=0,
    )

    chroma_path.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(chroma_path))

    if args.rebuild:
        try:
            client.delete_collection(args.collection)
            print(f"Deleted existing collection: {args.collection}")
        except Exception:
            pass

    collection = client.get_or_create_collection(
        name=args.collection,
        metadata={
            "description": "MedKnowledge GCN candidate-generation documents.",
            "embedding_provider": "azure_openai",
            "embedding_deployment": env["AZURE_DEPLOYMENT_NAME"],
            "embedding_dimensions": args.dimensions,
            "source_path": str(source),
            "schema_version": "1",
            "hnsw:space": "cosine",
        },
    )

    existing_ids = collection_existing_ids(collection)
    source_limit = args.limit if args.limit is not None else source_count

    print(f"Source records:       {source_count:,}")
    print(f"Run limit:            {source_limit:,}")
    print(f"Existing collection:  {len(existing_ids):,}")
    print(f"Collection:           {args.collection}")
    print(f"Chroma path:          {chroma_path}")
    print(f"Embedding dimensions: {args.dimensions:,}")
    print(f"Batch size:           {args.batch_size}")

    indexed = 0
    skipped = 0
    progress = tqdm(total=source_limit, desc="Indexing MedKnowledge", unit="GCN")

    try:
        for batch in batched(iter_jsonl(source, limit=args.limit), args.batch_size):
            new_records = []
            for record in batch:
                document_id = str(record.get("document_id") or "").strip()
                embedding_text = str(record.get("embedding_text") or "").strip()
                if not document_id:
                    raise RuntimeError("Record has no document_id.")
                if not embedding_text:
                    raise RuntimeError(f"{document_id} has no embedding_text.")
                if document_id in existing_ids:
                    skipped += 1
                    progress.update(1)
                    continue
                new_records.append(record)

            if not new_records:
                continue

            ids = [str(record["document_id"]) for record in new_records]
            documents = [str(record["embedding_text"]) for record in new_records]
            metadatas = [scalar_metadata(record) for record in new_records]

            embeddings = embed_with_retry(
                embedding_model,
                documents,
                max_retries=args.max_retries,
                retry_base_seconds=args.retry_base_seconds,
            )

            if any(len(vector) != args.dimensions for vector in embeddings):
                raise RuntimeError("Azure returned an unexpected embedding dimension.")

            collection.upsert(
                ids=ids,
                embeddings=embeddings,
                documents=documents,
                metadatas=metadatas,
            )

            if args.request_delay_seconds > 0:
                time.sleep(
                    args.request_delay_seconds
                )

            existing_ids.update(ids)
            indexed += len(ids)
            progress.update(len(ids))
    finally:
        progress.close()

    final_count = collection.count()
    print()
    print(f"Indexed this run:     {indexed:,}")
    print(f"Skipped existing:     {skipped:,}")
    print(f"Final collection:     {final_count:,}")

    expected_final = source_limit if args.limit is not None else source_count
    if final_count < expected_final:
        raise SystemExit(
            f"Collection contains {final_count:,} records; "
            f"expected at least {expected_final:,}."
        )

    print("MedKnowledge Chroma indexing completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
