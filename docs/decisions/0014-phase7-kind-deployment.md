# 0014 Phase 7.2: running the stack on kind

Result: `scripts/kind_up.sh` and `scripts/kind_deploy.sh` bring the stack up on a kind cluster. The migration Job completed, redis, postgres, both api pods and the worker reached `1/1 Running` with 0 restarts, and `scripts/kind_smoke_test.sh` passed: `/healthz` and `/readyz` answered 200 and an unsigned webhook was rejected with 401.

1. **What the smoke test shows.** The receiver starts, reaches Postgres and Redis through the cluster Services, and rejects an unsigned delivery. It does not show event processing: the cluster has no public address, so GitHub cannot deliver to it, and no event has been queued or handled there. Processing is covered by the test suite and by the Compose run in Phase 4.

2. **Measured memory at idle** (read from each container's cgroup with `scripts/measure_memory.sh`, two readings that agreed):

   | Pod | Current MiB | Peak MiB |
   | --- | --- | --- |
   | worker | 479 | 502 |
   | api (each of two) | 72 to 73 | 73 to 74 |
   | postgres | 70 | 84 |
   | redis | 7 to 8 | 11 |

   The figures include file cache, so process memory is somewhat lower. They were taken with no events handled.

3. **Limits set from the measurements.** Worker 512 Mi request and 1 Gi limit, api 96 Mi and 192 Mi, redis 32 Mi and 64 Mi. Each limit is roughly twice the idle peak, which is a margin chosen by judgement, not one measured under load. Postgres keeps its starting values (256 Mi request, 512 Mi limit) because it was measured on an empty database. The new limits were not applied to a cluster before the local cluster was deleted, so the CI job added in 7.3 is their first run.

4. **The cluster database is empty.** The development data (110,223 microsoft/vscode issues with vectors) lives in the Compose volume. The migration Job creates the schema only. Duplicate detection on any other deployment therefore needs the data restored into it; how that is done for EC2 is decided in 7.6.

5. **Images are loaded, not pulled.** `kind_up.sh` builds `issuepilot-api:local` and `issuepilot-worker:local` and loads them with `kind load docker-image`; the manifests use `imagePullPolicy: IfNotPresent`. The CI smoke test in 7.3 will do the same with the images it has just built.

6. **Size and memory with the real data, under Compose** (2026-12-19). The development database is 539 MB. The `issues` table with its indexes is 530 MB, of which the HNSW index on the embedding column is 214 MB. `docker stats` on the idle Compose stack showed the worker at 509 MiB, the api at 114 MiB, redis at 22 MiB and postgres at 44 MiB, about 690 MiB in total. The postgres figure is a cold reading; it will grow as queries bring index and table pages into memory, and it is not measured under load.

7. **Duplicate search is scoped to one repository.** `find_similar` only returns older issues of the same repo as the issue being triaged, so the vscode corpus is not needed by a deployment where the app is installed only on the sandbox repository. Decided on 2026-12-19: the EC2 deployment is seeded with nothing. Its database holds only the issues of the sandbox repository, created after deployment.

Limits:
- Memory was measured at idle only; worker memory while embedding a batch is not measured.
- One node, no Ingress, and the api is reached through `kubectl port-forward`.
- The worker's probes show that Redis is reachable, not that the worker loop is alive (see 0013).
