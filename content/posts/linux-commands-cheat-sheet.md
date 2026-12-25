---
title: "Linux Commands Cheat Sheet (2026): 50+ Common CLI Commands"
slug: "linux-commands-cheat-sheet"
author: "Lê Tuấn Anh"
date: "2026-12-19T10:00:00+07:00"
lastmod: "2026-12-25T21:45:00+07:00"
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
  image: "/images/posts/default-post-11.jpg"
  alt: "Linux Commands Cheat Sheet for Production Engineering and SRE Triage"
  relative: false
canonicalURL: "https://tanhdev.com/posts/linux-commands-cheat-sheet/"
---

> **Answer-first:** Most Linux cheat sheets stop at `ls` and `cd`. In production, you need fast, read-only diagnostics first (`uptime`, `vmstat 1`, `ss -tulnp`, `journalctl -p err`, `lsof +L1`) to isolate whether an outage is CPU saturation, OOM kill, unlinked disk bloat, or socket exhaustion before mutating state.

When a production box spikes at 3 AM, guessing flags wastes minutes. This reference pairs the **60-second SRE triage sequence** with copy-paste commands for processes, storage, logs, networking, `systemd`, and safe file operations.

---

## Top 15 Common Linux Commands (Quick Reference)

| Command | Purpose | Safe Production Example |
| :--- | :--- | :--- |
| `ls -lah` | List files with permissions, sizes & hidden dotfiles | `ls -lah /var/log/nginx/` |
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

## 1. Process Inspection, Memory & OOM Triage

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

# Inspect open file descriptors & listening ports for a specific PID
lsof -p <PID>
lsof -i :8080 -P -n
```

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

## 2. Disk Space, Inodes & Storage I/O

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
```

---

## 3. Text Search, Log Slicing & Stream Pipelines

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

## 4. Modern Networking & Socket Debugging

Modern Linux distributions deprecate `netstat` and `ifconfig` in favor of `ss` and `ip` (from `iproute2`), which read kernel netlink sockets directly and stay fast even with 100,000+ connections.

```bash
# Summary of all socket states
ss -s

# All listening TCP/UDP sockets with process names (-p) and numeric ports (-n)
ss -tulnp

# Inspect non-listening TCP connections filtered by state (find connection leaks)
ss -tan state close-wait
ss -tan state time-wait | wc -l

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

---

## 5. Systemd Services & `journalctl` Logs

```bash
# List failed units across the host
systemctl --failed

# Check service status, memory/CPU limits, and recent log lines
systemctl status nginx --no-pager

# Reload unit files after editing /etc/systemd/system/*.service, then restart
sudo systemctl daemon-reload
sudo systemctl restart my-go-service

# Tail logs for a unit in real time
journalctl -u my-go-service -f

# Inspect errors from the last 30 minutes
journalctl -u my-go-service --since "30 minutes ago" -p err --no-pager

# Check journald disk usage and reclaim logs older than 7 days
journalctl --disk-usage
sudo journalctl --vacuum-time=7d
```

---

## 6. Files, Permissions, Archives & Remote Sync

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

## 7. Production Safety Guardrails (Avoid These Traps)

1. **Never run `kill -9` (`SIGKILL`) first:** Always send `kill -15 <PID>` (`SIGTERM`) so Go, Nginx, or database workers can flush buffers, close sockets, and drain in-flight requests. Only escalate to `kill -9` if the process is wedged after draining.
2. **Never run `rm -rf` with unquoted variables or trailing wildcards blindly:** Run `ls` or `find <path> -print` first to verify expansion before deleting.
3. **Avoid `chmod 777` on production directories:** Grant least-privilege group ownership (`chown user:group`, `chmod 750` / `640`) instead of opening world write access.
4. **Remember `grep` matches itself:** Use `pgrep -af <name>` or `grep '[p]attern'` so you don't accidentally pipe your own `grep` PID into `xargs kill`.

---

**Related Reading:**
- [Go pprof in Kubernetes: Remote CPU & Goroutine Profiling](/posts/go-pprof-kubernetes-remote-profiling/)
- [Chapter 1: How Systems Handle C10M — Linux epoll, io_uring & Go Netpoller](/series/high-concurrency-systems/how-systems-handle-c10m/)
- [Building Custom Kubernetes Operators with eBPF & Cilium in Go](/posts/building-custom-kubernetes-operators-ebpf-golang-cilium/)

{{< author-cta >}}

## Frequently Asked Questions

{{< faq q="Why use ss instead of netstat on modern Linux servers?" >}}
`netstat` reads `/proc/net/tcp` sequentially and becomes noticeably slow on hosts with tens of thousands of open sockets, and it is no longer installed by default in many distributions. `ss` (from `iproute2`) queries kernel netlink sockets directly in constant-time batches and exposes richer TCP state filters like `ss -tan state close-wait`.
{{< /faq >}}

{{< faq q="Why does df -h show 100% disk usage when du -sh shows plenty of free space?" >}}
Two common causes: either a running process still holds an open file descriptor to an unlinked (deleted) file—detected with `lsof +L1` and cleared by restarting or gracefully reloading that service—or the filesystem has exhausted its **inodes** (`df -ih`), which happens when millions of tiny session or cache files exist.
{{< /faq >}}

{{< faq q="What is the difference between TIME_WAIT and CLOSE_WAIT in ss output?" >}}
`TIME_WAIT` is a normal TCP teardown state after your host closed the connection cleanly (usually harmless unless ephemeral ports are exhausted). `CLOSE_WAIT` means the remote peer closed the connection, but your local application has not called `close()` on the socket—indicating an application-level socket or HTTP client body-close leak.
{{< /faq >}}

{{< faq q="When should I use kill -15 vs kill -9?" >}}
Always start with `kill -15` (`SIGTERM`), which allows processes to run shutdown hooks, flush WAL/logs, and finish active requests. Use `kill -9` (`SIGKILL`) only when a process is unresponsive to `SIGTERM` because it terminates immediately at the kernel level without cleanup.
{{< /faq >}}

## Explore by Category

- [Engineering](/categories/engineering/) — every in-depth article I have published on this topic.
- [DevOps](/categories/devops/) — every in-depth article I have published on this topic.
- [Linux](/categories/linux/) — every in-depth article I have published on this topic.
