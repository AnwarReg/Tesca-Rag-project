# Tesca RAG — Improvement Plan

## Objective

Develop Tesca into an evaluated, secure RAG application for technical and business documentation, while building practical AI engineering, AI security, and cloud engineering skills.

Use six to eight focused working days for Phases 1–7 as a time budget. This is a secondary winter break project. Experiments and findings will guide the final scope. Phase 8 is a separate, optional extension with its own time budget.

Work in small phases, with two related improvements per phase. For each phase, discuss the concepts, implement and evaluate the changes, document the findings, and review the results before proceeding. Independent implementation and evaluation tasks may run in parallel.

## Phase 1 — Evaluation foundation

Estimated duration — one day.

### 1. Evaluation dataset

- Expand the three existing fictional manual questions into a labeled dataset of approximately 30–50 questions.
- Cover semantic retrieval, exact identifiers, numerical specifications, multi-step procedures, ambiguous questions, and unanswerable questions.
- Record reference answers and supporting document passages or pages.
- Reserve a holdout subset for final comparisons after retrieval and routing choices are fixed. Use the development questions for tuning.

### 2. Evaluation framework

- Run questions against the existing retrieval and generation pipeline.
- Measure Recall@K, Mean Reciprocal Rank (MRR), answer correctness, faithfulness, abstention accuracy, latency, and estimated API cost.
- Save reproducible baseline results and the actual retrieved passages.
- Verify existing tenant isolation before introducing additional retrieval paths. Repeat the check when a new retrieval or FAQ path is added.

**Deliverable** — A labeled synthetic dataset, reusable evaluation runner, and baseline results for the original RAG implementation.

## Phase 2 — Document processing and citations

Estimated duration — one day.

### 1. Chunking

- Compare existing fixed-character windows with token-based and page-aware or section-aware chunking.
- Evaluate how chunk boundaries, size, overlap, and document structure affect retrieval.
- Retain the approach justified by the measurements.

### 2. Page-level citations

- Preserve document and page metadata during ingestion.
- Associate retrieved passages with their supporting pages.
- Display citations with the answer and evaluate whether they support its claims.

**Deliverable** — Improved ingestion with measured chunking results and verifiable citations.

## Phase 3 — Advanced retrieval

Estimated duration — one day.

### 1. Hybrid search

- Combine pgvector semantic retrieval with PostgreSQL keyword search.
- Test exact error codes, component names, model numbers, and numerical specifications.
- Compare against vector-only retrieval on the same corpus and questions.

### 2. Reranking

- Retrieve a larger candidate set and rerank it before selecting the passages sent to Gemini.
- Measure retrieval quality, latency, and estimated cost.
- Retain reranking if the measured benefits justify the added complexity.

**Deliverable** — A measured comparison of vector-only, hybrid, and reranked retrieval.

## Phase 4 — Intelligent question routing

Estimated duration — one day.

### 1. User-configured FAQ routing

- Allow businesses to upload verified questions and approved answers.
- Route confidently matched questions to their verified answers using deterministic execution.
- Route other questions through the RAG pipeline.
- Scope FAQ access to the authenticated owner and evaluate false matches, accuracy, latency, and cost.

### 2. Evidence-based abstention

- Explore mechanisms for recognizing insufficient retrieved evidence.
- Evaluate correct abstentions, incorrect answers, and unnecessary refusals.
- Handle ambiguous questions with clarification when appropriate.

**Deliverable** — A configurable question-routing pipeline with measured quality, latency, and cost.

## Phase 5 — Prompt injection security

Estimated duration — one day.

### 1. Direct prompt injection

- Create synthetic inputs that attempt to override the assistant's instructions.
- Measure attack success against the current pipeline.
- Implement targeted guardrails and measure their effectiveness, including effects on normal answers.

### 2. Indirect prompt injection

- Create synthetic uploaded documents containing malicious instructions.
- Evaluate whether the model follows retrieved instructions.
- Treat retrieved document content as untrusted data and compare defensive approaches.

