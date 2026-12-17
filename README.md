
# Bazar.com — Distributed Online Bookstore
> This repository contains both Lab 1 and Lab 2 of the Bazar.com distributed bookstore.
> The original sections describe the Lab 1 baseline. The Lab 2 extensions are documented below.
## Project Overview

Bazar.com is a distributed online bookstore developed using a microservices architecture.

The system allows users to search for books, retrieve book information, and purchase available books.

The application consists of three independent REST-based microservices deployed using Docker Compose.

## Team Members

- Hala — Catalog Service, SQLite database, catalog operations and testing.
- Yamama — Order Service, purchase operations, and frontend integration.
- Integration, Docker testing, and documentation — Collaborative work.

## System Architecture

The project consists of three services:

### 1. Frontend Service (Port 5000)
- Provides the user-facing REST API.
- Forwards search and information requests to the Catalog Service.
- Forwards purchase requests to the Order Service.

### 2. Catalog Service (Port 5001)
- Stores book information in SQLite.
- Supports searching for books.
- Returns book details.
- Updates prices and available quantities.
- Prevents stock from becoming negative.

### 3. Order Service (Port 5002)
- Receives purchase requests.
- Communicates with the Catalog Service.
- Decreases book stock when a purchase is accepted.
- Saves successful orders in SQLite.
- Attempts to restore stock if saving an order fails.

## Communication Flow

Client
  |
  v
Frontend Service (5000)
  |
  |-- Search / Info --> Catalog Service (5001)
  |
  |-- Purchase ------> Order Service (5002)
                              |
                              v
                        Catalog Service (5001)

Catalog and Order each use their own SQLite database.

Services communicate through REST APIs using JSON.

## Technologies Used

- Python
- Flask
- REST APIs
- SQLite
- Docker
- Docker Compose
- Git and GitHub

## Running the Project

### Requirements

- Docker Desktop
- Docker Compose

### Start the Application

From the project root directory, run:

```bash
docker compose up --build -d
```

### Verify Containers

```bash
docker compose ps
```

### Stop the Application

```bash
docker compose down
```

Docker named volumes preserve the SQLite databases across container recreation.

Do not use `docker compose down -v` unless you intentionally want to delete the stored database volumes.

## API Endpoints

### Frontend Service — Port 5000

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /health | Check frontend status |
| GET | /search/{topic} | Search for books |
| GET | /info/{book_id} | Get book information |
| POST | /purchase/{book_id} | Purchase a book |

### Catalog Service — Port 5001

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /health | Check catalog status |
| GET | /search/{topic} | Search the catalog |
| GET | /info/{book_id} | Get book information |
| PUT | /update/{book_id} | Update quantity or price |

### Order Service — Port 5002

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /health | Check order service status |
| POST | /purchase/{book_id} | Process a purchase |

## Example Requests

### Search for Books

```http
GET http://127.0.0.1:5000/search/distributed%20systems
```

### Get Book Information

```http
GET http://127.0.0.1:5000/info/2
```

### Purchase One Book

```http
POST http://127.0.0.1:5000/purchase/2
Content-Type: application/json

{
  "quantity": 1
}
```

### Update Book Quantity

```http
PUT http://127.0.0.1:5001/update/2
Content-Type: application/json

{
  "quantity_delta": -1
}
```

## Testing

The following scenarios were tested:

1. Service health checks.
2. Book search and information retrieval.
3. Successful book purchases.
4. Stock updates after purchases.
5. Insufficient stock handling (HTTP 409).
6. Invalid purchase quantities (HTTP 400).
7. Nonexistent book information (HTTP 404).
8. SQLite persistence after Docker container recreation.
9. Concurrent purchase requests.
10. Simulated order-saving failures and stock restoration using mocks.

### Concurrency Test

Eight concurrent purchase requests were sent for a book with five available copies.

Results:

- Successful purchases: 5
- Rejected purchases: 3
- Final stock: 0
- Successful order records saved: 5

This test demonstrated that the stock did not become negative under the tested concurrent workload.

### Rollback Mock Tests

The Order Service was tested with simulated database failures.

- The stock restoration function was invoked after a simulated order-save failure.
- Failure of the stock restoration attempt was detected and logged.

