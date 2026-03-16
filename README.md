# SDI Coding Agent

**AI-powered code navigation assistant for developers**

Find the right files and functions for any coding task in seconds. Built with a fine-tuned 0.5B parameter model that outperforms 30B+ models on code navigation benchmarks.

## Features

- **Fast File Location**: 92.9% recall on oracle files, <2s response time
- **Hybrid Search**: Combines semantic understanding with lexical matching
- **Small Model, Big Performance**: 0.5B params beats Qwen2.5-Coder-32B-Instruct (83.3% vs 79.4% planning score)
- **Production Ready**: REST API, Python SDK, and CLI interface
- **Runs Anywhere**: Works on laptops (2GB GPU memory) or CPU-only

## Performance

| Metric | Score |
|--------|-------|
| Planning Score | 83.3% |
| Edit File Recall | 92.9% |
| File Hit@3 | 100% |
| File Coverage@5 | 88.1% |
| Latency (GPU) | ~1.5s |
| Latency (CPU) | ~150ms (rule-based) |

*Benchmarked on SWE-bench verified tasks holdout set*

## Architecture

```
User Request → Decomposer → Code Index → Plan Generator → Execution Plan
                    ↓
            [Entity-Relation-Target Triples]
                    ↓
            [Hybrid Search: Structured + Lexical + Test Locator]
                    ↓
            [Ranked Files + Execution Steps]
```

The agent decomposes coding requests into structured entities and relations, then uses hybrid search (semantic + lexical) to find relevant files. It generates execution plans with verification steps.

## Installation

### Requirements

- Python 3.10+
- PyTorch 2.0+
- 2GB GPU memory (optional, for model mode)

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Download Model

The production model is included in `artifacts/coding-decomposer-qwen-swe200-v2/`.

Base model (Qwen2.5-0.5B) is required for model-based mode. Configure path in your code or use rule-based mode (no model needed).

## Quick Start

### Python SDK

```python
from sdi.coding_agent import CodingAgent

# Initialize agent
agent = CodingAgent(workspace_root="./my-project")

# Plan a coding task
plan = agent.plan_request("Add retry logic to API client")

# Get top file recommendations
for hit in plan.file_hits[:5]:
    print(f"{hit.path} (score: {hit.score:.2f})")

# Get execution steps
for step in plan.steps:
    print(f"Step: {step.title}")
    print(f"Files: {', '.join(step.files[:3])}")
```

### API Usage

Start the server:

```bash
python -m api.server```

Make a request:

```bash
curl -X POST http://localhost:8000/api/plan \
  -H "Content-Type: application/json" \
  -d '{
    "request": "Add retry logic to API client",
    "workspace_root": "./my-project",
    "use_model": true
  }'
```

Response:

```json
{
  "request": "Add retry logic to API client",
  "file_hits": [
    {
      "path": "src/client.py",
      "score": 2.8,
      "reasons": ["structured", "lexical"],
      "symbols": ["APIClient", "request"]
    }
  ],
  "steps": [
    {
      "title": "Inspect likely files",
      "detail": "Read top-ranked files to understand current implementation",
      "files": ["src/client.py", "src/http.py"],
      "verification": null
    },
    {
      "title": "Patch implementation",
      "detail": "Add retry logic to API client",
      "files": ["src/client.py"],
      "verification": null
    },
    {
      "title": "Run targeted verification",
      "detail": "Test changes with targeted test commands",
      "files": ["tests/test_client.py"],
      "verification": ["python -m unittest tests.test_client"]
    }
  ],
  "metadata": {
    "workspace_root": "./my-project",
    "matched_file_count": 8
  }
}
```

### CLI Usage

```bash
python -m sdi coding-plan "Add retry logic to API client"
```

## Web UI

Launch the web interface:

```bash
# Start backend server
python -m sdi.ui_backend

# In another terminal, start frontend
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 to use the visual interface.

## Model Details

The production model (V2) was trained on 200 SWE-bench verified tasks:

- Base: Qwen2.5-0.5B (494M params)
- LoRA adapter: 1.08M trainable params (0.22%)
- Training time: ~30 minutes on RTX 2000 Ada
- Format: Entity-relation-target triples

## Roadmap

- **V3**: Enhanced symbol localization
- **V4**: Code generation integration
- **V5**: Autonomous execution loop

## Contributing

This is a production release. For bug reports or feature requests, please open an issue.

## License

Proprietary - All Rights Reserved

The model weights and training methodology are trade secrets. The API interface and documentation are provided for integration purposes only.

## Acknowledgments

- Built on [Qwen2.5](https://github.com/QwenLM/Qwen2.5) by Alibaba Cloud
- Benchmarked on [SWE-bench](https://github.com/princeton-nlp/SWE-bench) by Princeton NLP
- Fine-tuned with [PEFT/LoRA](https://github.com/huggingface/peft) by Hugging Face

## Contact

For commercial inquiries, licensing, or support, please contact the development team.

---

**Built with precision. Designed for production. Ready to ship.**
