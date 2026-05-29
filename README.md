# 📡 Async RSS Radar

An asynchronous, high-performance RSS feed aggregator that retrieves, deduplicates, scores, and displays technology feeds in a clean, interactive Streamlit dashboard.

---

## ⚡ Quick Start

### 1. Clone the repository and navigate to it
```bash
git clone <repository_url> async-rss-radar
cd async-rss-radar
```

### 2. Set up a virtual environment and install dependencies
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 3. Run the asynchronous aggregator CLI
```bash
python -m src.aggregator --feeds feeds.txt --keywords keywords.txt --db radar.db
```

### 4. Run the Streamlit dashboard
```bash
streamlit run src/dashboard.py
```

---

## 🏗️ Architecture

The project is structured into three clean, decoupled layers to ensure scalability and reliability:

1. **Storage Layer (`src/db.py`)**: A SQLite database layer leveraging WAL (Write-Ahead Logging) mode to support concurrent read and write operations smoothly. It handles schema initialization, structured entries retrieval with filtering, and idempotent inserts with deduplication based on content hashes.
2. **Aggregation Layer (`src/aggregator.py`)**: An asynchronous fetching orchestrator using `aiohttp` and `asyncio.Semaphore` to limit concurrent connections. It parses feeds via `feedparser`, computes a unique SHA-256 content hash on (`link` + `title`) for deduplication, and scores each entry against a list of technology keywords.
3. **Visualization Layer (`src/dashboard.py`)**: A premium Streamlit dashboard exposing global collection metrics, offering live filtering (by feed source, keyword query, min score, and time window), and supporting manual synchronization triggers and CSV exports.

---

## 🛠️ Tech Stack

* **Core Language**: Python 3.11+
* **Asynchronous networking**: `aiohttp` & `asyncio`
* **Parsing**: `feedparser`
* **Storage**: SQLite 3 (with WAL mode enabled)
* **Visualization**: Streamlit & Pandas
* **Testing & Tools**: Pytest, Pytest-asyncio, Ruff

---

## 🚀 Roadmap

1. **Semantic Scoring**: Integrate lightweight NLP embeddings to score relevance based on contextual similarity instead of plain keyword matching.
2. **Automated Alerting**: Add notification connectors (e.g., Slack or email webhooks) to instantly report high-scoring entries.
3. **Background Daemon**: Build a lightweight systemd daemon or cron worker to automate periodic aggregator execution.

---

## 📄 License

This project is licensed under the MIT License.