These tests use mocks and do not establish full distributed transaction guarantees.

## Data Persistence

The Catalog and Order services use separate SQLite databases stored in Docker named volumes.

This allows book quantities and order records to remain available after container recreation.

## Known Limitations

The compensating stock-restoration mechanism is a best-effort recovery action.

Failures during network communication or compensation may require manual reconciliation. The system does not implement a fully atomic distributed transaction.

## Repository

https://github.com/Hala-Shakaa03/Bazar-com-Lab1


---

## Lab 2 — Replication, Caching and Consistency

Lab 2 extends the original Bazar.com application with service replication,
round-robin load balancing, frontend caching, and replica consistency.

### Team Contributions

- Yamama: Catalog replication, initial synchronization, database expansion,
  cache invalidation integration, Docker configuration, and documentation.
- Hala: Order replication, automatic recovery, frontend caching,
  load balancing, integration testing, and performance measurements.
- Final integration and validation: Collaborative work.

### Lab 2 Architecture

The application consists of five Docker containers:

| Service | Host Port |
|---------|-----------|
| Frontend | 5000 |
| Catalog 1 | 5001 |
| Catalog 2 | 5003 |
| Order 1 | 5002 |
| Order 2 | 5004 |

### Implemented Features

- Extended catalog containing seven books.
- Primary-secondary Catalog replication.
- Initial synchronization between Catalog replicas.
- Order replication with duplicate prevention and conflict detection.
- Persistent retry queue and automatic Order replication recovery.
- Round-robin load balancing across Catalog and Order replicas.
- In-memory frontend caching.
- Server-push cache invalidation and completion notifications.
- Cache consistency protection during updates.
- Separate persistent SQLite databases for backend replicas.

### Running Lab 2

Start Docker Desktop, then run:

```bash
docker compose -p bazar-lab2 up -d --build
```

Check the running containers:

```bash
docker compose -p bazar-lab2 ps
```

Check service availability:

```bash
curl http://localhost:5000/health
curl http://localhost:5001/health
curl http://localhost:5003/health
curl http://localhost:5002/health
curl http://localhost:5004/health
```

### Testing Cache Behavior

```bash
curl -i http://localhost:5000/info/5
curl -i http://localhost:5000/info/5
```

For an initially uncached book, the expected cache headers are
X-Cache: MISS followed by X-Cache: HIT.

### Testing a Purchase

```bash
curl -X POST http://localhost:5000/purchase/5 \
  -H "Content-Type: application/json" \
  -d '{"quantity":1}'
```

The purchase requires available stock and running backend services.

Verify Catalog consistency:

```bash
curl http://localhost:5001/info/5
curl http://localhost:5003/info/5
```

### Performance Evaluation

Five benchmark experiments were conducted using 50 runs per comparison.

| Measurement | Average |
|-------------|---------|
| Cache MISS | 49.904 ms |
| Cache HIT | 27.451 ms |
| Cache response time reduction | 44.99% |
| Duplicate replication acknowledgment | 32.900 ms |
| Local SQLite write | 22.325 ms |
| Replicated write | 88.726 ms |
| Additional write latency | 66.401 ms |
| End-to-end purchase response time | 331.745 ms |
| Cache invalidation | 28.216 ms |
| Cache invalidation completion | 36.640 ms |
| Actual Catalog update | 146.271 ms |

All 50 purchases in the purchase benchmark succeeded.

The isolated write benchmark does not represent a complete purchase.
Notification timings were measured separately from the actual Catalog update.

### Lab 2 Limitations

- Catalog writes depend on the primary replica.
- Order replicas may temporarily differ while replication is pending.
- Catalog replication failures may require manual recovery.
- The system does not guarantee fully atomic distributed transactions.
- Performance results represent the local test environment.

### Lab 2 Documentation

- [Design Report](docs/Lab2_Design_Report.pdf)
- [Performance Report](docs/Lab2_Performance_Report.pdf)
- [Program Output](docs/Lab2_Program_Output.txt)
- [Raw Performance Data](docs/lab2_performance_data/)

The original Lab 1 documentation is preserved in the docs directory.