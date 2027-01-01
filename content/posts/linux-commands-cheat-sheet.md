---
title: "Linux Commands Cheat Sheet (2026): 50+ Common CLI Commands"
slug: "linux-commands-cheat-sheet"
author: "Lê Tuấn Anh"
date: "2026-12-19T10:00:00+07:00"
lastmod: "2027-01-01T16:30:00+07:00"
draft: false
mermaid: true
categories: ["Engineering", "DevOps", "Linux"]
tags:
  - "Linux"
  - "CLI"
  - "SRE"
  - "Troubleshooting"
  - "DevOps"
  - "Systemd"
  - "Networking"
keywords:
  - "linux commands cheat sheet"
  - "linux command cheat sheet"
  - "linux common commands cheat sheet"
  - "linux cheat sheet"
  - "sre linux commands"
description: "Copy-paste Linux commands cheat sheet (50+ common CLI commands): files, chmod, grep, ps, ss/curl networking, systemd, disk I/O, tar, rsync & SRE triage."
ShowToc: true
TocOpen: true
cover:
  image: "/images/posts/linux-commands-cheat-sheet-cover.jpg"
  alt: "Linux Commands Cheat Sheet for Production Engineering and SRE Triage"
  relative: false
canonicalURL: "https://tanhdev.com/posts/linux-commands-cheat-sheet/"
---

> **Answer-first:** Most Linux cheat sheets stop at `ls` and `cd`. During real production outages, you need fast, read-only diagnostics (`uptime`, `vmstat 1`, `ss -tulnp`, `journalctl -p err`, `lsof +L1`), cgroup v2 PSI memory checks, and eBPF/`bpftrace` kernel probes to isolate CPU saturation, OOM kills, unlinked disk bloat, or socket leaks safely before mutating state.

> **Prerequisite:** Basic SSH shell access on Linux (kernel 5.15+ or 6.8 LTS recommended for cgroup v2, PSI, and eBPF tooling) and `sudo` privileges for kernel trace or packet capture commands.

When a production node spikes at 3 AM, guessing flags wastes minutes. This field guide pairs the **60-second read-only SRE triage sequence** with copy-paste runbooks for processes, cgroup v2 memory pressure, storage I/O, `systemd`/`journald`, modern `iproute2` networking, `perf`/`bpftrace` eBPF tracing, and safe file operations.

---

## Top 15 Common Linux Commands (Quick Reference)

| Command | Purpose | Safe Production Example |
| :--- | :--- | :--- |
| `ls -lah` | List files with permissions, sizes, and hidden dotfiles | `ls -lah /var/log/nginx/` |
| `find` | Search files by name, type, size, or age | `find /var/log -name "*.log" -mtime +7 -size +100M` |
| `grep -rn` / `rg` | Recursive text search across configs or logs | `rg -n "error\|timeout" /var/log/app/` |
| `chmod` / `chown` | Update file permissions and ownership | `chmod 600 ~/.ssh/id_ed25519 && chown app:app /srv/app` |
| `ps aux` / `pgrep` | List running processes without matching `grep` | `pgrep -af "nginx\|go-app"` |
| `df -h` / `du -sh` | Check filesystem usage and directory sizes | `df -h; du -sh /var/log/* \| sort -h` |
| `free -h` | Show RAM, buffers/cache, `available`, and swap | `free -h` |
| `ss -tulnp` | Inspect listening TCP/UDP sockets and owning PIDs | `ss -tulnp \| grep -E ':80\|:443\|:5432'` |
| `curl -I` | Probe HTTP status, headers, and redirect targets | `curl -sSI https://example.com/health` |
| `systemctl status` | Check service state, uptime, and recent log lines | `systemctl status nginx --no-pager` |
| `journalctl -u` | Tail systemd logs filtered by unit and severity | `journalctl -u app.service -p err -n 50 --no-pager` |
| `tar -czvf` | Create compressed backup archives preserving perms | `tar -czvf backup-$(date +%F).tar.gz /etc/nginx/conf.d/` |
| `rsync -avz` | Resumable, compressed file sync over SSH | `rsync -avz --partial ./dist/ user@10.0.1.15:/var/www/app/` |
| `lsof +L1` | Find deleted files still held open on disk | `lsof +L1` |
| `ssh -L` | Forward a remote internal port safely over SSH | `ssh -N -L 15432:127.0.0.1:5432 user@bastion-host` |

