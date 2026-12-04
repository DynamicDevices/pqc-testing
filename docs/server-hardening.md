# Deployed lab hardening — 3 December 2026

The separate lab runs **Nginx1.26.3-3+deb13u12**, **Mosquitto2.0.21-1** and
**OpenSSL3.5.9-1~deb13u1** from Debian13's official repositories. These are dated
observations, not version locks: continue checking supported security updates.
The web server serves static content only. No application proxy/CGI is needed.

After maintenance, 63 packages were updated without removals, no supported
updates remained pending, and dpkg audit was clean. Unneeded SSH/Postfix services
and their discovered activation sockets/instances were disabled and masked,
not purged. HTTPS8090, MQTTS8890 and native Mosquitto WSS8891 listen in the guest.
The WSS extension retained the existing service sandbox and strict OpenSSL
policy; [setup and acceptance](mqtt-wss.md) document the added surface.

This is a record of the tested profile, **not an automatic provisioning script**.
Use your platform's approval/recovery procedures. Keep keys, passwords and
machine-specific deployment records outside this public repository.

## Service sandbox

Dedicated systemd drop-ins under `/etc/systemd/system/` add this common section:

```ini
[Service]
NoNewPrivileges=yes
ProtectSystem=strict
PrivateTmp=yes
CapabilityBoundingSet=CAP_CHOWN CAP_DAC_OVERRIDE CAP_SETGID CAP_SETUID
AmbientCapabilities=
RestrictAddressFamilies=AF_UNIX AF_INET
SystemCallArchitectures=native
SystemCallFilter=@system-service
SystemCallErrorNumber=EPERM
LockPersonality=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes
MemoryDenyWriteExecute=yes
UMask=0077
```

The IPv4 lab does not need AF_INET6. Do not copy that restriction into a service
that requires IPv6 without assessing it. Nginx keeps its packaged root master
and www-data workers; Mosquitto drops to its existing service identity. Actual
workers and broker have zero effective capabilities. The root Nginx master
retains the four bounded capabilities above; this is not a rootless deployment.

Nginx-specific additions:

```ini
RuntimeDirectory=pqc-nginx
RuntimeDirectoryMode=0750
ReadWritePaths=/run/pqc-nginx /var/log/nginx /var/lib/nginx
PIDFile=/run/pqc-nginx/nginx.pid
ExecStop=
ExecStop=-/sbin/start-stop-daemon --quiet --stop --retry QUIT/5 --pidfile /run/pqc-nginx/nginx.pid
```

Its nginx.conf PID directive must match: `pid /run/pqc-nginx/nginx.pid;`.
Stop an old instance using its original matching unit/PID path **before** moving
that directive. TLS configuration, certificate and document root are unchanged.
Nginx worker replacement on reload passed with no CAP_KILL addition.

Mosquitto-specific additions:

```ini
RuntimeDirectory=mosquitto
RuntimeDirectoryMode=0740
ReadWritePaths=/run/mosquitto /var/log/mosquitto
ExecStart=
ExecStart=/bin/sh -ec 'chown mosquitto:mosquitto /run/mosquitto; exec /usr/sbin/mosquitto -c /etc/mosquitto/mosquitto.conf'
```

**Why the wrapper?** systemd reasserts RuntimeDirectory ownership before each
command. With this packaged root-starting service, that undid an earlier
ExecStartPre chown; after dropping privileges, Mosquitto could not write its PID
file. Doing the same ownership setup immediately before exec fixes the failure
without removing read-only mounts or adding capabilities. The existing
`user mosquitto`, PID path and TLS/OpenSSL environment remain in place.

## Validation and containment

Profiles were tested first on disposable loopback-only service instances,
including actual HTTPS and MQTT transactions and negative controls. Production
acceptance checked effective NoNewPrivs, capabilities and seccomp; actual read-only
/etc and /usr mounts; private temporary directories; daemon identities; secret
permissions; and unchanged server certificate. The guest then passed a real
stop/start through its existing containment-first startup unit. Host firewall,
unprivileged container mapping, AppArmor and outer seccomp stayed enforced.

Public routes were closed on failed acceptance, and the services stopped while
diagnosing. No deployed security control was removed to restore service. Only
after corrected checks passed were the two lab routes reopened. The final
[public Python runner](server-tests.md) passed **16/16** checks.

On another platform, test namespace support before enabling these settings.
Do not enable privileged containers/nesting or relax host AppArmor/seccomp to
make an inner sandbox start. Preserve an authorised recovery route; if a profile
cannot work, stop and assess the exact incompatibility and residual risk.

The private CA signing key stays off-server. Public CA and certificate chain
are separate from the mode0640 leaf private key and mode0600 password/ACL files.
Certificate renewal is still required before the initial leaf expires on
**2 January 2027 at14:39:22 UTC**. Sandboxing and passing tests do not establish
production readiness or remove shared-kernel/container risks.

Assisted-by: Briar
