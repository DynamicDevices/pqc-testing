/* Linux/OpenSSL backend compiled into the native simulator, not the firmware.
 * MIT. Assisted-by: Briar
 */
#define _POSIX_C_SOURCE 200809L
#include "tls_host.h"
#include <openssl/ssl.h>
#include <openssl/err.h>
#include <openssl/rand.h>
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <unistd.h>

static SSL_CTX *ctx;
static SSL *tls;
static int fd = -1, rejected;
static void alert(const SSL *ssl, int where, int value)
{
 (void)ssl;
 if ((where & SSL_CB_READ_ALERT) && (value >> 8) == SSL3_AL_FATAL) {
  int reason = value & 255;
  rejected = reason == SSL_AD_HANDSHAKE_FAILURE || reason == SSL_AD_PROTOCOL_VERSION ||
             reason == SSL_AD_INSUFFICIENT_SECURITY;
 }
}
void lab_close(void)
{
 if (tls) SSL_free(tls);
 if (ctx) SSL_CTX_free(ctx);
 if (fd >= 0) close(fd);
 tls = NULL; ctx = NULL; fd = -1;
}
static int copy_env(char *out, size_t size, const char *name)
{
 const char *value = getenv(name);
 if (!value || !*value || strlen(value) >= size || strpbrk(value, "\r\n")) return -1;
 memcpy(out, value, strlen(value) + 1);
 return 0;
}
int lab_init(struct lab_config *config)
{
 const char *file = getenv("PQC_SIM_PASSWORD_FILE");
 const char *https = getenv("PQC_SIM_HTTPS_PORT"), *mqtt = getenv("PQC_SIM_MQTT_PORT");
 unsigned char random[12]; struct stat st;
 memset(config, 0, sizeof(*config));
 if (OpenSSL_version_num() < 0x30500000L || !file ||
     copy_env(config->host, sizeof(config->host), "PQC_SIM_HOST") ||
     copy_env(config->user, sizeof(config->user), "PQC_SIM_USER")) return -1;
 int secret = open(file, O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
 if (secret < 0) return -1;
 if (fstat(secret, &st) || !S_ISREG(st.st_mode) || (st.st_mode & 077) ||
     st.st_size < 1 || st.st_size >= (long)sizeof(config->password)) { close(secret); return -1; }
 ssize_t n = read(secret, config->password, sizeof(config->password) - 1);
 close(secret);
 if (n != st.st_size || memchr(config->password, 0, n)) return -1;
 while (n > 0 && (config->password[n-1] == '\n' || config->password[n-1] == '\r')) n--;
 config->password[n] = 0;
 if (!n || strpbrk(config->password, "\r\n")) return -1;
 config->https_port = https ? (unsigned)strtoul(https, NULL, 10) : 8090;
 config->mqtt_port = mqtt ? (unsigned)strtoul(mqtt, NULL, 10) : 8890;
 if (!config->https_port || config->https_port > 65535 || !config->mqtt_port ||
     config->mqtt_port > 65535 || !getenv("PQC_SIM_CA")) return -1;
 if (RAND_bytes(random, sizeof(random)) != 1) return -1;
 strcpy(config->topic, "lab/pqc-sim/");
 for (size_t i = 0; i < sizeof(random); i++) sprintf(config->topic + 12 + i*2, "%02x", random[i]);
 printf("TLS backend: host %s (NOT Zephyr Mbed TLS)\n", OpenSSL_version(OPENSSL_VERSION));
 return 0;
}
int lab_connect(const struct lab_config *config, unsigned port, enum tls_profile profile)
{
 struct addrinfo hints = { .ai_socktype = SOCK_STREAM, .ai_family = AF_UNSPEC }, *addresses;
 char service[8]; lab_close(); rejected = 0;
 snprintf(service, sizeof(service), "%u", port);
 if (getaddrinfo(config->host, service, &hints, &addresses)) return -1;
 for (struct addrinfo *a = addresses; a; a = a->ai_next) {
  fd = socket(a->ai_family, a->ai_socktype, a->ai_protocol);
  if (fd < 0) continue;
  int flags = fcntl(fd, F_GETFL, 0), error = 0; socklen_t len = sizeof(error);
  if (flags < 0 || fcntl(fd, F_SETFL, flags | O_NONBLOCK)) { lab_close(); continue; }
  int connected = connect(fd, a->ai_addr, a->ai_addrlen);
  if (connected && errno == EINPROGRESS) {
   struct pollfd p = { .fd = fd, .events = POLLOUT };
   connected = poll(&p, 1, 8000) > 0 && !getsockopt(fd, SOL_SOCKET, SO_ERROR, &error, &len) && !error ? 0 : -1;
  }
  if (!connected && !fcntl(fd, F_SETFL, flags)) break;
  lab_close();
 }
 freeaddrinfo(addresses);
 if (fd < 0) return -1;
 struct timeval timeout = { .tv_sec = 8 };
 if (setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout)) ||
     setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof(timeout))) goto error;
 ctx = SSL_CTX_new(TLS_client_method());
 if (!ctx || !SSL_CTX_set_min_proto_version(ctx, profile == TLS12 ? TLS1_2_VERSION : TLS1_3_VERSION) ||
     !SSL_CTX_set_max_proto_version(ctx, profile == TLS12 ? TLS1_2_VERSION : TLS1_3_VERSION)) goto error;
 SSL_CTX_set_verify(ctx, SSL_VERIFY_PEER, NULL);
 if (!SSL_CTX_load_verify_locations(ctx, getenv("PQC_SIM_CA"), NULL)) goto error;
 if (!SSL_CTX_set1_groups_list(ctx, profile == CLASSICAL_GROUP || profile == TLS12 ? "X25519" : "X25519MLKEM768") ||
     !SSL_CTX_set1_sigalgs_list(ctx, profile == CLASSICAL_SIGNATURE || profile == TLS12 ? "rsa_pss_rsae_sha256:ecdsa_secp256r1_sha256" : "mldsa65")) goto error;
 SSL_CTX_set_info_callback(ctx, alert);
 tls = SSL_new(ctx);
 if (!tls || !SSL_set_fd(tls, fd) || !SSL_set_tlsext_host_name(tls, config->host) ||
     !SSL_set1_host(tls, config->host)) goto error;
 if (SSL_connect(tls) != 1) {
  int result = rejected && profile != PQC ? 1 : -1;
  lab_close(); ERR_clear_error(); return result;
 }
 if (profile == PQC) {
  const char *group = SSL_group_to_name(tls, SSL_get_negotiated_group(tls));
  X509 *cert = SSL_get0_peer_certificate(tls);
  EVP_PKEY *key = cert ? X509_get0_pubkey(cert) : NULL;
  int signature = NID_undef;
  if (SSL_get_verify_result(tls) != X509_V_OK || SSL_version(tls) != TLS1_3_VERSION ||
      !group || strcmp(group, "X25519MLKEM768") || !key || !EVP_PKEY_is_a(key, "ML-DSA-65") ||
      !SSL_get_peer_signature_type_nid(tls, &signature) || signature != NID_ML_DSA_65) goto error;
  printf("Verified TLS1.3 | %s | %s | ML-DSA-65 | CA and hostname verified\n", SSL_get_cipher(tls), group);
 }
 return 0;
error:
 lab_close(); ERR_clear_error(); return -1;
}
int lab_write(const void *buffer, size_t size)
{
 size_t done = 0;
 while (done < size) { size_t n; if (!SSL_write_ex(tls, (const char *)buffer + done, size-done, &n) || !n) return -1; done += n; }
 return 0;
}
int lab_read(void *buffer, size_t size)
{
 size_t n = 0;
 int result = SSL_read_ex(tls, buffer, size, &n);
 return result ? (int)n : SSL_get_error(tls,result) == SSL_ERROR_ZERO_RETURN ? 0 : -1;
}
void lab_exit(int status) { lab_close(); exit(status); }
