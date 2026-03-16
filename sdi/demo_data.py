DEMO_CORPUS = [
    {
        "doc_id": "doc-metformin-1",
        "domain_tags": ["MEDICAL"],
        "chunks": [
            {
                "chunk_id": "ch-metformin-1",
                "text": "Metformin is the first-line treatment for type 2 diabetes. Unlike sulfonylureas, metformin does not cause hypoglycemia in most patients. A 2020 meta-analysis showed that metformin reduces cardiovascular mortality by 30% compared to placebo. However, metformin should not be used in patients with severe renal impairment (eGFR < 30 mL/min).",
                "metadata": {"source": "walkthrough", "title": "Metformin overview"},
            }
        ],
    },
    {
        "doc_id": "doc-metformin-2",
        "domain_tags": ["MEDICAL"],
        "chunks": [
            {
                "chunk_id": "ch-metformin-2",
                "text": "Metformin dose adjustment is recommended for patients with moderate kidney impairment. It remains contraindicated when eGFR falls below 30 mL/min.",
                "metadata": {"source": "demo", "title": "Kidney dosing guidance"},
            }
        ],
    },
    {
        "doc_id": "doc-aspirin-1",
        "domain_tags": ["MEDICAL"],
        "chunks": [
            {
                "chunk_id": "ch-aspirin-1",
                "text": "Several studies suggest aspirin may reduce the risk of colorectal cancer in some adults.",
                "metadata": {"source": "demo", "title": "Aspirin supportive evidence"},
            }
        ],
    },
    {
        "doc_id": "doc-aspirin-2",
        "domain_tags": ["MEDICAL"],
        "chunks": [
            {
                "chunk_id": "ch-aspirin-2",
                "text": "A large meta-analysis found no evidence that aspirin prevents colorectal cancer in average-risk adults.",
                "metadata": {"source": "demo", "title": "Aspirin contradicting evidence"},
            }
        ],
    },
    {
        "doc_id": "doc-sulfonylurea-1",
        "domain_tags": ["MEDICAL"],
        "chunks": [
            {
                "chunk_id": "ch-sulfonylurea-1",
                "text": "Sulfonylureas commonly cause hypoglycemia, especially in older adults.",
                "metadata": {"source": "demo", "title": "Sulfonylurea safety"},
            }
        ],
    },
]
