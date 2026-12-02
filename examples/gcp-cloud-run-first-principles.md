---
title: Google Cloud Run from *First Principles*
eyebrow: First-Principles Guide · Cloud Infrastructure
lede: You hand Google a Docker image and get an HTTPS endpoint that scales to zero, until a background thread freezes, a cold start stalls checkout, or an idle VPC connector drains your bill.
date: 2026-12-02
kind: guide
themes: [cloud, containers, networking, backend]
cheat_sheet:
  - "# Google Cloud Run — Mental Model"
  - "- Cloud Run runs stateless HTTP containers on $PORT=8080 behind Google's L7 proxy."
  - "- /tmp lives in RAM (tmpfs); anything local vanishes when an instance scales to zero."
  - "- Gen 1 uses gVisor syscall emulation; Gen 2 boots a microVM with a real Linux kernel."
  - "- Request-only CPU (default) throttles your container to ~0 CPU the instant active requests hit 0."
  - "- Always-allocated CPU keeps background threads alive, though idle instances still shut down without min-instances."
  - "- Every deploy writes an immutable Revision; traffic splits and rollbacks update a routing pointer."
  - "- Direct VPC Egress (Gen 2) drops proxy VMs; private calls verify Google OIDC aud + roles/run.invoker."
---

## The Illusion | An HTTPS Endpoint Without Idle VMs {#container-contract}

You write a Python or Go web server, wrap it in a `Dockerfile`, and run `gcloud run deploy`. Thirty seconds later, Google hands back an `https://billing-api-xyz.a.run.app` URL with automatic TLS, load balancing, and zero servers to patch.

It feels like a managed VM that sleeps when idle. That model holds until your endpoint saves an uploaded CSV to `./tmp/export.csv` or caches OAuth state in a global `dict`. Five minutes later, half your users hit `404` and the rest get logged out mid-checkout.

Nothing crashed. Cloud Run is not a sleeping VM—it is an ephemeral, request-driven sandbox governed by the **Container Runtime Contract**.

When a request arrives, Google Front End (GFE) terminates TLS at the edge and forwards HTTP traffic through a regional proxy to a container listening on `0.0.0.0:$PORT` (default `8080`). There is no persistent local disk: `/tmp` is an in-memory `tmpfs` carved from your RAM limit, and the whole filesystem vanishes when the scheduler reaps an idle instance.

```diagram
{
  "type": "concept-map",
  "label": "Diagram 1",
  "title": "The Container Contract: Why Statelessness Is Mandatory",
  "arrows": "bidirectional",
  "footer_note": "Writing to /tmp eats container RAM and evaporates on scale-down.",
  "cards": [
    {
      "kicker": "EDGE PROXY",
      "title": "GFE + Cloud Run Router",
      "tone": "oat",
      "items": [
        "Terminates TLS at edge",
        "Enforces IAM + OIDC auth",
        "Buffers & routes to $PORT"
      ]
    },
    {
      "kicker": "SANDBOX INSTANCE",
      "title": "Container on $PORT=8080",
      "tone": "clay",
      "dashed": true,
      "items": [
        "Binds 0.0.0.0:$PORT",
        "/tmp is in-memory tmpfs",
        "Reaped at idle -> $0 cost"
      ]
    },
    {
      "kicker": "DURABLE STATE",
      "title": "External Managed Stores",
      "tone": "sky",
      "items": [
        "Cloud SQL / Postgres rows",
        "Memorystore Redis state",
        "Cloud Storage object blobs"
      ]
    }
  ]
}
```

Watch what actually hits your process socket on port `8080`. Cloud Run’s edge proxy strips raw client TCP details, injects tracing and forwarding headers, and hands your server plain HTTP/1.1 or HTTP/2 cleartext inside the sandbox.

```wire HTTP Request Entering Your Container on $PORT
POST /v1/invoices HTTP/1.1 # GFE already terminated client TLS
Host: billing-api-xyz.a.run.app # Original public hostname preserved
X-Forwarded-For: 203.0.113.42 # Client IP appended by Google proxy
X-Forwarded-Proto: https # Tells your app the edge connection used HTTPS
X-Cloud-Trace-Context: 4f9a1c...;o=1 # Distributed trace ID injected at edge
Content-Type: application/json # Body buffered or streamed to 0.0.0.0:8080

{"order_id": "ord_901"} # App reads $PORT (8080), never hardcodes 3000
```

