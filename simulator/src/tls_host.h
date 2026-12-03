/* Host-TLS boundary: not a Zephyr embedded TLS implementation. MIT. */
#ifndef PQC_TLS_HOST_H
#define PQC_TLS_HOST_H
#include <stddef.h>
struct lab_config {
 char host[254], user[129], password[257], topic[96];
 unsigned https_port, mqtt_port;
};
enum tls_profile { PQC, CLASSICAL_GROUP, CLASSICAL_SIGNATURE, TLS12 };
int lab_init(struct lab_config *config);
/* 0 connected, 1 explicit expected server TLS alert, -1 setup/network failure. */
int lab_connect(const struct lab_config *config, unsigned port, enum tls_profile profile);
int lab_write(const void *buffer, size_t size);
int lab_read(void *buffer, size_t size);
void lab_close(void);
void lab_exit(int status);
#endif