**Deliverable** — A documented prompt injection benchmark with baseline and post-change results.

## Phase 6 — Data security and trust

Estimated duration — one day.

### 1. Document poisoning

- Test conflicting and deliberately corrupted synthetic documents.
- Investigate document provenance, source trust, and conflicting evidence.
- Measure how defensive changes affect legitimate retrieval and answer quality.

### 2. Authorization and information leakage

- Review existing Clerk authentication and application-level document ownership filters.
- Create synthetic tenants with separate confidential documents.
- Verify document access, retrieval, FAQ routing, and generated responses against ownership boundaries.
- Test information leakage and assess whether PostgreSQL row-level security or other database controls are justified.
- Enforce critical authorization and isolation decisions in application code and database controls.

**Deliverable** — A security evaluation suite covering document trust, information leakage, and tenant isolation.

## Phase 7 — Cloud engineering and deployment

Estimated duration — one to two days.

### 1. Asynchronous document ingestion

- Store original PDFs in S3 and send ingestion jobs through SQS.
- Run a separate ECS ingestion worker for extraction, chunking, and embedding.
- Expose document processing status.
- Handle retries, duplicate messages, idempotency, partial failures, and dead-letter queues.
- Add appropriate upload and API resource limits.

### 2. Deployment and operational reliability

- Diagnose the previous CI/CD failure.
- Test the application and deployment configuration locally.
- Add structured logging and deployment smoke tests.
- Review AWS configuration, secrets management, and IAM permissions.
- Check AWS billing and remaining credits before deployment, then deploy, test, destroy, and verify cleanup within the one-hour AWS window.

**Deliverable** — A functioning worker architecture, verified deployment, and confirmed cleanup.

## Phase 8 — Local Kubernetes deployment, scalability and reliability engineering (optional)

Begin only after Phase 7 is complete and the user chooses to pursue the extension. A minimal deployment and one or two reliability experiments form the initial scope. Time-box the remaining experiments according to available time and local machine capacity.

### Objective and architecture

- Build a separate multi-node local Kubernetes cluster using kind or a suitable equivalent. Reuse the API and asynchronous ingestion worker from Phase 7.
- Keep the existing AWS deployment and Terraform infrastructure intact. Use separate Kubernetes manifests, local configuration and synthetic data. Avoid provisioning cloud resources or depending on AWS services for the experiments.
- Run local PostgreSQL with pgvector and provide local equivalents for the queue and object-storage interfaces. Confirm that the selected queue and KEDA scaler can work together locally before implementing autoscaling.
- Establish a comparable Docker Compose baseline using the same workload, application version, queue behavior, and host resource budget.
- Learn how Kubernetes schedules, observes, scales, and recovers workloads while measuring the operational complexity that each capability introduces.

### 1. Deployment, scheduling and scalability

- Deploy the API and worker using Pods, Deployments, Services, ConfigMaps, Secrets, and persistent storage.
- Configure resource requests and limits. Observe scheduling across nodes, CPU contention, memory pressure, and how resource settings affect stability.
- Configure readiness, liveness, and where appropriate startup probes. Test delayed initialization and unhealthy processes to understand traffic routing and container recovery.
- Measure concurrent API requests and synthetic ingestion jobs with fixed workloads and repeated runs.
- Compare fixed replica counts, Horizontal Pod Autoscaling for the API, and queue-based worker scaling with KEDA. Track queue backlog, replica counts, throughput, scaling lag, and tail latency under bursts of work.
- Use a deterministic local embedding or generation substitute for infrastructure load tests. A small, separately measured live-model sample may be used only if wanted and covered by existing API allowances. Keep model latency and API quotas distinct from orchestration measurements.

### 2. Reliability, workload recovery and operational controls