Because the scheduler can spin up ten clones during a spike and destroy nine minutes later, local memory and files belong strictly to a single request or warm cache. Durable state lives in Postgres, Redis, or Cloud Storage.

## Cold Starts | Scale-to-Zero, Startup Probes, and Warm Instances {#cold-starts}

Scale-to-zero is why Cloud Run costs `$0` at 3:00 AM. After roughly 15 minutes with zero in-flight requests, the scheduler terminates every container instance and releases the compute.

Now imagine a 9:00 AM launch email hits a 900 MB FastAPI + pandas image. The first caller waits 8 seconds, or Cloud Run’s boot probe kills the container mid-import and returns `503 Service Unavailable`.

Trace the path from zero instances to the first `200 OK`. Cloud Run withholds traffic until three gates clear: image streaming and sandbox creation, process bind on `$PORT`, and the **startup probe**.

```diagram
{
  "type": "pipeline",
  "label": "Diagram 2",
  "title": "Cold Start Path: Zero Instances to First Byte",
  "caption": "No user request enters your container until the startup probe passes.",
  "rows": [
    {
      "heading": "COLD START CRITICAL PATH",
      "nodes": [
        {"title": "HTTPS Request", "sub": "Hits GFE edge", "meta": "0 warm instances"},
        {"title": "Autoscaler 0->1", "sub": "Allocates sandbox", "meta": "Gen 1 or Gen 2", "tone": "clay"},
        {"title": "Image + Boot", "sub": "Stream layers, exec", "meta": "Startup CPU Boost", "tone": "clay"},
        {"title": "Startup Probe", "sub": "TCP/HTTP :8080", "meta": "Gates all traffic", "tone": "olive"}
      ]
    },
    {
      "group": {
        "heading": "RUNTIME READY",
        "nodes": [
          {"title": "Bind 0.0.0.0", "sub": "Listen on $PORT"},
          {"title": "Serve Request", "sub": "Forwarded by proxy", "tone": "olive"}
        ]
      },
      "branches_heading": "MITIGATION LEVERS",
      "branches": [
        {"title": "min-instances = 1", "sub": "Keeps 1 warm container ready", "tone": "sky"},
        {"title": "Liveness Probe", "sub": "Restarts wedged containers", "tone": "oat"}
      ]
    }
  ]
}
```

By default, Cloud Run runs a TCP check on `$PORT`. If your server binds `8080` *before* loading an ML model or warming a database pool, the TCP check passes too early and live traffic hits an unready app. An HTTP `startupProbe` on `/readyz` holds incoming requests until initialization completes.

Two platform levers shape cold starts: **Startup CPU Boost** and **Execution Environment** (`gen1` vs `gen2`). Startup CPU Boost temporarily doubles vCPUs during boot and for ~10 seconds after serving starts (1 vCPU boosts to 2) for pennies per thousand boots.

:::compare
### [clay] First Generation (gen1 · gVisor)
Runs your container inside **gVisor**, Google’s user-space application kernel written in Go that intercepts and emulates Linux syscalls.

Cold starts are lean and fast for standard HTTP microservices, and it allows memory limits below 512 MiB. Niche syscalls, `cgroups`, or network filesystems can fail under emulation.

### [sky] Second Generation (gen2 · microVM)
Boots a hardware-backed **microVM** with a dedicated guest Linux kernel, giving full Linux syscall compatibility, `cgroups`, and NFS support.

Requires at least 512 MiB RAM and can boot slightly slower on tiny images, yet delivers higher sustained CPU, better network throughput, and **Direct VPC Egress**.
:::

When even a 1.5-second cold start breaks your SLA, `--min-instances=1` keeps one warm container exempt from scale-to-zero, trading tail spikes for a fixed baseline bill.

```yaml Cloud Run Service Spec — Startup Probe, Gen 2, and CPU Boost
spec:
  template:
    metadata:
      annotations:
        run.googleapis.com/execution-environment: gen2
        run.googleapis.com/startup-cpu-boost: "true"
        autoscaling.knative.dev/minScale: "1"
    spec:
      containerConcurrency: 80
      containers:
        - image: us-docker.pkg.dev/acme/api/billing:v42
          ports:
            - containerPort: 8080
          startupProbe:
            httpGet:
              path: /readyz
              port: 8080
            periodSeconds: 2
            failureThreshold: 10
```

