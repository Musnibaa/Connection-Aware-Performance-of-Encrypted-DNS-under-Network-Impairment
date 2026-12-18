# Computer Networks Project — Revised Research and Execution Plan

**Working title:** Connection-Aware Performance of Encrypted DNS Under Delay and Packet Loss  
**Platform:** Windows 11 + VirtualBox Ubuntu 26.04.1 VM (6 GB RAM, 4 vCPUs, 50 GB disk, NAT + SSH port forwarding)  
**Team:** Solo  
**Time budget:** 1–2 weeks  
**Deliverables:** Reproducible implementation, raw data, analysis, report, presentation, packet-capture demonstration

> **Revision status:** This version incorporates a methodological review of the earlier plan. The central change is that the project no longer treats one fresh `kdig` process per query as a fair representation of encrypted DNS performance. It explicitly separates cold connections from queries sent over an already established connection, increases the sample size, controls application timeouts, validates timings against packet captures, and removes the invalid synthetic “DNS + HTTP/3 page-load time” calculation.

---

# 1. Executive decision: what this project is — and is not

This is a **controlled course-project measurement study**, not a claim of a new DNS protocol, a full reproduction of the 2024 IEEE paper, or a publication-ready research contribution.

The strongest feasible project is:

1. Implement a local DNS testbed in which one resolver/proxy exposes conventional DNS over UDP (DoUDP), DNS over TLS (DoT), DNS over HTTPS (DoH), and DNS over QUIC (DoQ).
2. Measure both:
   - **Cold connection:** a new client process and new transport connection for each DNS query.
   - **Connection reuse:** multiple queries over one persistent DoT, DoH, or DoQ connection, with the first query separated from subsequent queries.
3. Apply controlled delay and packet-loss profiles, including random and bursty loss.
4. Use enough trials to make tail-latency estimates meaningful, preserve all failures, and calculate confidence intervals.
5. Use packet captures to verify connection setup, reuse, retransmissions, packet loss and the timing interpretation.
6. Keep HTTP/3 0-RTT as a **separate, optional demonstration** unless time permits a properly instrumented client. Do not add its timing to DNS timings and call the sum a page-load result.

## 1.1 Revised main research question

**How do connection establishment and connection reuse change the latency and reliability of DoT, DoH and DoQ under controlled network delay and random versus bursty packet loss?**

Supporting questions:

- **RQ1 — Cold connections:** How do the four DNS transports compare when each query requires a new connection?
- **RQ2 — Reuse:** How much does persistent-connection reuse change the latency of DoT, DoH and DoQ after the first query?
- **RQ3 — Network impairment:** How do random and bursty packet loss affect transaction latency, timeouts and transport recovery?
- **RQ4 — Interaction:** Does the relative performance ranking change between cold and reused connections, or between random and bursty loss?
- **RQ5 — Packet-level explanation:** Which observed delays are associated with connection establishment, application-level timeout/retry behaviour, TCP retransmission, or QUIC loss recovery?

DoUDP remains the unencrypted baseline. It is connectionless, so do not label its repeated queries as “connection reuse.”

## 1.2 What counts as the project contribution

Do **not** claim that “packet loss in encrypted DNS has never been studied” or that this project is the first to evaluate it. Prior work already studies DoQ performance, and a 2025 preprint uses NetEm to introduce delay and random loss. A December 2026 preprint also reports a much larger connection-state/loss study in a related oblivious-DNS setting.

A defensible course-project contribution is narrower:

- a reproducible, local, four-protocol testbed;
- a connection-state-aware comparison rather than only one-shot queries;
- a controlled comparison of random and bursty loss;
- transparent reporting of client timeout/retry settings and packet-level evidence;
- a reproducible dataset and analysis scripts.

This is an **independent experimental extension and implementation exercise**, not a claim of publication-level novelty.

---

# 2. Critical methodological corrections

## 2.1 Cold queries and reused connections are different experiments

A fresh process for every query is not representative of a resolver that keeps connections alive. It measures a combination of:

- process and client setup;
- transport connection establishment;
- TLS or QUIC handshake;
- DNS request/response time;
- client-side timeout and retry behaviour.

For a cold connection, the handshake cost is part of the user-visible transaction and should be included. For a reused connection, the first query establishes the connection, while subsequent queries use the existing connection. These must be reported separately.

**Required connection-state labels:**

| Label | Definition | Interpretation |
|---|---|---|
| `cold` | New client process and new transport connection for one query | Includes setup and query |
| `reused_first` | First query on a newly opened persistent connection | Includes setup and query |
| `reused_steady` | Later query on that same connection | Measures transaction over an established connection |
| `resumed` | New connection using a previously issued session ticket | Only report if resumption is proven |
| `early_data_accepted` | Server actually accepted application data in QUIC 0-RTT | Only report when directly observed |

Do not infer connection reuse from a command-line flag alone. Confirm it in packet captures: one handshake followed by multiple transactions on the same connection. For DoT and DoH, look for one TCP/TLS connection; for DoQ, one QUIC connection ID/handshake with multiple DNS streams.

## 2.2 Do not assume exact handshake RTT costs

It is tempting to state that UDP costs one RTT, DoQ two, and DoT/DoH three. Those are simplified expectations, not guaranteed measurements. Actual timing depends on:

- TLS version and handshake mode;
- QUIC version and address validation/Retry;
- whether a connection is reused or resumed;
- DNS client and proxy implementation;
- server configuration;
- scheduling, buffering and retransmission;
- whether the client timer includes connection setup.

Use protocol specifications to explain expected behaviour, but use the packet capture and client measurements to establish what happened in this particular implementation.

## 2.3 Client implementations are a confounding variable

`kdig`, the DNS proxy, the TLS library and the QUIC implementation all affect measured results. This project does not isolate abstract protocol properties from implementation effects.

Record:

- exact `kdig` version and build features;
- DNS proxy version and command-line/configuration;
- OS and kernel version;
- TLS/QUIC library versions where available;
- CPU and memory allocation for the VM/WSL environment;
- all timeout/retry settings;
- whether the connection was cold, reused or resumed.

In the report, describe findings as results for the tested **protocol implementations and configuration**, not universal rankings of the protocols.

## 2.4 Packet-capture validation is mandatory

Do not assume that the time printed by `kdig` excludes or includes the handshake. Establish that experimentally.

For a small calibration run:

1. Capture traffic at the client-facing virtual interface.
2. Run one cold query.
3. Run several queries in one invocation with the same connection configuration and `+keepopen`.
4. Inspect when the TCP/QUIC handshake occurs and when application data begins.
5. Compare `kdig`'s per-query reported time with packet timestamps.
6. Document the interpretation and any discrepancy.

