# Bazar.com â€” Distributed Online Bookstore
## Distributed Operating Systems Lab 1 â€” Design and Test Report

- **Team members:** Hala and Yamama
- **Repository:** https://github.com/Hala-Shakaa03/Bazar-com-Lab1
**Integrated branch:** `integration`

### 1. Project Overview

Bazar.com is a distributed online bookstore implemented with three independent Python Flask microservices. The system supports book searches, book information retrieval, and purchases through RESTful HTTP endpoints using JSON. Docker Compose starts the services as separate containers and connects them through a shared container network. SQLite provides persistent storage for book inventory and purchase records.

The main objective is to demonstrate service separation, HTTP-based interservice communication, persistent state, and correct handling of competing purchase requests.

### 2. System Architecture and Service Responsibilities

```text
                        Client (HTTP / JSON)
                                |
                                v
                    Frontend Service :5000
                       /              \
             GET search/info        POST purchase
                     |                    |
                     v                    v
             Catalog Service :5001   Order Service :5002
                  |                       |
                  |<-- GET /info/{id} ----|
                  |<-- PUT /update/{id} --|
                  v                       v
             Catalog SQLite          Orders SQLite
             (Docker volume)         (Docker volume)
```

**Frontend service (port 5000):** Exposes `/search/<topic>`, `/info/<book_id>`, and `/purchase/<book_id>` as a single client-facing API. It forwards requests to the appropriate backend service and returns the backend's HTTP response.

**Catalog service (port 5001):** Stores book identifiers, titles, topics, quantities, and prices in SQLite. It provides search, book information, and stock/price updates. Stock updates use a SQLite transaction to protect inventory against concurrent decrements.

**Order service (port 5002):** Validates purchase quantities, requests book information, decrements inventory via the Catalog REST API, and stores successful purchases in its own SQLite database. If saving an order raises an error after a successful stock update, it attempts a compensating stock restoration and logs a critical error if restoration fails.

The services use separate databases rather than sharing tables directly. The Order and Catalog services communicate over HTTP within the Docker Compose network.

### 3. REST API Design

| Service | Method | Endpoint | Purpose |
|---|---|---|---|
| Frontend | GET | `/search/<topic>` | Search for books |
| Frontend | GET | `/info/<book_id>` | Retrieve book details |
| Frontend | POST | `/purchase/<book_id>` | Submit a purchase |
| Catalog | GET | `/search/<topic>` | Search inventory |
| Catalog | GET | `/info/<book_id>` | Return price and stock |
| Catalog | PUT | `/update/<book_id>` | Update stock or price |
| Order | POST | `/purchase/<book_id>` | Validate and record a purchase |
| All services | GET | `/health` | Basic health response |

A purchase request contains JSON such as `{"quantity": 1}`. Successful purchases return **HTTP 201** with an order ID. Invalid quantities return **HTTP 400**; an attempt to buy more copies than are available returns **HTTP 409**. Unknown book IDs in the Catalog information endpoint return **HTTP 404**. These status codes let clients distinguish successful operations from validation and stock errors.

### 4. Deployment and Data Persistence

Each service has its own Docker image, and `docker-compose.yml` defines the three services, ports, environment variables, and dependencies. The frontend is accessible locally at `http://127.0.0.1:5000`; the backend services are exposed at ports `5001` and `5002` for testing.

Start the application from the repository root with `docker compose up --build -d`. Inspect the containers with `docker compose ps`. To stop the containers while keeping data, use `docker compose down`.

Named Docker volumes store the SQLite files for Catalog and Order, with database paths supplied through environment variables. Recreating the containers did not reset either the recorded inventory quantities or the saved order records. Removing volumes using `docker compose down -v` would delete the persisted database data and should be avoided unless a reset is intentional.

### 5. Testing and Observed Results

The integrated system was exercised through the frontend HTTP API and direct database queries. The following outcomes were observed:

| Test case | Observed result |
|---|---|
| Service startup and health | All three containers running; Order `/health` returned `running` |
| Search and book information | Search returned matching books; information endpoints returned price and stock |
| Successful purchase | Book 2 stock decreased from 5 to 4; a successful order record was saved |
| Insufficient stock | Request for 10 copies when only 4 remained returned **409**; stock stayed at 4 |
| Invalid quantity (`0` or `"two"`) | Both requests returned **400**, with an explanatory error |
| Unknown book information (`/info/99`) | Returned **404**, `Book not found` |
| Concurrent purchases | Eight simultaneous requests for five copies: **5 successes (201), 3 rejections (409)** |
| Inventory after concurrency test | Book 3 stock was **0**, not negative |
| Orders after concurrency test | Five separate successful book-3 order rows (order IDs 2â€“6); six total orders including book 2 |
| Persistence after rebuilding containers | Book 2 stock remained 4; book 3 remained 0; six orders remained saved |
| Rollback unit test | Mocked order-save failure caused the application to call `restore_stock(2, 1)` and return **500** |
| Compensation failure unit test | A mocked failed restoration returned `stock_restored: false` and generated a critical log entry |

The concurrency result demonstrates inventory protection for the tested eight-request workload. The restoration tests use Python mocks: they verify error handling and function calls, **not** successful distributed recovery over the real network.

### 6. Limitations and Conclusion

Bazar.com implements a best-effort compensating action when saving an order fails after stock has been decremented. This is not an atomic distributed transaction: a network timeout, uncertain update outcome, or failure during compensation may still leave inventory and order data inconsistent. Production-grade recovery would require additional reconciliation and reliable event/transaction management.

The project demonstrates a working microservices architecture using Flask, REST, Docker Compose, and independently persisted SQLite databases. Integration tests verified purchases, validation, inventory limits, container recreation, and concurrent requests. Together, the results illustrate both the benefits of independently deployed services and the consistency challenges of distributed operations.

### 7. Team Contributions

- **Hala:** Catalog service, inventory database and update logic, Catalog Docker setup, catalog tests, and integration/testing work.
- **Yamama:** Order service, purchase logic and order storage, frontend gateway, and service deployment setup.
**Shared work:** Service integration, Docker Compose validation, end-to-end and concurrency testing, and project documentation.
