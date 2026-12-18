# Environment Setup Notes

## Host & VM Configuration (Updated 2026-12-12)
- **Host OS:** Windows 11
- **Wireshark (Host):** Installed at `C:\Program Files\Wireshark\Wireshark.exe`
- **OpenSSH Client (Host):** `C:\WINDOWS\System32\OpenSSH\ssh.exe` & `scp.exe`
- **VirtualBox:** `7.2.22r175245` (`C:\Program Files\Oracle\VirtualBox\VBoxManage.exe`)
- **Guest OS:** **Ubuntu 26.04.1** (VBox OS profile: `Ubuntu 25.04 (Plucky Puffin) (64-bit)`)
  - **RAM:** 6,144 MB
  - **vCPUs:** 4 processors
  - **Video Memory:** 128 MB
  - **Disk:** 50 GB SATA VDI
  - **Network:** Adapter 1 NAT (with SSH port forwarding `127.0.0.1:2222 -> guest:22`)

## Direct Agent Access (SSH + SCP over VirtualBox NAT)
1. **VirtualBox NAT Port Forwarding:**
   - VM Settings -> Network -> Adapter 1 (NAT) -> Advanced -> Port Forwarding -> Add rule:
     - Name: `ssh`, Protocol: `TCP`, Host IP: `127.0.0.1`, Host Port: `2222`, Guest Port: `22`
2. **Inside Ubuntu 26.04.1 VM:**
   - Install OpenSSH server: `sudo apt update && sudo apt install -y openssh-server`
   - Add Windows public key (`%USERPROFILE%\.ssh\id_ed25519.pub`) to `~/.ssh/authorized_keys` (required for non-interactive agent commands).
   - Enable passwordless `sudo` for the lab VM user (`/etc/sudoers.d/90-lab-nopasswd`) so `ip netns`, `tc netem`, `tcpdump`, and `dnsproxy` can run unattended via SSH.

## Working Directory Inside VM
Keep the active execution workspace on native ext4 inside the VM (`~/cn-encrypted-dns`) rather than a VirtualBox Shared Folder (`vboxsf`), because Python virtualenvs, `chmod 600 certs/*.key`, and `tcpdump` work reliably on native Linux ext4. Transfer files to/from Windows via `scp -P 2222`.

## Ubuntu 26.04.1 Environment Notes & Workarounds Observed (2026-12-12)
- **AppArmor `tshark` profile (`/etc/apparmor.d/tshark`):** In Ubuntu 26.04.1, `profile tshark` lacks read permission on user paths outside `/tmp`, whereas `tshark -r - < file.pcap` (or stdin piping in Python `subprocess.run`) works without altering AppArmor. All project scripts (`validate_netem_gate.sh`, `smoke_test.sh`, `calibrate_kdig.py`) use `tshark -r -`.
- **`tcpdump` packet flushing:** Passing `-U --immediate-mode` and signaling the child `tcpdump` PID (`pkill -INT -P`) with a `0.7s–0.9s` startup wait ensures every handshake and query packet is flushed to `.pcap` on `veth-client`.
- **Upgraded `dnsproxy` (`v0.87.1`) & Patched `kdig` (`Knot DNS 3.5.3`):** Ubuntu `apt` `knot-dnsutils 3.5.3` and unmodified upstream `3.6.3` both exhibit an intermittent stream-state bug in `src/utils/common/quic.c` during DoQ `+keepopen` (`quic_recv_dns_response()` returns upon `quic_respcpy()` before `stream_close_cb` resets `ctx->stream.id = -1`, triggering `assert(ctx->stream.id < 0)` / `SIGABRT` or `PROTOCOL_VIOLATION`). Additionally, `kdig 3.6.3` exhibited an `~80 ms` DoH/DoT latency regression (`126 ms` vs `44 ms` DoH steady), so `/usr/local/bin/kdig` was compiled from Knot DNS `3.5.3` with the minimal 2-part fix in `quic.c` (reset `ctx->stream.id = -1` on `ret > 0` and ignore empty trailing `FIN` on completed prior streams).
- **Integer `+timeout=N` in `kdig`:** `kdig` rejects fractional values (e.g., `+timeout=0.5`); sensitivity sweeps must use integer seconds (`1.0`, `4.0`).
- **Rust `uutils`/`sudo-rs` SIGPIPE caution:** Avoid piping `sudo timeout ...` into `head`/`grep` that closes stdout early (can trigger `/var/crash/` Apport popups); Python `subprocess.run(..., capture_output=True)` does not trigger this.