## Concurrency | Why --concurrency=80 Breaks Background Threads {#concurrency-and-cpu}

AWS Lambda runs one invocation per sandbox at a time. Cloud Run does the opposite: a single container instance multiplexes many simultaneous HTTP requests over one process.

In the Cloud Console, new services default to `--concurrency=80` (up to a hard ceiling of `1,000`). If you deploy via `gcloud` or Terraform on initial service creation, Cloud Run sets default concurrency to `80 × vCPUs` (so 2 vCPUs start at `160`), unless you specify a fractional CPU below `1` vCPU, which forces concurrency down to `1`.

That multiplexing saves huge amounts of money on I/O-bound Node, Go, or `async` Python services, because 80 requests waiting on Postgres share one container’s RAM. It also triggers two classic production bugs: **request-only CPU throttling** and **head-of-line blocking**.

```diagram
{
  "type": "lanes",
  "label": "Diagram 3",
  "title": "Request-Only CPU Throttling vs. Always-Allocated CPU",
  "caption": "With default request-only billing, CPU drops near zero the instant active requests hit 0.",
  "rows": [
    {
      "name": "Request-Only",
      "sub": "Default (--cpu-throttling)",
      "tone": "rust",
      "blocks": [
        {"text": "POST /track -> 202", "tone": "clay"},
        {"text": "CPU throttled (~0%)", "tone": "rust", "bold": true},
        {"text": "Next request", "tone": "oat"}
      ]
    },
    {
      "name": "Always-Allocated",
      "sub": "--no-cpu-throttling",
      "tone": "olive",
      "tracks": [
        {
          "label": "HTTP Loop",
          "blocks": [
            {"text": "POST /track -> 202", "tone": "sky"},
            {"text": "idle gap", "tone": "muted", "dashed": true},
            {"text": "Next request", "tone": "sky"}
          ]
        },
        {
          "label": "Bg Thread",
          "blocks": [
            {"text": "queued", "tone": "muted", "dashed": true},
            {"text": "flush batch to BigQuery", "tone": "olive"}
          ],
          "note": "Runs cleanly while idle"
        }
      ]
    }
  ]
}
```

Look closely at the top lane. When your handler returns `202 Accepted` and spawns a Python `asyncio.create_task()` or Go goroutine to flush analytics after the response leaves, Cloud Run sees `active_requests == 0` and immediately throttles the container’s CPU cgroup down near zero. Your background task freezes mid-flight—either timing out connections or flushing minutes later when an unrelated health check or user request wakes the CPU.

:::note[warn] Always-Allocated CPU Does Not Prevent Scale-to-Zero
Passing `--no-cpu-throttling` keeps CPU allocated for the lifetime of the container instance, even when zero requests are active. Cloud Run will still shut down that idle instance after inactivity unless you also set `--min-instances >= 1`. For durable async work, enqueue to Cloud Tasks or Pub/Sub before returning `202`.
:::

The second trap is concurrency tuning. If a single request runs CPU-heavy image resizing or holds Python’s GIL for 400 ms, leaving concurrency at `80` lets the load balancer pile 80 requests onto one saturated core while refusing to spin up new instances. Dropping `--concurrency=1` (or `4` for multi-worker servers) forces the autoscaler to add fresh instances instead of queueing behind a blocked CPU.

## Revisions | Immutable Snapshots, Traffic Splits, and Instant Rollback {#revisions-and-rollbacks}

On a traditional VM fleet, deploying version `v42` mutates files in place across running hosts. When a subtle serialization bug hits 5% of production carts, rolling back means re-running your CI pipeline, waiting six minutes for builds, and hoping the old artifact still boots cleanly.

Cloud Run treats every deployment like a functional commit. Running `gcloud run deploy` never overwrites a running container; it creates a brand-new, **immutable Revision** (`orders-api-00042-k9x`) that freezes the container image digest, environment variables, secrets, memory limit, and concurrency flag together.

The Cloud Run **Service** is a thin routing table pointing percentages and named URL tags at one or more frozen Revisions.