---

## 60-Second Incident Triage Matrix

Run these commands in order when SSHing into a degraded Linux host. Every command below is **read-only** and safe under load:

| Step | Command | What It Isolates | Red Flag Signal |
| :--- | :--- | :--- | :--- |
| 1 | `uptime` | 1m / 5m / 15m load averages | Load > vCPU count and rising |
| 2 | `dmesg -T \| tail -n 30` | Kernel panics, OOM kills, hardware errors | `Out of memory: Killed process` |
| 3 | `vmstat 1 5` | Run queue (`r`), memory swap (`si`/`so`), CPU wait (`wa`) | `r > cores`, `si`/`so > 0`, `wa > 20%` |
| 4 | `mpstat -P ALL 1 3` | Per-core CPU saturation vs single-threaded lock | One core at `100%` (`%usr`/`%sys`) |
| 5 | `pidstat 1 3` | Per-process CPU, I/O, and context-switch hogs | Single PID spiking `%CPU` or `cswch/s` |
| 6 | `iostat -xz 1 3` | Block device saturation and queue wait | `await > 20ms` or `%util > 85%` |
| 7 | `free -h` | Real free memory (`available` vs `buff/cache`) | `available` near 0, swap active |
| 8 | `ss -s` | Total sockets by state (`estab`, `timewait`, `synrecv`) | Massive `CLOSE-WAIT` or `SYN-RECV` |

```mermaid
flowchart TD
    Start["Host Slow / 5xx Spike"] --> Load["Run: uptime + vmstat 1 5"]
    Load -->|"wa > 20%"| Disk["Disk I/O Bound<br/>iostat -xz 1 + lsof +L1 + df -ih"]
    Load -->|"r > vCPUs & us/sy high"| CPU["CPU Bound<br/>mpstat -P ALL 1 + pidstat 1"]
    Load -->|"si/so > 0 or dmesg OOM"| Mem["Memory / OOM<br/>free -h + ps --sort=-%mem"]
    Load -->|"CPU & Disk calm"| Net["Network / Socket Bound<br/>ss -s + ss -tanp + curl -w"]
```

---

## 1. Process Inspection, Memory, and cgroup v2 OOM Triage

Inspect running processes without polluting output with your own `grep`:

```bash
# Sort processes by elapsed runtime (oldest/longest-running first)
ps --sort=etime -eo pid,ppid,user,stat,%cpu,%mem,etime,args

# Top 15 memory consumers (RSS)
ps -eo pid,user,rss:10,%mem,%cpu,comm --sort=-rss | head -n 16

# Top 15 CPU consumers
ps -eo pid,user,%cpu,%mem,stat,comm --sort=-%cpu | head -n 16

# Filter processes cleanly without matching grep itself
pgrep -af "php-fpm|nginx|go-app"
ps -ef | grep '[n]ginx'

# Check kernel OOM killer events with human-readable timestamps
dmesg -T | grep -iE 'oom|killed process|out of memory'

# Inspect open file descriptors and listening ports for a specific PID
lsof -p <PID>
lsof -i :8080 -P -n
```

### Diagnosing cgroup v2 Memory Limits and PSI Stalls

Inside Kubernetes pods or `systemd` services on modern Linux kernels, processes are killed by **cgroup v2** limits even when host `free -h` looks healthy. Check Pressure Stall Information (PSI) first to measure real waiting time before hunting down individual PIDs:

```bash
# Host-wide stall percentages (some/full avg10, avg60, avg300)
head -n 2 /proc/pressure/cpu /proc/pressure/memory /proc/pressure/io

# Find which cgroup path owns a PID
cat /proc/<PID>/cgroup

# Inspect cgroup v2 hard limit, current usage, and OOM kill counters
CG="/sys/fs/cgroup$(cut -d: -f3 /proc/<PID>/cgroup)"
cat "$CG/memory.current" "$CG/memory.high" "$CG/memory.max"
cat "$CG/memory.events"

# Inspect CPU throttling events (nr_throttled / throttled_usec)
cat "$CG/cpu.stat"

# Run a risky maintenance job inside a bounded memory and CPU scope
sudo systemd-run --scope -p MemoryMax=1G -p CPUQuota=50% ./scripts/backfill.sh
```