- Inject failures by terminating API pods and ingestion workers, including a worker that has started a job but has not acknowledged completion. Verify recovery, retry behavior, idempotency, and duplicate prevention.
- Simulate a local node becoming unavailable or drain a node. Measure rescheduling and recovery. Explore topology spread constraints, graceful termination, and PodDisruptionBudgets for voluntary disruptions.
- Exercise rolling deployments and rollbacks, including a deliberately unhealthy release in the isolated cluster. Observe readiness-gated traffic, rollout status, availability, and recovery time.
- Apply network policies and service isolation using a local networking implementation that supports enforcement. Demonstrate permitted API-to-database and worker-to-queue traffic and blocked unauthorized traffic.
- Monitor and troubleshoot using Kubernetes events, pod logs, resource metrics, queue depth, and application health. Correlate worker retries and request failures with the injected fault.
- Explore a saturation and backpressure experiment that increases concurrent load until the API, queue, worker, or database becomes the bottleneck. Compare the behavior before and after scaling or resource adjustments.
- Optionally restart the local database workload and observe persistence and recovery. Distinguish application recovery from database availability and durability.

### Evaluation and benchmarking

For each selected experiment, record the hypothesis, baseline, controlled change, workload, cluster configuration, repeated measurements, and observed trade-offs.

- Measure ingestion throughput, API latency including p50 and p95, failed requests, retry and duplicate counts, queue backlog, time to recover, CPU and memory use, and scaling behavior.
- Use the same synthetic documents, request mix, concurrency, test duration, resource budget, and dependency configuration when comparing Docker Compose and Kubernetes. Report environment differences that cannot be controlled.
- Measure steady-state behavior as well as burst and failure behavior. Evaluate whether additional orchestration improves the observed outcome and whether the extra complexity is justified.
- Clearly label the environment as a simulated multi-node cluster on one physical host. Node termination and network experiments demonstrate local orchestration behavior; they cannot establish resilience against independent physical hardware or availability-zone failures.

### Documentation and deliverable

- Create reproducible local setup and teardown instructions, architecture diagrams, Kubernetes manifests, and load and failure experiment scripts.
- Save raw measurements, benchmark charts, explanations of the relevant Kubernetes concepts, implementation decisions, limitations, and engineering trade-offs.
- Add a dedicated infrastructure and reliability section to the GitHub README after experiments are completed.

**Deliverable** — An isolated local Kubernetes environment and a documented set of scalability and reliability experiments, with Docker Compose comparisons where meaningful. No AWS spending is required for Phase 8.

## Experiment documentation

For every experiment, maintain a record containing:

1. Problem and hypothesis.
2. Underlying AI or security concept.
3. Baseline implementation and measured results.
4. Proposed change.
5. Testing methodology and dataset.
6. Experimental results.
7. Latency, cost, quality, security, and implementation trade-offs where relevant.
8. Limitations and decision about retaining the change.

Report synthetic benchmark results as synthetic results. Any future claims about production or customer impact require separate evidence.

## GitHub presentation

Build presentation and documentation incrementally alongside implementation.

- Professional README explaining the problem, application, and technology stack.
- Application screenshots and system architecture diagrams.
- RAG ingestion, retrieval, routing, and security diagrams.
- Reproducible local setup and evaluation instructions.
- Quality and security experiment records and before-and-after benchmark charts.
- Documented engineering decisions and trade-offs.
- Small, meaningful Git commits for distinct changes and verified experiment results.

The current deployment workflow runs on pushes to `main`. Use a development branch for ongoing work and coordinate deployment with the planned cloud test window.

## Collaboration and review

For each phase, review the concepts and current code, then parallelize independent work where appropriate. Verify the combined implementation and document the findings before its review.

At the end of each phase, discuss:

- How the implementation works.
- What the experiments demonstrated.
- How the results relate to AI engineering, security, or cloud engineering.
- Interview-relevant concepts and engineering decisions.
- Which changes to retain and what to investigate next.

## Starting point

The repository already contains the original RAG pipeline, fictional Vela V300 manual, three labeled questions, and a retrieval inspection script under `backend/evaluation/`. The first live retrieval run is pending. Phase 1 begins by verifying that local run and expanding the benchmark.
