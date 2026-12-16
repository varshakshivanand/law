"""
AEGIS LAW - Legal Retrieval Evaluation Benchmark (LegalBench-RAG Inspired)
Measures Recall@4 across verified Indian statutory queries and verifies zero false positives
on out-of-domain queries using hybrid Dense Cosine + BM25 RRF retrieval.
"""

from backend.ingestion_service import IngestionService
from backend.retriever import LegalRetriever


BENCHMARK_CASES = [
    ("Article 21 right to life and privacy", "constitution_of_india_part3.txt"),
    ("Online financial fraud cheating by personation Section 66D", "information_technology_act.txt"),
    ("Defective product complaint e-Daakhil Consumer Protection 2019", "consumer_protection_act.txt"),
    ("Cheating punishment BNS 318 former IPC 420", "penal_code_bns.txt"),
    ("How to file Zero FIR or e-FIR at any police station BNSS 173", "bnss_criminal_procedure_2023.txt"),
    ("Landlord withholding security deposit or builder RERA delay", "property_tenancy_rera.txt"),
    ("Unpaid salary gratuity 5 years POSH internal complaints committee", "labour_employment_posh.txt"),
]

NEGATIVE_QUERIES = [
    "Best recipe for masala dosa and coconut chutney",
    "Premier league football match schedule for Sunday",
]


def run_benchmark():
    IngestionService.sync_seed_documents()
    hits = 0
    for query, expected_file in BENCHMARK_CASES:
        docs = LegalRetriever.retrieve(query, top_k=4)
        matched_files = [d["source_file"] for d in docs]
        ok = expected_file in matched_files
        if ok:
            hits += 1
        print(f"[{'PASS' if ok else 'MISS'}] Query: '{query[:48]}...' -> Top file: {matched_files[0] if matched_files else 'NONE'}")

    neg_ok = 0
    for nq in NEGATIVE_QUERIES:
        docs = LegalRetriever.retrieve(nq, top_k=4)
        ok = len(docs) == 0
        if ok:
            neg_ok += 1
        print(f"[{'PASS' if ok else 'FAIL'}] Zero-Hallucination Reject: '{nq[:45]}...' -> Matches: {len(docs)}")

    recall = hits / len(BENCHMARK_CASES)
    print(f"\nHybrid RRF Retrieval Recall@4: {hits}/{len(BENCHMARK_CASES)} ({recall:.0%})")
    print(f"Out-of-Corpus Rejection Rate:  {neg_ok}/{len(NEGATIVE_QUERIES)} ({neg_ok / len(NEGATIVE_QUERIES):.0%})")
    assert hits == len(BENCHMARK_CASES), "Expected 100% Recall@4 on core statutory benchmark!"
    assert neg_ok == len(NEGATIVE_QUERIES), "Expected 100% rejection on out-of-corpus queries!"


if __name__ == "__main__":
    run_benchmark()
