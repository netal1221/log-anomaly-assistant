"""Seed runbooks for ChromaDB semantic retrieval."""

INITIAL_RUNBOOKS = [
    {
        "id": "rb-db-pool-exhaustion",
        "title": "PostgreSQL Connection Pool Exhaustion",
        "category": "Database",
        "severity_hint": "CRITICAL",
        "error_pattern": (
            "ConnectionPoolTimeout: Timed out waiting <NUM> for connection from <IP> "
            "SQLSTATE <HEX> remaining connection slots are reserved active=<NUM>/<NUM>"
        ),
        "root_cause": (
            "Application connection pool is saturated due to slow queries, unclosed transactions, "
            "or max_connections limit reached on PostgreSQL."
        ),
        "fix_steps": [
            "Inspect active and idle-in-transaction connections: `SELECT pid, state, query_start, query FROM pg_stat_activity WHERE state != 'idle';`",
            "Terminate long-running blocked queries: `SELECT pg_terminate_backend(<pid>);`",
            "Increase HikariCP / SQLAlchemy pool_size or deploy PgBouncer transaction pooling.",
            "Enforce statement_timeout in database config to prevent runaway queries."
        ],
        "prevention": "Add connection leak detection, query latency alerts, and PgBouncer connection multiplexing.",
    },
    {
        "id": "rb-oom-killed",
        "title": "Container / Process Out of Memory (OOMKilled)",
        "category": "Compute & Memory",
        "severity_hint": "CRITICAL",
        "error_pattern": (
            "MemoryError: JavaScript heap out of memory OutOfMemoryError killed process "
            "exit code <NUM> RSS=<NUM> exceeded cgroup limit"
        ),
        "root_cause": (
            "Unbounded in-memory caching, large payload buffering, or memory leak caused the "
            "process RSS to exceed container memory limits."
        ),
        "fix_steps": [
            "Verify OOM event via `dmesg -T | grep -i oom` or `kubectl describe pod <pod-name>`.",
            "Capture a heap snapshot before restart (`--heapsnapshot-signal=SIGUSR2` or `tracemalloc`) to locate retained objects.",
            "Stream large files/responses instead of loading full payloads into memory.",
            "Raise container memory limits temporarily while patching the leak."
        ],
        "prevention": "Set bounded LRU cache sizes, enable memory profiling in staging, and configure horizontal autoscaling on memory pressure.",
    },
    {
        "id": "rb-nginx-502",
        "title": "Nginx 502 Bad Gateway / Upstream Prematurely Closed",
        "category": "Networking & Proxy",
        "severity_hint": "HIGH",
        "error_pattern": (
            "connect() failed (<NUM>: Connection refused) while connecting to upstream <IP> "
            "upstream prematurely closed connection HTTP <NUM> Bad Gateway"
        ),
        "root_cause": (
            "Upstream application workers crashed, restarted, or timed out before sending response headers."
        ),
        "fix_steps": [
            "Check upstream service health & logs: `systemctl status app-worker` or `kubectl get pods`.",
            "Verify socket/port binding matches Nginx `proxy_pass` upstream target.",
            "Align `proxy_read_timeout` and `keepalive_timeout` between Nginx and backend worker.",
            "Increase worker concurrency (`uvicorn --workers` / Gunicorn worker count) if queue is saturated."
        ],
        "prevention": "Configure graceful shutdown hooks, readiness probes, and upstream health checks with automatic failover.",
    },
    {
        "id": "rb-redis-timeout",
        "title": "Redis Cache Connection Refused / Timeout",
        "category": "Cache",
        "severity_hint": "HIGH",
        "error_pattern": (
            "RedisConnectionException: Unable to connect to <IP> ECONNREFUSED "
            "Command timed out after <NUM> READONLY You can't write against a read only replica"
        ),
        "root_cause": (
            "Redis instance restarted, failover promoted a replica without updating client endpoint, "
            "or heavy `KEYS *` command blocked the single-threaded event loop."
        ),
        "fix_steps": [
            "Verify Redis liveness and role: `redis-cli -h <host> ping && redis-cli info replication`.",
            "Check slowlog for blocking O(N) commands: `redis-cli slowlog get 10`.",
            "Ensure client uses Redis Sentinel / Cluster-aware endpoint after failover.",
            "Implement circuit-breaker fallback to database if cache is temporarily unreachable."
        ],
        "prevention": "Replace `KEYS` with `SCAN`, enable Redis Sentinel HA, and set strict client connect/socket timeouts.",
    },
    {
        "id": "rb-auth-bruteforce",
        "title": "Authentication Brute-Force / Invalid JWT Surge",
        "category": "Security",
        "severity_hint": "HIGH",
        "error_pattern": (
            "AuthError: Invalid credentials or JWT signature verification failed from <IP> "
            "HTTP <NUM> Unauthorized excessive failed login attempts"
        ),
        "root_cause": (
            "Credential stuffing / brute-force attack from external IPs, or a broken client "
            "deploying stale signing keys."
        ),
        "fix_steps": [
            "Identify offending source IPs and block/rate-limit them at WAF or Nginx (`limit_req_zone`).",
            "Check if JWT JWKS / secret rotation recently occurred and verify all auth pods share the active key.",
            "Enable progressive exponential backoff or temporary account lockout on repeated 401s.",
            "Audit successful logins around the spike window for compromised accounts."
        ],
        "prevention": "Enforce WAF IP rate limiting, MFA on privileged accounts, and zero-downtime dual-key JWT rotation.",
    },
    {
        "id": "rb-disk-full",
        "title": "Disk Space Exhaustion (ENOSPC)",
        "category": "Storage",
        "severity_hint": "CRITICAL",
        "error_pattern": (
            "IOError: ENOSPC: no space left on device write failed at <PATH> "
            "cannot create temp file disk usage <NUM>"
        ),
        "root_cause": (
            "Unrotated log files, orphaned container images, or runaway core dumps filled the root or data volume."
        ),
        "fix_steps": [
            "Inspect disk usage and inode exhaustion: `df -h && df -i`.",
            "Locate largest directories: `du -sh /var/log/* /tmp/* | sort -hr | head -n 15`.",
            "Safely truncate oversized active logs (`truncate -s 0 <logfile>`) and prune unused Docker artifacts (`docker system prune -f`).",
            "Verify database WAL / write queues recover cleanly after freeing space."
        ],
        "prevention": "Configure logrotate compression + retention policies and alert at 80% disk/inode utilization.",
    },
    {
        "id": "rb-ssl-handshake",
        "title": "TLS / SSL Certificate Expired or Handshake Failure",
        "category": "Security & Networking",
        "severity_hint": "HIGH",
        "error_pattern": (
            "SSLError: certificate verify failed certificate has expired "
            "TLS handshake timeout x509 unknown authority"
        ),
        "root_cause": (
            "Leaf or intermediate TLS certificate expired, auto-renewal daemon failed, "
            "or system clock skew broke certificate validity checks."
        ),
        "fix_steps": [
            "Inspect live certificate chain and expiry: `openssl s_client -connect <host>:443 -servername <host> | openssl x509 -noout -dates`.",
            "Renew certificate via Certbot / ACME (`certbot renew --force-renewal`) or cert-manager.",
            "Reload ingress/reverse proxy after renewal (`nginx -s reload`).",
            "Verify NTP clock sync (`timedatectl status`)."
        ],
        "prevention": "Monitor certificate expiration 30/14/7 days ahead and automate ACME renewal verification.",
    },
    {
        "id": "rb-db-deadlock",
        "title": "Database Transaction Deadlock Detected",
        "category": "Database",
        "severity_hint": "MEDIUM",
        "error_pattern": (
            "OperationalError: deadlock detected Process <NUM> waits for ShareLock on transaction <NUM> "
            "SQLSTATE 40P01"
        ),
        "root_cause": (
            "Concurrent transactions acquire row/table locks in inconsistent order, forcing the DB engine to abort one."
        ),
        "fix_steps": [
            "Review PostgreSQL deadlock graph in logs to identify the two conflicting SQL statements.",
            "Standardize lock acquisition order across services (e.g., always lock parent/lower IDs first).",
            "Keep transactions short—move external HTTP calls outside DB transactions.",
            "Add bounded exponential-backoff retry on SQLSTATE 40P01."
        ],
        "prevention": "Enforce consistent locking order and idempotent retry middleware for transient serialization errors.",
    },
    {
        "id": "rb-kafka-lag",
        "title": "Kafka Consumer Lag / Rebalance Storm",
        "category": "Messaging",
        "severity_hint": "HIGH",
        "error_pattern": (
            "CommitFailedException: Offset commit cannot be completed group rebalance in progress "
            "consumer lag=<NUM> exceeded max.poll.interval.ms"
        ),
        "root_cause": (
            "Message processing took longer than `max.poll.interval.ms`, causing the coordinator to kick "
            "the consumer out and trigger repeated partition rebalances."
        ),
        "fix_steps": [
            "Check consumer group lag: `kafka-consumer-groups.sh --bootstrap-server <broker> --describe --group <group>`.",
            "Reduce `max.poll.records` or raise `max.poll.interval.ms` so batches finish before heartbeat timeout.",
            "Offload heavy downstream work to async worker pools or increase partition + consumer count.",
            "Switch to `CooperativeStickyAssignor` to minimize stop-the-world rebalances."
        ],
        "prevention": "Alert on consumer lag growth rate and decouple slow I/O from the Kafka poll loop.",
    },
    {
        "id": "rb-rate-limit-429",
        "title": "Upstream API Rate Limiting (HTTP 429)",
        "category": "External Integrations",
        "severity_hint": "MEDIUM",
        "error_pattern": (
            "HttpClientError: HTTP <NUM> Too Many Requests rate limit exceeded "
            "Retry-After=<NUM> quota exhausted"
        ),
        "root_cause": (
            "Burst traffic or retry storm without jitter exceeded third-party or internal gateway rate quotas."
        ),
        "fix_steps": [
            "Respect `Retry-After` headers and apply jittered exponential backoff.",
            "Enable response caching / request coalescing for duplicate read queries.",
            "Queue non-urgent outbound calls through a token-bucket rate limiter.",
            "Request quota bump or distribute traffic across provisioned keys if legitimate growth."
        ],
        "prevention": "Implement client-side token bucket throttling and circuit breakers to prevent retry amplification.",
    },
    {
        "id": "rb-dns-failure",
        "title": "DNS Resolution Failure (EAI_AGAIN / NXDOMAIN)",
        "category": "Networking",
        "severity_hint": "HIGH",
        "error_pattern": (
            "gaierror: Temporary failure in name resolution EAI_AGAIN getaddrinfo failed "
            "could not resolve host <IP>"
        ),
        "root_cause": (
            "CoreDNS / local resolver overloaded, UDP conntrack table exhausted, or upstream VPC DNS unreachable."
        ),
        "fix_steps": [
            "Test DNS resolution from host/pod: `dig <service-host>` and `cat /etc/resolv.conf`.",
            "Check CoreDNS pod health, CPU throttling, and error logs.",
            "Enable NodeLocal DNSCache or increase client DNS TTL caching.",
            "Inspect `conntrack` table limits if UDP DNS packets are dropping."
        ],
        "prevention": "Deploy NodeLocal DNSCache and use connection pooling to reduce repeated DNS lookups.",
    },
    {
        "id": "rb-fd-exhaustion",
        "title": "File Descriptor Limit Reached (EMFILE)",
        "category": "OS & Runtime",
        "severity_hint": "CRITICAL",
        "error_pattern": (
            "OSError: EMFILE: too many open files open sockets=<NUM> ulimit exceeded"
        ),
        "root_cause": (
            "Unclosed sockets, HTTP keep-alive leaks, or file handles exceeded OS `ulimit -n` soft limit."
        ),
        "fix_steps": [
            "Inspect open file descriptors for the PID: `ls -l /proc/<pid>/fd | wc -l` and `ulimit -n`.",
            "Check leaked CLOSE_WAIT sockets via `ss -tanp | grep CLOSE-WAIT`.",
            "Ensure HTTP clients/DB drivers reuse shared session pools instead of instantiating per request.",
            "Raise `LimitNOFILE=65536` in systemd service unit or container security limits."
        ],
        "prevention": "Reuse HTTP/DB client sessions via dependency injection and alert when open FDs exceed 75% of ulimit.",
    },
]