> **Note:** On `cpu.stat`, a high `throttled_usec` ratio means a container is hitting its CFS CPU quota and stalling latency even when host-wide CPU usage is under 30%.

### Backgrounding Jobs Safely

```bash
# Run a script detached from the terminal, discarding stdout/stderr
nohup ./scripts/reindex.sh >/dev/null 2>&1 &

# Run as another user cleanly and capture logs
nohup sudo -u www-data ./scripts/worker.sh >> /var/log/worker.log 2>&1 &

# Check background jobs in current shell or inspect process tree
jobs -l
pstree -p <PID>
```

---

## 2. Disk Space, Inodes, and Storage I/O Runbook

A classic Linux trap: `df -h` reports **100% full**, yet `du -sh /*` adds up to only 60%. That happens when a process still holds an open file descriptor to a **deleted** log file, or when the filesystem runs out of **inodes**.

```bash
# Check filesystem block usage AND inode exhaustion
df -hT
df -ih

# Find top-level directory sizes on the current filesystem (-x prevents crossing mounts)
du -hx --max-depth=1 /var | sort -hr

# Find deleted files still held open by running processes (reclaim by restarting/truncating)
lsof +L1
# To free space immediately without restarting a process, truncate via /proc (use with care):
# : > /proc/<PID>/fd/<FD>

# Find files larger than 100MB on the root filesystem
find / -xdev -type f -size +100M -exec ls -lh {} + 2>/dev/null | sort -k5 -hr | head -n 20

# Real-time disk latency and utilization (requires sysstat package)
iostat -xz 1 5

# Identify which running processes generate the most disk reads/writes right now
sudo iotop -oPa -d 1

# Verify block devices, filesystems, and mount options
lsblk -f
findmnt -t ext4,xfs
```

---

## 3. Text Search, Log Slicing, and Stream Pipelines

Searching multi-gigabyte logs quickly without loading everything into memory:

```bash
# Search with line numbers (-n) and extended regex (-E)
grep -nE 'ERROR|timeout|connection refused' /var/log/app/error.log

# Search compressed rotated logs directly without gunzipping
zgrep -nE '502|504' /var/log/nginx/access.log.*.gz

# Context lines around a match: 5 lines before (-B) and 10 lines after (-A)
grep -n -B 5 -A 10 'panic:' /var/log/app/service.log

# Ripgrep (if installed): respects .gitignore and skips binaries automatically
rg -n --hidden -g '!*.min.js' 'ListenAndServe' ./

# Count top 10 client IPs from an NGINX access log
awk '{print $1}' /var/log/nginx/access.log | sort | uniq -c | sort -rn | head -n 10

# Count HTTP status codes (assuming status is field $9)
awk '{counts[$9]++} END {for (code in counts) print code, counts[code]}' /var/log/nginx/access.log | sort -k2 -rn

# Filter JSON structured logs with jq (e.g., 5xx responses or slow requests > 500ms)
jq -r 'select(.status >= 500 or .latency_ms > 500) | "\(.ts) \(.status) \(.latency_ms)ms \(.path)"' app.jsonl
```

---

## 4. Modern Networking and Socket Debugging

Modern Linux distributions deprecate `netstat` and `ifconfig` in favor of `ss` and `ip` (from `iproute2`), which read kernel netlink sockets directly and stay fast even with 100,000+ connections.

```bash
# Summary of all socket states
ss -s

# All listening TCP/UDP sockets with process names (-p) and numeric ports (-n)
ss -tulnp

# Inspect non-listening TCP connections filtered by state (find connection leaks)
ss -tan state close-wait
ss -tan state time-wait | wc -l

# View TCP send/receive queue buildup, retransmits, and congestion window
ss -tin state established '( dport = :443 or sport = :443 )'

# Check kernel TCP drop counters (listen overflows, SYN backlog drops)
nstat -az TcpExtListenOverflows TcpExtListenDrops TcpRetransSegs

# Measure exact HTTP request phase timings (DNS, TCP, TLS, TTFB, Total)
curl -sS -o /dev/null -w "dns=%{time_namelookup}s connect=%{time_connect}s tls=%{time_appconnect}s ttfb=%{time_starttransfer}s total=%{time_total}s code=%{http_code}\n" https://api.example.com/health

# DNS lookup (short answer + trace)
dig +short example.com A
dig @1.1.1.1 example.com +trace

# Routing table and interface addresses
ip -br addr
ip route get 8.8.8.8

# Capture first 50 packets on port 443 without DNS resolution
sudo tcpdump -ni any -c 50 port 443
```