```diagram
{
  "type": "stack",
  "label": "Diagram 4",
  "title": "Mutable VM Fleet vs. Immutable Cloud Run Revisions",
  "caption": "Revisions freeze code + config together so rollbacks change a routing pointer.",
  "columns": [
    {
      "heading": "Mutable VM Fleet (In-Place)",
      "tone": "rust",
      "layers": [
        {"name": "Deploy v42", "detail": "Overwrites v41 binary on host", "badge": "mutable"},
        {"name": "Env Drift", "detail": "Manual SSH tweak breaks parity", "badge": "risk"},
        {"name": "Rollback", "detail": "Rebuild + redeploy from CI", "badge": "6+ min"}
      ]
    },
    {
      "heading": "Cloud Run Revisions (Immutable)",
      "tone": "olive",
      "layers": [
        {"name": "rev-00041", "detail": "Image @sha256:a1b + v41 env", "badge": "90%"},
        {"name": "rev-00042", "detail": "Image @sha256:f9c + v42 env", "badge": "10% canary"},
        {"name": "Rollback", "detail": "Flip service pointer to 00041", "badge": "< 2 sec"}
      ]
    }
  ]
}
```

Because `rev-00041` stays frozen and intact in the background, a canary release and emergency rollback take seconds with zero rebuilds.

:::steps
- **Deploy without sending live traffic:** Push the new image with `--no-traffic --tag=canary`. Cloud Run boots `rev-00042`, runs its startup probe, and exposes `https://canary---orders-api-xyz.a.run.app` for smoke tests while real users stay 100% on `rev-00041`.
- **Shift 10% of production traffic:** Update the routing table (`--to-revisions=rev-00042=10,rev-00041=90`). Cloud Run’s proxy splits incoming requests probabilistically across the two revision pools, scaling each pool independently.
- **Roll back in one atomic pointer swap:** If error rates spike on `rev-00042`, point `100%` back to `rev-00041`. No container rebuild happens; the proxy stops routing to `00042` immediately.
:::

```bash Canary Deploy, Tagged Test URL, and 1-Second Rollback
gcloud run deploy orders-api \
  --image us-docker.pkg.dev/acme/api/orders@sha256:f9c2... \
  --no-traffic --tag canary

gcloud run services update-traffic orders-api \
  --to-revisions=orders-api-00042-k9x=10,orders-api-00041-m2p=90

gcloud run services update-traffic orders-api \
  --to-revisions=orders-api-00041-m2p=100
```

## Security and VPC | Direct VPC Egress, IAM Invoker, and OIDC Tokens {#networking-and-iam}

Private networking and service-to-service authentication are where most teams trip over outdated defaults.

Suppose your Cloud Run API needs to query a private Postgres instance on `10.8.0.5` inside your VPC. Historically, you had to deploy a **Serverless VPC Access connector**—a pool of `e2-micro` Compute Engine proxy VMs sitting in a `/28` subnet that you paid for 24/7, even when your containers scaled to zero.

With Gen 2, **Direct VPC Egress** eliminates the proxy fleet altogether. Cloud Run attaches an internal VPC IP address straight onto each container’s network interface inside your target subnet, giving you ~1 Gbps of throughput per instance, lower latency, and `$0` idle connector VM charges.

Authentication works in the opposite direction: protecting a private Cloud Run service (`--no-allow-unauthenticated`) from unauthorized callers. Putting two services inside the same VPC does *not* make them trust each other. Every caller must carry a Google-signed **OIDC identity token** inside `Authorization: Bearer <JWT>`, and Cloud Run’s proxy checks both the token’s `aud` (audience) claim and the caller service account’s `roles/run.invoker` IAM binding before forwarding a byte.

```diagram
{
  "type": "sequence",
  "label": "Diagram 5",
  "title": "Private Service-to-Service Auth via Metadata OIDC + IAM",
  "caption": "Cloud Run verifies the JWT signature, aud claim, and roles/run.invoker at the proxy.",
  "lanes": [
    {"name": "Caller Container", "tone": "oat"},
    {"name": "Metadata Server", "tone": "sky"},
    {"name": "Target Run Proxy", "tone": "clay"},
    {"name": "Target Container", "tone": "olive"}
  ],
  "steps": [
    {"from": 0, "to": 1, "text": "GET identity?audience=https://...", "tone": "sky"},
    {"from": 1, "to": 0, "text": "Signed OIDC JWT (aud=target)", "tone": "sky"},
    {"from": 0, "to": 2, "text": "POST /charge · Bearer <JWT>", "tone": "clay"},
    {"from": 2, "to": 2, "pill": "Verify sig + aud + roles/run.invoker", "pill_tone": "olive"},
    {"from": 2, "to": 3, "text": "Forward HTTP -> :8080", "tone": "olive", "badge": "200 OK"}
  ]
}
```

