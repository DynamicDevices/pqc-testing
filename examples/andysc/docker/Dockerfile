# SPDX-License-Identifier: MIT. Assisted-by: Briar.
FROM debian:13-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    nginx-light mosquitto mosquitto-clients openssl python3 tini ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin pqclab \
    && mkdir /state /authority && chown 10001:10001 /state /authority && chmod 700 /state /authority \
    && openssl list -signature-algorithms | grep -qi ML-DSA-65 \
    && openssl list -tls-groups | grep -q X25519MLKEM768
WORKDIR /app
COPY --chown=10001:10001 . /app
RUN chmod 600 /app/mosquitto.acl
ENV OPENSSL_CONF=/app/openssl.cnf PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
# EXPOSE is metadata, NOT a host firewall or port-publication rule.
EXPOSE 8090/tcp 8890/tcp 8891/tcp
HEALTHCHECK --interval=10s --timeout=8s --start-period=10s --retries=3 \
  CMD ["python3", "/app/manage.py", "health"]
ENTRYPOINT ["/usr/bin/tini", "--", "python3", "/app/manage.py"]
CMD ["serve"]