### Socket Leak and Latency Decision Flow

```mermaid
flowchart TD
    S["502 / Timeout / High P99"] --> SS["Run: ss -s and nstat -az"]
    SS -->|"High CLOSE-WAIT"| CW["App Forgot socket/body.Close()<br/>Inspect PID via ss -tanp state close-wait"]
    SS -->|"High ListenOverflows"| LO["Accept Queue Full<br/>Raise somaxconn / Check slow workers"]
    SS -->|"High TcpRetransSegs"| RT["Packet Loss / MTU Issue<br/>Run tcpdump -ni any + mtr -rw"]
    SS -->|"Queues clean"| HTTP["Run curl -w phase timings"]
    HTTP -->|"High tls / connect"| NET["DNS / Firewall / TLS Handshake"]
    HTTP -->|"High ttfb"| APP["Upstream App / DB Saturation"]
```

---

## 5. Systemd Services and `journalctl` Forensics

```bash
# List failed units across the host
systemctl --failed

# Check service status, memory/CPU limits, and recent log lines
systemctl status nginx --no-pager

# Inspect exact resource caps and restart counters for a unit
systemctl show my-go-service -p MemoryCurrent,MemoryMax,CPUUsageNSec,NRestarts

# Analyze boot timing and dependency critical chain
systemd-analyze blame | head -n 15
systemd-analyze critical-chain my-go-service.service

# Reload unit files after editing /etc/systemd/system/*.service, then restart
sudo systemctl daemon-reload
sudo systemctl restart my-go-service

# List available boots and inspect logs from the previous crash boot
journalctl --list-boots
journalctl -b -1 -p err --no-pager

# Tail logs for a unit in real time or filter last 30 minutes as JSON
journalctl -u my-go-service -f
journalctl -u my-go-service --since "30 minutes ago" -p err --no-pager
journalctl -u my-go-service -n 20 -o json-pretty

# Check journald disk usage and reclaim logs older than 7 days
journalctl --disk-usage
sudo journalctl --vacuum-time=7d
```

---

## 6. Kernel Profiling and eBPF Diagnostics (`perf`, `bpftrace`, Tetragon)

When traditional userspace tools cannot explain tail latency spikes, unexpected process executions, or intermittent kernel stalls, eBPF probes inspect live kernel paths with negligible overhead (`< 1%` CPU on Linux 6.8 LTS).

### Sampling Hot CPU Stacks with `perf`

```bash
# Quick real-time view of top hot functions (kernel + userspace)
sudo perf top -p <PID>

# Record 15 seconds of stack samples at 99 Hz for offline flamegraph analysis
sudo perf record -F 99 -g -p <PID> -- sleep 15
sudo perf report --stdio --no-children | head -n 40
```

### Targeted Tracing with `bpftrace`

```bash
# Trace every new process execution with PID and arguments (spot fork storms)
sudo bpftrace -e 'tracepoint:syscalls:sys_enter_execve { printf("%d %s ", pid, comm); join(args->argv); }'

# Histogram of read() syscall latency (microseconds) for one process
sudo bpftrace -e 'tracepoint:syscalls:sys_enter_read /pid == <PID>/ { @start[tid] = nsecs; } tracepoint:syscalls:sys_exit_read /@start[tid]/ { @us = hist((nsecs - @start[tid]) / 1000); delete(@start[tid]); }'

# Count TCP retransmissions by destination address
sudo bpftrace -e 'tracepoint:tcp:tcp_retransmit_skb { @retrans[ntop(args->daddr)] = count(); }'
```

### In-Kernel Security Containment with Cilium Tetragon

Modern runtime remediation relies on synchronous in-kernel syscall enforcement rather than waiting days for emergency patch rollouts. With **Cilium Tetragon** `TracingPolicy` rules running on Kubernetes or bare-metal Linux, rogue `execve` or sensitive file-open attempts can be terminated via `SIGKILL` in under `12 µs` before syscall completion:

```bash
# Stream compact live syscall/security enforcement events from Tetragon
tetra getevents -o compact

# Filter events for a specific Kubernetes namespace or pod prefix
tetra getevents -o compact --namespace payments --pods api-

# Verify active eBPF programs loaded in the kernel
sudo bpftool prog list | head -n 30
```

### Memory and Kernel Incident Decision Map

```mermaid
flowchart TD
    OOM["Process Disappeared / Exit Code 137"] --> D["Check dmesg -T and memory.events"]
    D -->|"Host OOM Killer"| H["Global RAM Exhausted<br/>ps --sort=-rss + free -h"]
    D -->|"cgroup oom_kill > 0"| C["Container / Unit Limit Hit<br/>Inspect memory.max and memory.current"]
    D -->|"No OOM record"| S["External SIGKILL / Crash<br/>Check journalctl -b -1 and tetra getevents"]
    S -->|"Tetragon policy hit"| T["Syscall Violation Blocked in Kernel"]
    S -->|"App panic / segfault"| A["Inspect coredumpctl list"]
```

---

## 7. High-Signal `/proc`, `sysctl`, and Container Namespace Triage

When diagnosing Kubernetes worker nodes, Docker hosts, or tuned database servers, inspecting kernel parameters and container network namespaces directly avoids guessing inside minimal distroless containers that lack `curl`, `ss`, or `tcpdump`.

```bash
# Inspect key TCP, socket backlog, and virtual memory tunables
sysctl net.core.somaxconn net.ipv4.tcp_max_syn_backlog net.ipv4.ip_local_port_range vm.swappiness

# Check live kernel memory breakdown (Slab, PageTables, Cached, MemAvailable)
egrep 'MemTotal|MemAvailable|Cached|Slab|SReclaimable|PageTables|SwapTotal|SwapFree' /proc/meminfo

# Check per-process file descriptor limits vs currently open descriptors
PID=<PID>
ls /proc/$PID/fd | wc -l
grep 'Max open files' /proc/$PID/limits

# Enter a running container's network namespace from the host to run ss/tcpdump
# (works even on distroless or scratch images without debugging tools installed)
PID=$(crictl inspect <CONTAINER_ID> | jq -r '.info.pid')
sudo nsenter -t "$PID" -n ss -tan state all
sudo nsenter -t "$PID" -n tcpdump -ni eth0 -c 30 port 443

# Check conntrack table utilization (silent packet drops occur when count hits max)
cat /proc/sys/net/netfilter/nf_conntrack_count
cat /proc/sys/net/netfilter/nf_conntrack_max
```

| Kernel Counter / File | Healthy Baseline | Failure Symptom When Saturated |
| :--- | :--- | :--- |
| `net.core.somaxconn` | `>= 4096` on busy APIs | `TcpExtListenOverflows` climbs, clients see connection resets |
| `nf_conntrack_count / max` | `< 75%` utilization | Silent new-connection drops (`nf_conntrack: table full`) |
| `vm.swappiness` | `1–10` for DB/latency hosts | Swap thrashing spikes P99 latency even with page cache present |
| `/proc/<PID>/fd` vs limit | `< 70%` of soft limit | `EMFILE: too many open files` errors during traffic bursts |
| `SReclaimable` / `PageTables` | Proportional to workload | Kernel slab or page-table bloat hides outside process RSS |

---

## 8. Files, Permissions, Archives, and Remote Sync

```bash
# Standard permission bits: 755 (rwxr-xr-x) for dirs/scripts, 644 (rw-r--r--) for files
chmod 755 deploy.sh
chmod 600 ~/.ssh/id_ed25519
chown -R www-data:www-data /var/www/app/storage

# Create and extract gzipped tarballs preserving permissions
tar -czvf backup-$(date +%F).tar.gz /etc/nginx/conf.d/
tar -xzvf backup-2026-12-19.tar.gz -C /tmp/restore/

# Resumable, compressed file sync over SSH (trailing slash on source copies contents)
rsync -avz --partial --progress ./dist/ user@10.0.1.15:/var/www/app/

# Quick read-only SSH port forward (local 15432 -> remote internal Postgres 5432)
ssh -N -L 15432:127.0.0.1:5432 user@bastion-host
```