Inside Google Cloud, your calling container never stores static JSON service-account keys. It asks the local link-local metadata server (`metadata.google.internal`) for an identity token scoped to the exact HTTPS URL of the receiving service.

```wire Fetching an OIDC Token from the Metadata Server (Inside Caller)
GET /computeMetadata/v1/instance/service-accounts/default/identity?audience=https://billing-api-xyz.a.run.app HTTP/1.1 # Target URL must match aud claim
Host: metadata.google.internal # Link-local metadata endpoint inside container
Metadata-Flavor: Google # Mandatory header preventing SSRF token theft

HTTP/1.1 200 OK # Returns signed RS256 OIDC JWT (~1 hour lifetime)
eyJhbGciOiJSUzI1NiIsImtpZCI6Ij... # Attach as Authorization: Bearer <token>
```

When private calls fail in staging, the error code tells you exactly which layer rejected the request before your container code ever ran.

:::traces
- `Bearer <OAuth2 access token>` | [no:401 Unauthorized] | Cloud Run’s proxy expects an **OIDC ID token** (`fetch_id_token`), not a GCP OAuth access token.
- `OIDC JWT with aud=https://wrong-url` | [no:401 Unauthorized] | The `aud` claim inside the token does not match the target service URL or custom audience.
- `Valid OIDC JWT, missing IAM role` | [mid:403 Forbidden] | Signature and `aud` passed, yet the caller service account lacks `roles/run.invoker` on the target service.
- `Valid OIDC JWT + roles/run.invoker` | [yes:200 OK] | Proxy validates identity at the edge and forwards the request cleanly to `:8080`.
:::

## Trade-Offs | When Cloud Run Is the Wrong Tool {#when-to-leave-cloud-run}

Cloud Run removes cluster ops for stateless HTTP APIs, webhooks, internal microservices, and scheduled jobs. It is *not* a replacement for every container workload.

Walk away from Cloud Run Services when your workload crosses four physical boundaries: requests running longer than **60 minutes** (the hard Cloud Run Service ceiling; default is 5 minutes), persistent stateful clusters like Kafka brokers or Postgres primaries that need local block storage and stable DNS identities, multi-container Kubernetes DaemonSets or custom CRDs, or flat 24/7 compute where committed GKE Spot/Standard nodes beat per-vCPU-second serverless pricing.

| Platform | Execution Unit | Scale-to-Zero | Max Request / Runtime | Reach For It When |
| :--- | :--- | :--- | :--- | :--- |
| **Cloud Run Services** | Stateless HTTP/gRPC container | [yes:Native ($0 idle)] | 60 min per request | Spiky HTTP APIs, webhooks, microservices |
| **Cloud Run Jobs** | Gen 2 batch task container | [yes:Native post-exit] | 168 hours (7 days) | Migrations, ETL batches, nightly reports |
| **Cloud Functions (2nd gen)** | Function source on Cloud Run | [yes:Native ($0 idle)] | 60 min (HTTP) | Lightweight event glue without Dockerfiles |
| **GKE (Autopilot / Standard)** | Kubernetes Pods & StatefulSets | [mid:Via HPA/KEDA] | Unlimited | Stateful workloads, meshes, flat 24/7 load |
| **AWS App Runner** | Managed web container | [no:Min 1 provisioned] | 120 sec HTTP timeout | Simple AWS web APIs with steady traffic |
| **AWS Fargate (ECS)** | Serverless container tasks | [mid:Via external wake] | Unlimited task life | Long-running AWS services and daemon workers |

:::tldr The Cloud Run Mental Model
Treat every Cloud Run instance as a short-lived, horizontally cloned HTTP worker listening on `$PORT=8080`. Keep state in external stores, keep HTTP handlers free of post-response background work unless CPU is always allocated with warm instances, route VPC traffic over Gen 2 Direct VPC Egress, and lean on immutable Revisions for zero-downtime rollbacks.
:::

:::note[tip] Quick Production Checklist Before Shipping
Set an HTTP `startupProbe` on `/readyz` so traffic waits for heavy imports, enable `startup-cpu-boost`, verify `--concurrency` matches whether your handler is I/O-bound (`80+`) or CPU-bound (`1`), and bind `roles/run.invoker` explicitly instead of exposing internal microservices with `--allow-unauthenticated`.
:::
