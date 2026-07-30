#!/usr/bin/env python3
"""Retrieve MedKnowledge vector candidates for the fixed 75-record pilot."""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any

import chromadb
from dotenv import load_dotenv
from langchain_openai import AzureOpenAIEmbeddings
from tqdm import tqdm


DEFAULT_QUERY_SOURCE = (
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "conventional_300/medk_conventional_300_queries.jsonl"
)
DEFAULT_CHROMA_PATH = (
    "output/medknowledge_mapping/vector_store/chroma"
)
DEFAULT_COLLECTION = (
    "medknowledge_gcn_textembedding3large_1536_v1"
)
DEFAULT_OUTPUT_DIR = (
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "conventional_300/results"
)
DEFAULT_TOP_K = 50
DEFAULT_BATCH_SIZE = 16
DEFAULT_DIMENSIONS = 1536
DEFAULT_EXPECTED_QUERIES = 300
DEFAULT_OUTPUT_PREFIX = "medk_conventional_300"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Embed the fixed pilot queries and retrieve top MedKnowledge "
            "GCN candidates from the persistent Chroma collection."
        )
    )
    parser.add_argument("--query-source", default=DEFAULT_QUERY_SOURCE)
    parser.add_argument("--chroma-path", default=DEFAULT_CHROMA_PATH)
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR)
    parser.add_argument(
        "--output-prefix",
        default=DEFAULT_OUTPUT_PREFIX,
        help="Filename prefix for candidate and summary outputs.",
    )
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--dimensions", type=int, default=DEFAULT_DIMENSIONS)
    parser.add_argument(
        "--expected-queries",
        type=int,
        default=DEFAULT_EXPECTED_QUERIES,
    )
    parser.add_argument("--max-retries", type=int, default=5)
    parser.add_argument("--retry-base-seconds", type=float, default=2.0)
    return parser.parse_args()


def require_environment() -> dict[str, str]:
    load_dotenv(dotenv_path=Path(".env"), override=True)

    names = (
        "AZURE_OPENAI_API_KEY",
        "AZURE_OPENAI_API_BASE",
        "AZURE_DEPLOYMENT_NAME",
        "AZURE_API_VERSION",
    )

    values = {
        name: str(os.getenv(name) or "").strip()
        for name in names
    }

    missing = [
        name
        for name, value in values.items()
        if not value
    ]

    if missing:
        raise SystemExit(
            "Missing environment variables: "
            + ", ".join(missing)
        )

    return values


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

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
                raise SystemExit(
                    f"{path}: line {line_number} is not a JSON object."
                )

            rows.append(record)

    return rows


def batches(
    values: list[dict[str, Any]],
    size: int,
):
    for start in range(0, len(values), size):
        yield values[start:start + size]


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
                raise RuntimeError(
                    "Embedding response count does not match input count."
                )

            return vectors

        except Exception as exc:
            last_error = exc

            if attempt >= max_retries:
                break

            delay = retry_base_seconds * (2 ** attempt)
            print(
                f"\nEmbedding attempt {attempt + 1} failed: {exc}\n"
                f"Retrying in {delay:.1f} seconds..."
            )
            time.sleep(delay)

    raise RuntimeError(
        "Embedding batch failed after retries."
    ) from last_error


def similarity_from_cosine_distance(distance: float) -> float:
    return 1.0 - float(distance)