---

## 9. Production Safety Guardrails

1. **Never send `kill -9` (`SIGKILL`) first:** Always start with `kill -15 <PID>` (`SIGTERM`) so Go, Nginx, or database workers can flush buffers, close sockets, and drain active requests. Escalate to `kill -9` only if a process remains wedged after its drain timeout.
2. **Never run `rm -rf` with unquoted variables or blind wildcards:** Verify expansion with `ls` or `find <path> -print` before deleting.
3. **Avoid `chmod 777` on production directories:** Grant least-privilege group ownership (`chown user:group`, `chmod 750` / `640`) instead of opening world write access.
4. **Remember `grep` matches itself:** Use `pgrep -af <name>` or `grep '[p]attern'` so you never pipe your own `grep` PID into `xargs kill`.
5. **Bound risky debug commands:** Always pass `-c <count>` to `tcpdump`, `-n <lines>` to `journalctl`, and explicit durations (`-- sleep 15`) to `perf record` so diagnostics do not fill root disks or spike CPU during an incident.

---

## Related Reading

- [AWS EKS vs. ECS Fargate Comparison](/posts/aws-eks-vs-ecs-comparison/) — how container orchestration choices affect node-level Linux debugging and cgroup observability.
- [Architecture Reading Map](/reading-map/) — structured path across distributed systems, Linux internals, cloud security, and SRE runbooks.
- [Go pprof in Kubernetes: Remote CPU & Goroutine Profiling](/posts/go-pprof-kubernetes-remote-profiling/)
- [Chapter 1: How Systems Handle C10M — Linux epoll, io_uring & Go Netpoller](/series/high-concurrency-systems/how-systems-handle-c10m/)
- [Building Custom Kubernetes Operators with eBPF & Cilium in Go](/posts/building-custom-kubernetes-operators-ebpf-golang-cilium/)

{{< author-cta >}}

## Frequently Asked Questions

{{< faq q="Why use ss instead of netstat on modern Linux servers?" >}}
`netstat` reads `/proc/net/tcp` sequentially and slows sharply on hosts with tens of thousands of open sockets, and many distributions omit it by default. `ss` (from `iproute2`) queries kernel netlink sockets directly in constant-time batches and exposes richer TCP state filters like `ss -tan state close-wait`.
{{< /faq >}}

{{< faq q="Why does df -h show 100% disk usage when du -sh shows plenty of free space?" >}}
Two common causes: either a running process holds an open file descriptor to an unlinked (deleted) file (detected with `lsof +L1` and cleared by restarting or gracefully reloading that service), or the filesystem ran out of **inodes** (`df -ih`), usually from millions of tiny session or cache files.
{{< /faq >}}

{{< faq q="What is the difference between TIME_WAIT and CLOSE_WAIT in ss output?" >}}
`TIME_WAIT` is a normal TCP teardown state after your host closed the connection cleanly (usually harmless unless ephemeral ports run dry). `CLOSE_WAIT` means the remote peer closed the connection, yet your local application has not called `close()` on the socket, pointing directly to an application-level socket or HTTP client body leak.
{{< /faq >}}

{{< faq q="How do I confirm whether a process hit a cgroup v2 OOM limit versus host OOM?" >}}
Inspect `/proc/<PID>/cgroup` (or the unit's cgroup directory) and check `memory.events` for non-zero `oom_kill` counts alongside `dmesg -T`. A non-zero `oom_kill` value inside the unit cgroup confirms the process exceeded its container or `systemd` `MemoryMax` quota even if host `free -h` still shows ample RAM.
{{< /faq >}}

{{< faq q="When should I use kill -15 vs kill -9?" >}}
Always start with `kill -15` (`SIGTERM`), which lets processes run shutdown hooks, flush WAL/logs, and finish active requests. Use `kill -9` (`SIGKILL`) only when a process ignores `SIGTERM`, because the kernel terminates it immediately without cleanup.
{{< /faq >}}

## Explore by Category

- [Engineering](/categories/engineering/) — every in-depth article I have published on this topic.
- [DevOps](/categories/devops/) — every in-depth article I have published on this topic.
- [Linux](/categories/linux/) — every in-depth article I have published on this topic.