If a reliable per-query timestamp cannot be extracted from `kdig`, do not use whole-process wall-clock time as a substitute. Use a supported client-side per-query timer or report packet-derived timing with its limitations. Do not silently mix timing sources.

## 2.5 Remove the synthetic combined page-load metric

The old idea of calculating `T_DNS + T_HTTP3` is removed.

It is invalid because the DNS and HTTP/3 measurements were separate processes, did not share a real browser/client connection, may use different timer definitions, and may combine medians from different trial populations. It is not a real page-load measurement.

A real page-load experiment would require an integrated client/browser workflow that resolves the hostname using the selected DNS transport and then performs the HTTP/3 request under the same controlled trial. That is out of scope for the required version.

## 2.6 HTTP/3 0-RTT is a separate optional experiment

If implemented, use an in-process aioquic client and time the request with a monotonic high-resolution clock. Do not time a new Python process for every request.

The aioquic example server's in-memory `SessionTicketStore.pop()` removes a ticket when fetched. Therefore, a single ticket should not be reused for dozens of resumed trials. For each resumed trial:

1. Establish a fresh connection.
2. Obtain a new session ticket.
3. Close the connection.
4. Attempt one resumed connection using that ticket.
5. Record whether early data was actually accepted.
6. Discard that ticket and repeat.

Pin the aioquic version and inspect the exact version's source/API. The current example source is linked in the references. Do not assume a command-line `--zero-rtt` option proves acceptance.

Use only idempotent, read-only `GET` requests in the 0-RTT test. QUIC 0-RTT data can be replayed.

---

# 3. Literature review and honest positioning

Read at least the following before writing the introduction.

## 3.1 Main 2024 paper

