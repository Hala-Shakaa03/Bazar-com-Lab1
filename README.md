
# Bazar.com — Distributed Online Bookstore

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