def main() -> int:
    args = parse_args()

    if args.top_k < 1:
        raise SystemExit("--top-k must be at least 1.")

    if args.batch_size < 1:
        raise SystemExit("--batch-size must be at least 1.")

    query_source = Path(args.query_source)
    output_dir = Path(args.output_dir)

    if not query_source.exists():
        raise SystemExit(
            f"Query source not found: {query_source}"
        )

    queries = load_jsonl(query_source)

    if len(queries) != args.expected_queries:
        raise SystemExit(
            f"Expected {args.expected_queries} queries, "
            f"found {len(queries)}."
        )

    document_ids = [
        str(record.get("document_id") or "").strip()
        for record in queries
    ]

    if any(not value for value in document_ids):
        raise SystemExit(
            "One or more queries have no document_id."
        )

    if len(set(document_ids)) != len(document_ids):
        raise SystemExit("Duplicate query document IDs.")

    environment = require_environment()

    embedding_model = AzureOpenAIEmbeddings(
        api_key=environment["AZURE_OPENAI_API_KEY"],
        azure_endpoint=environment[
            "AZURE_OPENAI_API_BASE"
        ],
        azure_deployment=environment[
            "AZURE_DEPLOYMENT_NAME"
        ],
        api_version=environment[
            "AZURE_API_VERSION"
        ],
        dimensions=args.dimensions,
        chunk_size=args.batch_size,
        max_retries=0,
    )

    client = chromadb.PersistentClient(
        path=args.chroma_path
    )

    collection = client.get_collection(
        args.collection
    )

    collection_count = collection.count()

    if collection_count != 78981:
        raise SystemExit(
            f"Expected 78,981 target records, "
            f"found {collection_count:,}."
        )

    output_dir.mkdir(parents=True, exist_ok=True)

    output_jsonl = (
        output_dir
        / f"{args.output_prefix}_top{args.top_k}_candidates.jsonl"
    )
    summary_json = (
        output_dir
        / f"{args.output_prefix}_top{args.top_k}_summary.json"
    )

    output_records: list[dict[str, Any]] = []

    progress = tqdm(
        total=len(queries),
        desc="Retrieving pilot candidates",
        unit="query",
    )

    for batch in batches(queries, args.batch_size):
        texts = [
            str(record.get("embedding_text") or "").strip()
            for record in batch
        ]

        if any(not text for text in texts):
            raise SystemExit(
                "One or more queries have empty embedding_text."
            )

        vectors = embed_with_retry(
            embedding_model,
            texts,
            max_retries=args.max_retries,
            retry_base_seconds=args.retry_base_seconds,
        )

        if any(
            len(vector) != args.dimensions
            for vector in vectors
        ):
            raise RuntimeError(
                "Azure returned an unexpected embedding dimension."
            )

        results = collection.query(
            query_embeddings=vectors,
            n_results=args.top_k,
            include=[
                "metadatas",
                "documents",
                "distances",
            ],
        )

        for batch_index, source_record in enumerate(batch):
            ids = results["ids"][batch_index]
            metadatas = results["metadatas"][batch_index]
            documents = results["documents"][batch_index]
            distances = results["distances"][batch_index]

            candidates = []

            for rank, (
                candidate_id,
                metadata,
                document,
                distance,
            ) in enumerate(
                zip(
                    ids,
                    metadatas,
                    documents,
                    distances,
                    strict=True,
                ),
                start=1,
            ):
                candidates.append(
                    {
                        "rank": rank,
                        "document_id": candidate_id,
                        "gcn_seqno": (
                            metadata.get("gcn_seqno")
                            if metadata
                            else None
                        ),
                        "distance": float(distance),
                        "similarity": (
                            similarity_from_cosine_distance(
                                distance
                            )
                        ),
                        "metadata": metadata or {},
                        "document": document or "",
                    }
                )

            output_records.append(
                {
                    "pilot_position": source_record.get(
                        "pilot_position"
                    ),
                    "document_id": source_record.get(
                        "document_id"
                    ),
                    "pzn": source_record.get("pzn"),
                    "medicine_category": source_record.get(
                        "medicine_category"
                    ),
                    "assessment_cohort": source_record.get(
                        "assessment_cohort"
                    ),
                    "baseline_top_decision": source_record.get(
                        "baseline_top_decision"
                    ),
                    "product_name": source_record.get(
                        "product_name"
                    ),
                    "query_embedding_text": source_record.get(
                        "embedding_text"
                    ),
                    "vector_candidate_count": len(candidates),
                    "vector_candidates": candidates,
                }
            )

            progress.update(1)

    progress.close()

    output_records.sort(
        key=lambda value: int(
            value.get("pilot_position") or 0
        )
    )

    with output_jsonl.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for record in output_records:
            handle.write(
                json.dumps(
                    record,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                + "\n"
            )

    top_similarities = [
        record["vector_candidates"][0]["similarity"]
        for record in output_records
        if record["vector_candidates"]
    ]

    summary = {
        "query_source": str(query_source),
        "chroma_path": args.chroma_path,
        "collection": args.collection,
        "collection_count": collection_count,
        "embedding_deployment": environment[
            "AZURE_DEPLOYMENT_NAME"
        ],
        "embedding_dimensions": args.dimensions,
        "query_count": len(output_records),
        "top_k": args.top_k,
        "candidate_rows": sum(
            record["vector_candidate_count"]
            for record in output_records
        ),
        "minimum_top_similarity": min(
            top_similarities
        ),
        "maximum_top_similarity": max(
            top_similarities
        ),
        "mean_top_similarity": (
            sum(top_similarities)
            / len(top_similarities)
        ),
        "output": str(output_jsonl),
    }

    summary_json.write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print()
    print(f"Queries retrieved:      {len(output_records)}")
    print(
        f"Candidates written:    "
        f"{summary['candidate_rows']:,}"
    )
    print(
        f"Mean top similarity:   "
        f"{summary['mean_top_similarity']:.4f}"
    )
    print(f"Results:                {output_jsonl}")
    print(f"Summary:                {summary_json}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