**Jayasree Sengupta, Mike Kosek, Justus Fries, Simone Ferlin-Reiter, and Vaibhav Bajpai.** “On Cross-Layer Interactions of QUIC, Encrypted DNS and HTTP/3: Design, Evaluation, and Dataset.” *IEEE Transactions on Network and Service Management*, 21(3), 2992–3007, 2024. DOI: [10.1109/TNSM.2024.3383787](https://doi.org/10.1109/TNSM.2024.3383787).

The paper evaluates coalescing DNS resolution over DoQ with HTTP/3 content delivery, including HTTP/3 0-RTT. Its key architectural idea is cross-layer connection reuse/coalescing. This project does **not** reproduce that mechanism. The paper's author list and DOI have been checked against the publisher/author-hosted copy.

- [Author-hosted paper PDF](https://vaibhavbajpai.com/documents/papers/proceedings/quic-tnsm-2024.pdf)
- [IEEE Xplore record](https://ieeexplore.ieee.org/document/10486930)
- [CISPA publication page](https://cispa.de/en/research/publications/79089-on-cross-layer-interactions-of-quic-encrypted-dns-and-http-3-design-evaluation-and-dataset)

## 3.2 Prior DoQ measurement study (2022)

**Mike Kosek, Luca Schumann, Robin Marx, Trinh Viet Doan, and Vaibhav Bajpai.** “DNS Privacy with Speed?: Evaluating DNS over QUIC and Its Impact on Web Performance.” *Proceedings of the 22nd ACM Internet Measurement Conference (IMC ’22)*, 2022, pp. 44–50. DOI: [10.1145/3517745.3561445](https://doi.org/10.1145/3517745.3561445).

This work already compares DoQ with DoT, DoH and DoUDP in the context of web performance. It also discusses connection reuse and implementation effects. This is why a generic “DoQ is faster” or “encrypted DNS adds latency” result is not novel by itself.

## 3.3 DoQ standard

**RFC 9250 — DNS over Dedicated QUIC Connections.**  
[https://www.rfc-editor.org/rfc/rfc9250.html](https://www.rfc-editor.org/rfc/rfc9250.html)

Important points for this project:

- DoQ is designed to support long-lived QUIC connections and multiple DNS transactions.
- The RFC recommends connection reuse to amortize setup cost.
- DoQ may use session resumption and 0-RTT if supported.
- Only replayable DNS transactions may be sent as 0-RTT; ordinary QUERY transactions are classified as replayable by the RFC.
- Clients are advised to use resumption tickets only once.
- 0-RTT has privacy and replay considerations.

Read Sections 3.2, 4.5, 5.5 and 7.

## 3.4 2025 packet-loss-related work

**Darius Saif and Ashraf Matrawy.** “A Datagram Extension to DNS over QUIC: Proven Resource Conservation in the Internet of Things.” arXiv:2504.09200, 2025. [https://arxiv.org/abs/2504.09200](https://arxiv.org/abs/2504.09200).

The paper uses NetEm to introduce delay and random packet loss and reports a 100-query experiment. Its focus is a proposed datagram-based DoQ delivery mode versus stream-based DoQ, not the exact four-protocol experiment proposed here. It nevertheless means NetEm-based DoQ loss testing is not itself a novel idea.

## 3.5 Very recent related work (December 2026)

**“Revisiting the Performance of Privacy-Preserving DNS Resolution: An Evaluation of ODoQ.”** arXiv:2612.01665, submitted 1 December 2026. [https://arxiv.org/abs/2612.01665](https://arxiv.org/abs/2612.01665).

As of this plan's date (5 December 2026), this is a very recent preprint, not a peer-reviewed journal/conference publication. It reports a large controlled evaluation involving emulated delay/loss, cold connections, reused connections and 0-RTT resumption in an oblivious-DNS setting. It is especially relevant to the connection-state/loss design. Read it and cite it accurately; do not claim this project is the first to study the interaction of connection state and loss.

## 3.6 Literature-review conclusion

The project is worthwhile as a course implementation and measurement exercise, but **novelty is not established**. Before submission, search ACM Digital Library, IEEE Xplore, Google Scholar and arXiv for newer work on DoQ, DoH/3, session resumption, connection reuse, burst loss and NetEm.

In the report, include a comparison table:

| Work | Main focus | Relation to this project |
|---|---|---|
| Kosek et al., IMC 2022 | DoQ performance and web impact | Establishes that protocol comparison and web-performance implications are already studied |
| Sengupta et al., IEEE TNSM 2024 | DoQ + HTTP/3 cross-layer connection coalescing and 0-RTT | Main reference architecture; not fully reproduced here |
| Saif & Matrawy, 2025 preprint | DoQ stream/datagram modes, NetEm delay and loss | Shows that NetEm loss experiments on DoQ already exist |
| ODoQ preprint, Dec. 2026 | Large-scale controlled measurements with connection states and loss | Very recent adjacent work; narrows novelty claims further |
| This course project | Local four-protocol testbed, cold vs reused connections, random vs bursty loss, packet-level validation | Reproducible implementation and scoped comparative exercise |

---

# 4. Project scope and priorities

## 4.1 Must complete

- Ubuntu environment with network namespaces and `tc netem`, or a VirtualBox fallback.
- Local DNS backend and one proxy exposing DoUDP, DoT, DoH and DoQ.
- Certificate validation for encrypted protocols.
- Successful protocol smoke tests.
- Cold-query benchmark.
- Reused-connection benchmark for DoT, DoH and DoQ, **only if packet captures verify reuse**.
- At least 500 DNS transactions per primary experimental cell, with independent connection-level replication.
- Random and bursty loss conditions.
- Explicit client timeout/retry configuration.
- Packet captures and a reproducible CSV dataset.
- Analysis with median, p95, success/failure rate and bootstrap confidence intervals.
- Report and presentation.

## 4.2 Optional / stretch goals

- Session resumption for DoT/DoH/DoQ, only if the chosen client and server demonstrably support it.
- DoQ 0-RTT with a one-use ticket per trial.
- HTTP/3 0-RTT in a separate in-process aioquic experiment.
- Cross-traffic using iperf3.
- A small integrated browser/page-load experiment.

Do not sacrifice the required benchmark to get an optional feature working.

---

# 5. Environment and software

## 5.1 VirtualBox VM environment

Use Windows 11 hosting an **Ubuntu 26.04.1** VirtualBox VM (6,144 MB RAM, 4 vCPUs, 50 GB VDI, Adapter 1 NAT with SSH port forwarding `127.0.0.1:2222 -> guest:22`). Test network namespace, veth, and NetEm support immediately via `scripts/validate_netem_gate.sh`.

Official references:

- [VirtualBox downloads](https://www.virtualbox.org/wiki/Downloads)
- [Ubuntu documentation](https://help.ubuntu.com/)

Inside Ubuntu 26.04.1:

```bash
sudo apt update
sudo apt upgrade -y
cat /etc/os-release
uname -a
ip -V
tc -V
```

## 5.2 Install base packages

```bash
sudo apt install -y \
  build-essential git curl wget unzip ca-certificates openssl \
  iproute2 iputils-ping net-tools tcpdump tshark \
  dnsmasq-base knot-dnsutils iperf3 jq procps psmisc \
  python3 python3-pip python3-venv python3-dev
```

Check that required tools exist:

```bash
ip netns
tc qdisc show
tcpdump --version
tshark --version
kdig -V
kdig -h
```

Do not assume the Ubuntu repository's `kdig` supports all transports. Check the build output and help text for TLS, HTTPS and QUIC support. If DoQ is missing, install a Knot DNS build that enables it. Do not proceed to the full benchmark until all four protocol smoke tests work.

## 5.3 DNS proxy

Use AdGuard DNS Proxy (the `dnsproxy` project) as the common front end if the selected release supports all four listeners in the required configuration.

- [Official dnsproxy repository and releases](https://github.com/AdguardTeam/dnsproxy)
- [Release downloads](https://github.com/AdguardTeam/dnsproxy/releases)

Download a release appropriate for the Linux VM architecture. Record the exact release version and verify its actual command-line options with:

```bash
dnsproxy --help
dnsproxy --version
```

**Important:** Do not copy flags from an old tutorial without checking the installed release. Listener flags and configuration formats can change. Save the exact working command/configuration in the project folder and include it in the appendix.

## 5.4 Wireshark

Install Wireshark on Windows for graphical inspection:

- [Wireshark downloads](https://www.wireshark.org/download.html)
- [Wireshark User's Guide](https://www.wireshark.org/docs/wsug_html_chunked/)

Capture in the Ubuntu 26.04.1 VM with `tcpdump`, copy `.pcap`/`.pcapng` files to Windows (via `scp` or shared folder), and open them in Windows Wireshark.

## 5.5 Python environment for analysis and optional aioquic

```bash
mkdir -p ~/cn-encrypted-dns
cd ~/cn-encrypted-dns

python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install pandas numpy matplotlib scipy
```

Optional HTTP/3 component:

```bash
python -m pip install aioquic
python -c "import aioquic; print(aioquic.__version__)"
```

Record versions:

```bash
python --version
pip freeze > environment-pip-freeze.txt
dpkg-query -W > environment-packages.txt
```

Pin versions in the final environment notes. Do not rely on “latest” versions for a reproducible experiment.

---

# 6. Project directory structure

```text
cn-encrypted-dns/
├── README.md
├── environment/
│   ├── environment-packages.txt
│   ├── environment-pip-freeze.txt
│   ├── versions.txt
│   └── setup-notes.md
├── certs/
│   ├── ca.key
│   ├── ca.crt
│   ├── resolver.key
│   └── resolver.crt
├── configs/
│   ├── dnsproxy.yaml
│   ├── dnsmasq.conf
│   └── netem-profiles.md
├── scripts/
│   ├── create_topology.sh
│   ├── destroy_topology.sh
│   ├── set_netem.sh
│   ├── clear_netem.sh
│   ├── smoke_test.sh
│   ├── run_dns_bench.py
│   └── analyze_results.py
├── captures/
│   ├── smoke/
│   ├── cold/
│   ├── reused/
│   └── loss/
├── results/
│   ├── raw/
│   ├── processed/
│   └── figures/
├── logs/
├── report/
└── presentation/
```

Add a `.gitignore`:

```gitignore
.venv/
__pycache__/
*.pyc
certs/*.key
captures/**/*.pcap
captures/**/*.pcapng
results/raw/*
logs/*
```

Do not publish private keys. Keep raw captures and data backed up separately; they may be large.

---

# 7. Build the controlled network

## 7.1 Topology

Create two Linux network namespaces connected by a virtual Ethernet pair.

```text
Client namespace                         Server namespace
cn-client                                cn-server
10.10.0.1/24                             10.10.0.2/24
   |                                          |
veth-client  <--------------------------> veth-server
             controlled link
       delay / random loss / burst loss

Client tools -> DNS proxy -> local DNS backend
```

The client namespace runs `kdig` and packet capture. The server namespace runs the DNS proxy and backend.

## 7.2 Create namespaces and interfaces

Create `scripts/create_topology.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail

sudo ip netns add cn-client 2>/dev/null || true
sudo ip netns add cn-server 2>/dev/null || true

sudo ip link add veth-client type veth peer name veth-server 2>/dev/null || true

sudo ip link set veth-client netns cn-client
sudo ip link set veth-server netns cn-server

sudo ip -n cn-client addr add 10.10.0.1/24 dev veth-client 2>/dev/null || true
sudo ip -n cn-server addr add 10.10.0.2/24 dev veth-server 2>/dev/null || true

sudo ip -n cn-client link set lo up
sudo ip -n cn-server link set lo up
sudo ip -n cn-client link set veth-client up
sudo ip -n cn-server link set veth-server up

sudo ip netns exec cn-client ping -c 3 10.10.0.2
```

Run:

```bash
chmod +x scripts/create_topology.sh
./scripts/create_topology.sh
```

If the `veth` pair already exists in an inconsistent state, delete the namespaces and recreate them rather than layering duplicate interfaces.

## 7.3 Destroy topology

Create `scripts/destroy_topology.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail
sudo ip netns del cn-client 2>/dev/null || true
sudo ip netns del cn-server 2>/dev/null || true
```

## 7.4 Baseline check

```bash
sudo ip netns exec cn-client ping -c 20 10.10.0.2
sudo ip netns exec cn-server ping -c 20 10.10.0.1
```

Save baseline RTT output. The virtual link's baseline RTT should be small, but do not assume it is zero.

---

# 8. Configure delay and packet loss correctly

## 8.1 Apply delay in both directions

`tc netem` acts on egress. To create symmetric one-way delay, configure both veth interfaces.

Example: add 10 ms egress delay in each direction, giving approximately 20 ms additional RTT.

```bash
sudo ip netns exec cn-client tc qdisc replace dev veth-client root netem delay 10ms
sudo ip netns exec cn-server tc qdisc replace dev veth-server root netem delay 10ms
```

Verify:

```bash
sudo ip netns exec cn-client ping -c 20 10.10.0.2
sudo ip netns exec cn-client tc -s qdisc show dev veth-client
sudo ip netns exec cn-server tc -s qdisc show dev veth-server
```

For a higher-delay condition, use 40 ms one-way on each side (approximately 80 ms additional RTT). Record measured ping RTT, not only configured delay.

## 8.2 Random loss profiles

Use a small set of profiles that can be completed in the time available:

| Profile | Configured random loss per egress direction |
|---|---:|
| `L0` | 0% |
| `L1` | 1% |
| `L3` | 3% |

Example for 1% random loss in both directions:

```bash
sudo ip netns exec cn-client tc qdisc replace dev veth-client root netem delay 10ms loss 1%
sudo ip netns exec cn-server tc qdisc replace dev veth-server root netem delay 10ms loss 1%
```

This is a per-direction configured probability, not a guarantee that exactly 1% of end-to-end transactions fail. A DNS transaction uses multiple packets, and transport protocols retransmit or recover from loss. Report configured qdisc loss and observed qdisc counters separately.

## 8.3 Bursty loss

Random independent loss and bursty loss are not equivalent. Add one bursty profile using NetEm's Gilbert-Elliott (`gemodel`) loss model.

Read the syntax and parameter definitions before selecting values:

- [Linux `tc-netem` manual](https://man7.org/linux/man-pages/man8/tc-netem.8.html)

The `gemodel` parameters describe transition probabilities and loss probabilities in good/bad states. Choose parameters that produce an average loss rate close to the random-loss comparison condition, then validate the actual qdisc drop counters over a sufficiently long run.

**Do not claim the bursty profile has the same loss rate as random 1% merely because the command looks similar.** Record the configured parameters and observed qdisc drops. If you cannot calibrate it reliably, label it “bursty-loss profile” and do not claim an exact rate match.

Apply the same profile on both directions if the experiment is intended to be symmetric.

## 8.4 Clear impairment

```bash
sudo ip netns exec cn-client tc qdisc del dev veth-client root 2>/dev/null || true
sudo ip netns exec cn-server tc qdisc del dev veth-server root 2>/dev/null || true
```

Create `scripts/clear_netem.sh` with these commands.

## 8.5 NetEm and VM kernel validation gate

Before the benchmark, confirm all of the following inside the Ubuntu 26.04.1 VM:

- namespaces can communicate;
- delay appears in ping RTT;
- random loss increases qdisc drop counters;
- bursty loss can be applied without errors;
- qdisc settings can be cleared;
- packet capture sees both directions.

If `sch_netem` or any kernel feature is missing in the current guest kernel, install `linux-modules-extra-$(uname -r)` or switch to an LTS kernel before continuing.

---

# 9. Configure the local DNS backend and proxy

## 9.1 DNS backend

Use dnsmasq to provide predictable local answers. Bind it to the server namespace address and a nonstandard backend port, such as UDP 5353.

Example configuration (`configs/dnsmasq.conf`):

```ini
port=5353
listen-address=10.10.0.2
bind-interfaces
no-resolv
no-hosts
address=/lab.test/10.10.0.2
log-queries
log-facility=-
```

Start it inside the server namespace:

```bash
sudo ip netns exec cn-server dnsmasq \
  --no-daemon \
  --conf-file="$HOME/cn-encrypted-dns/configs/dnsmasq.conf"
```

If the installed dnsmasq build does not accept the chosen options, inspect `dnsmasq --help` and adjust. Verify the backend directly before adding the proxy.

## 9.2 Certificate authority and server certificate

Create a local CA and a server certificate whose Subject Alternative Names cover the resolver hostname used by the client.

From the project directory:

```bash
mkdir -p certs
cd certs

openssl genrsa -out ca.key 3072
openssl req -x509 -new -nodes -key ca.key -sha256 -days 3650 \
  -out ca.crt -subj "/CN=CN Research Local CA"

openssl genrsa -out resolver.key 2048
openssl req -new -key resolver.key -out resolver.csr \
  -subj "/CN=resolver.lab.test"

cat > resolver.ext <<'EOF'
subjectAltName=DNS:resolver.lab.test,DNS:www.lab.test,IP:10.10.0.2
extendedKeyUsage=serverAuth
keyUsage=digitalSignature,keyEncipherment
EOF

openssl x509 -req -in resolver.csr -CA ca.crt -CAkey ca.key \
  -CAcreateserial -out resolver.crt -days 825 -sha256 \
  -extfile resolver.ext
```

Trust the CA inside the client environment:

```bash
sudo cp ca.crt /usr/local/share/ca-certificates/cn-research-ca.crt
sudo update-ca-certificates
```

Add a hostname mapping in the relevant namespace/client resolver setup, or use the IP address together with an explicit TLS hostname option. Do not disable certificate verification just to make a test pass.

## 9.3 Configure the DNS proxy

Use the same proxy instance and backend for all protocols. Configure listeners for:

- DoUDP: UDP port 53 (or another documented test port);
- DoT: TCP port 853;
- DoH: TCP port 8443;
- DoQ: UDP port 853.

The proxy forwards all queries to the same dnsmasq backend at `10.10.0.2:5353`.

The exact command/configuration depends on the selected dnsproxy release. Check `dnsproxy --help` and its official README. The configuration must explicitly set:

- listener addresses and ports;
- TLS certificate and key;
- DoH path if required;
- upstream DNS address;
- logging level;
- any protocol-specific options.

Save the exact working configuration as `configs/dnsproxy.yaml` (or the actual format used by the selected release). Do not leave the final report with a generic placeholder command.

**Common mistake:** DoH may use a different HTTP version than expected. Verify the negotiated HTTP version from logs or packet analysis and state it. Do not label an HTTP/1.1 DoH test as HTTP/2 DoH.

## 9.4 Protocol smoke tests

Before benchmarking, prove that all protocols resolve the same local name and return the same address.

First check the installed `kdig` build:

```bash
kdig -V
kdig -h
```

Then use the syntax supported by that build. Typical forms resemble:

```bash
# Conventional DNS over UDP
kdig @10.10.0.2 -p 53 www.lab.test A

# DoT
kdig @10.10.0.2 -p 853 +tls +tls-ca=certs/ca.crt \
  +tls-hostname=resolver.lab.test www.lab.test A

# DoH
kdig @10.10.0.2 -p 8443 +https +tls-ca=certs/ca.crt \
  +tls-hostname=resolver.lab.test www.lab.test A

# DoQ
kdig @10.10.0.2 -p 853 +quic +tls-ca=certs/ca.crt \
  +tls-hostname=resolver.lab.test www.lab.test A
```

These are **templates**, not a guarantee that every packaged kdig build uses exactly the same option syntax. Confirm each option using the installed `kdig -h`/man page.

A smoke test passes only when:

- the command succeeds;
- the expected answer is returned;
- certificate verification succeeds for encrypted transports;
- packet capture shows the expected transport;
- the server/proxy logs show the request.

Do not begin the large experiment until all four work reliably.

---

# 10. Benchmark design

## 10.1 Core matrix

A realistic main matrix:

| Dimension | Values |
|---|---|
| Protocol | DoUDP, DoT, DoH, DoQ |
| Connection state | Cold; reused (encrypted transports only) |
| Network profile | No loss; random 1%; random 3%; bursty profile |
| Added RTT | Choose one fixed main condition, preferably about 40 ms RTT; add a second RTT only if time allows |
| DNS transaction count | Target 500 per protocol/state/profile cell |
| Reuse grouping | 10 queries per persistent connection, across 50 independently established connections |

This yields a target of 4 × 2 × 4 × 500 = 16,000 transactions if the same count is used for the cold and reused conditions. For DoUDP, “reused” is not applicable; mark it `not_applicable` rather than pretending it reuses a transport connection. The actual mandatory matrix is therefore:

- DoUDP: 1 connection-state condition × 4 loss profiles × 500 transactions = 2,000;
- DoT/DoH/DoQ: 2 connection-state conditions × 4 loss profiles × 500 transactions = 12,000;
- total target = 14,000 DNS transactions.

If runtime is too high, reduce the number of loss profiles before reducing sample size to 30. Preserve at least 500 transactions in the primary cells. If time allows, increase to 1,000 for the most important comparison.

## 10.2 Independent replication and clustering

For cold queries, each transaction should establish its own new connection. This creates independent connection-level trials, subject to environmental drift.

For reused connections, 500 queries over only one or two long-lived connections are not 500 independent observations. Use, for example:

- 50 independent connections;
- 10 queries per connection;
- first query recorded as `reused_first`;
- remaining queries recorded as `reused_steady`.

For confidence intervals, resample **connections**, not individual query rows, in the reused condition. This avoids pretending that correlated queries on one connection are independent.

## 10.3 Primary fixed delay

Use one primary delay condition (for example, 20 ms one-way each direction, about 40 ms added RTT) for the main loss matrix. Verify measured RTT with ping.

A second delay condition (for example, 40 ms one-way each direction) is optional. A complete protocol × connection × loss × delay matrix may exceed the available time.

## 10.4 Timeouts and retries

A key threat to validity is that observed failures and tail latency can be dominated by the client timeout/retry policy rather than protocol behaviour.

For every run:

- explicitly set the DNS client's application timeout;
- explicitly set retry count;
- disable retries for the primary single-attempt benchmark if the client supports it;
- run a smaller sensitivity sweep with at least two timeout values;
- record timeouts as failures rather than deleting them;
- preserve the exact client command/configuration.

For kdig, inspect the installed version's help/man page for `+timeout` and `+retry` syntax. Do not assume a default. A template is:

```bash
kdig +timeout=2 +retry=0 ...
```

Verify that the installed version interprets these values as intended. If the option names or semantics differ, document the actual equivalent.

**Do not force TCP RTO or QUIC PTO to an arbitrary common value.** Those are transport recovery mechanisms and differ by implementation. Instead, hold the client application deadline constant, record native retransmission/PTO evidence where available, and perform a client-timeout sensitivity test. State that transport recovery timers remain implementation-specific.

## 10.5 Randomized/interleaved run order

Do not run all DoUDP trials first, all DoT trials second, and all DoQ trials last. That confounds protocol with time-dependent drift.

Use short blocks. Within each block:

1. Set one impairment profile.
2. Randomize protocol order.
3. Run a balanced set of connection-state trials.
4. Record the block ID and actual RTT.
5. Rotate the order in the next block.
6. Move to the next impairment profile in a randomized order.

If qdisc reconfiguration is slow, randomize protocol and connection-state order within each impairment block, then rotate impairment-block order across repetitions. Record timestamps and qdisc counters for every block.

## 10.6 Cache and query-name control

Use unique query names under `lab.test` (for example, `q000001.lab.test`, `q000002.lab.test`). Confirm that dnsmasq returns the same configured address for all names. Avoid accidentally measuring a recursive cache hit for some protocols and a cache miss for others.

Use the same query type, response content and backend for every protocol. Preserve query IDs and names in the raw output where possible.

---

# 11. Measuring latency correctly

## 11.1 Separate timing definitions

Keep these fields distinct:

1. **Client-reported per-query duration:** the duration reported by the DNS client for an individual DNS transaction.
2. **Packet-derived transaction duration:** the timestamp difference between the relevant request and response packets, when those can be identified reliably.
3. **Connection setup duration:** time from the first connection-establishment packet to handshake completion / first application data, when observable.
4. **Whole-process duration:** diagnostic only; do not use as the primary latency metric because process startup and shutdown contaminate it.

Do not merge these columns or call them all “latency.”

## 11.2 Calibration experiment

Before the full benchmark:

- run 20 cold queries per protocol;
- run one reused connection with at least 10 queries for each encrypted protocol;
- capture the traffic;
- compare client-reported per-query time with packet timestamps;
- count handshakes/connections;
- verify that subsequent queries actually reuse the same connection.

If `kdig +keepopen` does not keep the connection open across multiple names in one invocation, or if the pcap shows a new connection for each query, the reused experiment is not implemented. Fix it or explicitly drop that condition. Do not present a cold-connection benchmark as a reuse benchmark.

The kdig manual documents `+keepopen` for TCP, TLS, HTTPS and QUIC operations within a single kdig invocation. Confirm this against your installed version.

## 11.3 Packet capture

Capture on the client-side veth:

```bash
sudo ip netns exec cn-client tcpdump \
  -i veth-client -nn -s 0 \
  -w captures/smoke/doq-smoke.pcap
```

Use separate files for each protocol/condition. Avoid one enormous capture for the entire project.

Useful Wireshark display filters:

```text
dns
udp.port == 53
tcp.port == 853
tcp.port == 8443
udp.port == 853
quic
tls
tcp.analysis.retransmission
tcp.analysis.fast_retransmission
```

For encrypted DNS, the DNS payload itself should not be visible as plaintext on the client-facing link. You can still inspect IP/UDP/TCP headers, packet sizes, timing, connection setup, retransmissions and QUIC metadata. Do not claim that packet captures reveal encrypted query names unless you have a valid decryption setup and key material for that specific protocol.

## 11.4 Validate packet counts and loss

For every impairment block, save:

```bash
sudo ip netns exec cn-client tc -s qdisc show dev veth-client
sudo ip netns exec cn-server tc -s qdisc show dev veth-server
```

Record qdisc packet/drop counters before and after each block. The qdisc drop count is not identical to the number of DNS queries affected; a DNS transaction can use multiple packets and transport recovery can hide packet loss from the application.

---

# 12. Connection reuse with kdig

The Knot `kdig` manual documents `+keepopen` for TCP, TLS, HTTPS and QUIC operations, with the connection kept open for following queries with the same connection configuration **within a single kdig invocation**.

Official reference: [kdig manual](https://www.knot-dns.cz/docs/latest/html/man_kdig.html).

Use multiple query names in one invocation and `+keepopen`, after confirming your build's syntax. For example, the shape may resemble:

```bash
kdig @10.10.0.2 -p 853 +quic +keepopen \
  +tls-ca=certs/ca.crt +tls-hostname=resolver.lab.test \
  q000001.lab.test A q000002.lab.test A q000003.lab.test A
```

The exact syntax for multiple questions may vary by version. Confirm with `kdig -h` and a small pcap.

For each encrypted protocol:

- one process/invocation opens a connection;
- the first query is `reused_first`;
- subsequent queries are `reused_steady`;
- packet capture must confirm only one connection handshake.

If the tool cannot produce a reliable per-query latency for multiple names, use a different client with explicit per-query timers or narrow the reuse claim. Do not estimate per-query latency by dividing whole-process time by number of queries.

For DoUDP, use repeated queries in one process if useful for process-startup consistency, but classify each DNS exchange as connectionless. It has no persistent transport connection.

---

# 13. Session resumption and 0-RTT: optional advanced work

## 13.1 DoQ

RFC 9250 permits session resumption and 0-RTT when supported, subject to replay restrictions. A normal DNS QUERY is considered replayable by the RFC, but 0-RTT still has security/privacy implications.

Only include DoQ resumption if the chosen client and server expose and support it, and if you can verify:

- a session ticket was issued;
- a later connection offered early data;
- the server accepted or rejected early data;
- the DNS transaction was actually sent/processed in early data;
- a new one-use ticket was used for every resumed trial.

Do not reuse a ticket if the implementation or RFC guidance expects one-use tickets. Do not infer acceptance from a command-line flag.

## 13.2 DoT and DoH

TLS session resumption and TLS early data are not the same thing. A resumed TLS 1.3 connection may still require a handshake before application data, depending on implementation and protocol support. Do not label a resumed DoT/DoH connection “0-RTT” unless early application data is actually sent and accepted.

If the selected client/proxy cannot expose session-resumption state, leave this out of the required matrix and report it as a limitation.

## 13.3 HTTP/3 0-RTT demonstration

This is separate from the DNS benchmark. If time permits:

- use aioquic with a small local HTTP/3 server;
- implement an in-process client using `asyncio`;
- use `time.perf_counter_ns()` around the request;
- record fresh connection versus resumed connection;
- record `early_data_accepted` from the TLS state after the handshake;
- use one new ticket per resumed trial;
- use only a read-only GET endpoint;
- preserve qlog and TLS key-log output if available.

The upstream example server uses an in-memory ticket store whose `pop()` method removes a ticket. Inspect the exact source version you install: [aioquic HTTP/3 server example](https://github.com/aiortc/aioquic/blob/main/examples/http3_server.py).

Pin the aioquic version or commit. Do not build the final report around unverified assumptions about current `main`.

---

# 14. Automation and raw-data schema

## 14.1 Required raw CSV columns

Use one row per DNS transaction:

```text
run_id
block_id
timestamp_utc
protocol
connection_state
connection_id
query_id
query_name
qtype
loss_profile
netem_parameters
configured_delay_each_direction_ms
measured_baseline_rtt_ms
client_timeout_ms
client_retry_count
client_reported_latency_ms
pcap_transaction_latency_ms
connection_setup_ms
success
rcode
resolved_address
error_type
qdisc_drops_client
qdisc_drops_server
client_version
proxy_version
notes
```

Use blank/NA where a field cannot be measured. Never fill missing values with zero.

## 14.2 Preserve failures

Every attempted query must create a row, including:

- timeout;
- connection refused;
- TLS validation failure;
- QUIC handshake failure;
- malformed response;
- unexpected RCODE;
- client process error.

Do not delete failures when calculating success rate. For latency summaries, state whether the metric is conditional on successful responses and report failure rate alongside it.

## 14.3 Benchmark script responsibilities

Your `run_dns_bench.py` should:

1. Load a fixed experiment matrix.
2. Generate unique query names.
3. Randomize protocol order within each block.
4. Run the exact client command for each condition.
5. capture stdout, stderr, exit status and wall time;
6. parse per-query latency and status if available;
7. append one raw CSV row per attempted query;
8. save a manifest containing versions and exact commands;
9. never discard failures;
10. save a random seed so the order can be reproduced.

Do not use Python's whole-process `subprocess` duration as the primary query latency. It can be retained as a diagnostic column only.

## 14.4 Reproducibility manifest

For every run, save:

- date/time and timezone;
- OS/kernel;
- CPU/RAM allocation;
- versions of all software;
- proxy config hash or copy;
- certificate fingerprint;
- exact kdig command;
- qdisc settings;
- measured baseline RTT;
- timeout/retry policy;
- random seed and trial order;
- capture filename.

---

# 15. Statistical analysis

## 15.1 Report at minimum

For each protocol, connection state and loss condition:

- number attempted;
- number successful;
- success rate;
- median latency;
- p95 latency;
- interquartile range (IQR);
- mean and standard deviation as supplementary statistics;
- timeout/error breakdown.

Use median and p95 as primary latency summaries. With 500 observations, p95 is more stable than with 30, but confidence intervals are still useful.

## 15.2 Confidence intervals

Use bootstrap confidence intervals for median and p95. For cold queries, resample trial rows if each row is an independent new connection. For reused connections, resample **connection IDs as clusters**, keeping all queries from a selected connection together.

Use at least 2,000 bootstrap resamples for the final report if computationally reasonable. State the method and random seed.

## 15.3 Avoid misleading success-rate claims

The primary benchmark should use a fixed application timeout and a documented retry count. If retries are disabled, report the first-attempt failure rate. If retries are enabled in a secondary robustness run, report the retry policy and final success rate separately.

Do not say “the protocol is reliable because success was 100%” without noting the retry policy, timeout, sample count and loss profile.

## 15.4 Timer sensitivity analysis

Repeat a smaller subset of the matrix with at least two application timeout values (for example, 0.5 s and 2 s, if supported). This helps reveal whether the tail/failure results are dominated by the client's deadline.

Keep the transport's native TCP RTO and QUIC PTO implementation-specific. Do not pretend they are equal simply because the application timeout is equal.

## 15.5 Figures

Create:

1. Median latency by protocol and connection state, no-loss condition.
2. p95 latency by protocol and connection state, no-loss condition.
3. Median and p95 latency across random-loss profiles.
4. Random versus bursty loss comparison.
5. Success/failure rate by protocol and condition.
6. `reused_first` versus `reused_steady` latency.
7. Optional: HTTP/3 fresh versus resumed 0-RTT request duration, with acceptance rate.

Use error bars or shaded bands for confidence intervals. Label the number of transactions and independent connections. Do not fabricate or smooth data to make trends look clearer.

## 15.6 Interpretation

Separate these explanations:

- handshake/setup overhead;
- steady-state query/response latency;
- application timeout and retry policy;
- TCP retransmission/recovery;
- QUIC loss detection and PTO;
- server/proxy processing;
- implementation-specific behaviour.

If the results contradict the expected protocol ranking, report that. It may reveal implementation effects or measurement limitations.

---

# 16. Quality checks and validity threats

Before calling the dataset final, verify:

- [ ] All four protocol smoke tests succeed.
- [ ] All encrypted protocols validate the certificate and hostname.
- [ ] All protocols use the same DNS backend and response.
- [ ] The negotiated DoH HTTP version is recorded.
- [ ] `+keepopen` is verified in the pcap, not merely assumed.
- [ ] Cold trials really use a new connection.
- [ ] Reused trials use one connection for multiple queries.
- [ ] DoUDP is not incorrectly labelled as connection-reused.
- [ ] Application timeout and retry count are explicit.
- [ ] Timeout sensitivity is tested on a subset.
- [ ] qdisc settings and counters are recorded per block.
- [ ] Random and bursty profiles are distinguished.
- [ ] Trial order is interleaved/randomized.
- [ ] At least 500 transactions are collected per primary cell.
- [ ] Reused-query confidence intervals resample by connection.
- [ ] Failures remain in the raw dataset.
- [ ] Client-reported timing is calibrated against pcap evidence.
- [ ] Whole-process wall time is not the primary latency metric.
- [ ] No synthetic DNS + HTTP/3 sum is reported as page-load time.
- [ ] Every claim about 0-RTT acceptance is supported by direct evidence.
- [ ] Software versions and exact configs are saved.

## 16.1 Main limitations to acknowledge

1. **Single local testbed:** results do not generalize automatically to public resolvers or real Internet paths.
2. **Implementation confounding:** client, proxy, TLS and QUIC stacks influence the result.
3. **Synthetic DNS backend:** local dnsmasq answers do not reproduce recursive resolution across the Internet.
4. **NetEm model:** emulated loss and delay simplify real wireless/mobile congestion and correlated path behaviour.
5. **Client timing:** timing depends on the selected tool and must be validated.
6. **DoH version:** HTTP/1.1, HTTP/2 and HTTP/3 DoH are not interchangeable.
7. **Connection reuse:** the number of queries per connection and connection lifetime influence results.
8. **No browser integration:** no end-to-end webpage-load claim is made.
9. **No full connection coalescing:** this project does not reproduce the 2024 paper's shared DoQ + HTTP/3 mechanism.
10. **Resumption support:** if a protocol/client/server combination does not expose resumption, it must not be represented as tested.

---

# 17. Two-week execution schedule

## Days 1–2: Environment and topology

- Configure the Ubuntu 26.04.1 VirtualBox VM and SSH access.
- Install packages and Wireshark.
- Create namespaces and veth pair.
- Verify ping, delay and loss.
- Create project directory and version manifest.

**Exit criterion:** namespaces communicate and NetEm works in both directions.

## Days 3–4: DNS backend, proxy and certificates

- Configure dnsmasq backend.
- Generate CA and server certificate.
- Configure the proxy with DoUDP, DoT, DoH and DoQ listeners.
- Run protocol smoke tests.
- Capture one pcap per protocol.

**Exit criterion:** all four protocols resolve the same local name with correct certificate validation.

## Days 5–6: Measurement calibration

- Test kdig timing output.
- Test cold connection behaviour.
- Test multiple queries in one invocation.
- Verify `+keepopen` in packet captures.
- Establish the per-query timing method.
- Set timeout and retry policy.
- Write the raw CSV schema and manifest.

**Exit criterion:** the project can distinguish cold, reused-first and reused-steady transactions without using whole-process time as query latency.

## Days 7–9: Main experiment

- Run no-loss baseline.
- Run random 1% and 3% profiles.
- Run calibrated bursty profile.
- Interleave protocol order.
- Collect at least 500 transactions per primary cell.
- Save captures and qdisc counters.

**Exit criterion:** complete raw dataset with failures preserved.

## Days 10–11: Analysis and optional work

- Calculate median, p95, IQR, success rate and bootstrap CIs.
- Generate figures.
- Inspect representative captures.
- If all required work is complete, attempt the optional HTTP/3 0-RTT demonstration.

## Days 12–13: Report and presentation

- Write methodology before interpreting results.
- Compare related work accurately.
- Add limitations and implementation details.
- Prepare presentation and demo captures.

## Day 14: Re-run and final validation

- Re-run any failed/missing cells.
- Verify scripts from a clean shell.
- Check figure labels and sample counts.
- Back up raw CSVs, configs and pcaps.
- Practice the demo.

**If only one week is available:** skip the second RTT, HTTP/3 0-RTT, cross-traffic and DoT/DoH/DoQ resumption. Keep cold vs reused, one delay, no-loss/random-loss/bursty-loss, 500 transactions per main cell, packet evidence and honest analysis.

---

# 18. Report structure

1. **Abstract** — objective, testbed, measured dimensions, actual key results.
2. **Introduction** — DNS privacy/performance motivation and research question.
3. **Background** — DoUDP, DoT, DoH, DoQ, TCP/TLS, QUIC, connection reuse, loss recovery.
4. **Related Work** — 2022 IMC paper, 2024 IEEE paper, 2025 DoQ NetEm preprint, December 2026 ODoQ preprint.
5. **Research Questions and Scope** — explicitly distinguish course implementation from full reproduction.
6. **Testbed and Implementation** — namespaces, veth, backend, proxy, certificates, versions.
7. **Experimental Methodology** — cold/reused definitions, loss models, delay, timeouts, retries, randomization, sample sizes.
8. **Results** — latency, p95, success rate, confidence intervals.
9. **Packet-Level Analysis** — handshake, reuse, retransmission and QUIC recovery observations.
10. **Discussion** — explain results and implementation effects.
11. **Limitations and Threats to Validity** — include every relevant limitation above.
12. **Conclusion and Future Work**.
13. **References and Appendices** — configs, commands, environment manifest, data dictionary.

Do not write the abstract or conclusion before you have real results.

---

# 19. Presentation plan (10–12 slides)

1. Title and motivation.
2. DNS transport background.
3. Related work and what is already known.
4. Research question and project scope.
5. Testbed architecture.
6. Connection-state experiment: cold vs reused.
7. Network impairment design: random vs bursty loss.
8. Methodology: sample size, timeouts, randomization, timing validation.
9. Results: median and p95 latency.
10. Results: reliability and packet-level evidence.
11. Limitations and what was not reproduced.
12. Conclusion and future work.

## Demo sequence

1. Show the local topology and working protocol smoke tests.
2. Show one cold DoQ/DoT/DoH capture with connection setup.
3. Show a reused-connection capture with multiple DNS transactions over one connection.
4. Show a loss-profile capture and the corresponding analysis graph.
5. Show the raw CSV and script that produced the figure.

Keep backup pcaps, screenshots and a short screen recording in case the live environment fails.

---

# 20. Final checklist

## Implementation

- [ ] Ubuntu environment works.
- [ ] Namespaces and veth topology work.
- [ ] NetEm delay and loss work.
- [ ] DNS backend works.
- [ ] DNS proxy exposes all four transports.
- [ ] Local CA and hostname verification work.
- [ ] All four smoke tests pass.
- [ ] Cold and reused conditions are distinguishable.
- [ ] `+keepopen` is verified by pcap.
- [ ] Captures and logs are saved.

## Experiment

- [ ] Same backend and DNS response for all protocols.
- [ ] Fixed and recorded query type.
- [ ] Timeout and retry count explicit.
- [ ] Random and bursty loss conditions recorded.
- [ ] Trial order randomized/interleaved.
- [ ] At least 500 transactions per primary cell.
- [ ] Independent connection count recorded.
- [ ] Failure rows preserved.
- [ ] Timing method validated against pcap.
- [ ] Reused-condition bootstrap is connection-clustered.

## Deliverables

- [ ] README with exact setup and run instructions.
- [ ] Version manifest and exact configs.
- [ ] Raw CSV data and data dictionary.
- [ ] Analysis script.
- [ ] Figures with confidence intervals and sample counts.
- [ ] Report with limitations.
- [ ] Presentation and backup demo material.

---

# 21. References and official documentation

## Research papers

1. Sengupta et al., 2024, *On Cross-Layer Interactions of QUIC, Encrypted DNS and HTTP/3: Design, Evaluation, and Dataset*. DOI: [10.1109/TNSM.2024.3383787](https://doi.org/10.1109/TNSM.2024.3383787).
2. Kosek et al., 2022, *DNS Privacy with Speed?: Evaluating DNS over QUIC and Its Impact on Web Performance*. DOI: [10.1145/3517745.3561445](https://doi.org/10.1145/3517745.3561445).
3. Saif & Matrawy, 2025, *A Datagram Extension to DNS over QUIC: Proven Resource Conservation in the Internet of Things*. [arXiv:2504.09200](https://arxiv.org/abs/2504.09200).
4. *Revisiting the Performance of Privacy-Preserving DNS Resolution: An Evaluation of ODoQ*, December 2026 preprint. [arXiv:2612.01665](https://arxiv.org/abs/2612.01665).

## Standards

- [RFC 9250 — DNS over Dedicated QUIC Connections](https://www.rfc-editor.org/rfc/rfc9250.html)
- [RFC 9000 — QUIC: A UDP-Based Multiplexed and Secure Transport](https://www.rfc-editor.org/rfc/rfc9000.html)
- [RFC 9001 — Using TLS to Secure QUIC](https://www.rfc-editor.org/rfc/rfc9001.html)
- [RFC 9002 — QUIC Loss Detection and Congestion Control](https://www.rfc-editor.org/rfc/rfc9002.html)
- [RFC 9114 — HTTP/3](https://www.rfc-editor.org/rfc/rfc9114.html)
- [RFC 8446 — TLS 1.3](https://www.rfc-editor.org/rfc/rfc8446.html)
- [RFC 8484 — DNS Queries over HTTPS](https://www.rfc-editor.org/rfc/rfc8484.html)

## Tools and documentation

- [Microsoft WSL installation](https://learn.microsoft.com/windows/wsl/install)
- [Ubuntu WSL documentation](https://documentation.ubuntu.com/wsl/)
- [Linux tc-netem manual](https://man7.org/linux/man-pages/man8/tc-netem.8.html)
- [dnsmasq documentation](https://thekelleys.org.uk/dnsmasq/doc.html)
- [Knot DNS kdig manual](https://www.knot-dns.cz/docs/latest/html/man_kdig.html)
- [AdGuard dnsproxy repository](https://github.com/AdguardTeam/dnsproxy)
- [aioquic repository](https://github.com/aiortc/aioquic)
- [Wireshark User's Guide](https://www.wireshark.org/docs/wsug_html_chunked/)

---

# 22. Final recommendation

Build the DNS proxy and testbed first. Treat **cold versus verified connection reuse** as the central comparison. Use random and bursty loss with a fixed, documented application timeout and enough trials to estimate p95 meaningfully. Validate the timing method against packet captures before collecting the full dataset.

Keep session resumption and HTTP/3 0-RTT as optional extensions unless the client/server support can be demonstrated directly. Do not claim connection coalescing, browser page-load performance, protocol-wide superiority, or research novelty that the implementation and literature do not establish.

A clean, repeatable course project with honest measurements, raw data, packet-level evidence and explicit limitations is substantially stronger than a broader project whose most important measurements are not valid.
