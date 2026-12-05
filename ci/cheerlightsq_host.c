/* SPDX-License-Identifier: MIT
 * Native-host interop fixture. Not a firmware build or MCU acceptance.
 * Assisted-by: Briar
 */
#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <netdb.h>
#include <wolfssl/options.h>
#include <wolfssl/ssl.h>
#include "../firmware/cheerlightsq/protocol.h"

#if !defined(NO_RSA) || defined(HAVE_ECC) || defined(HAVE_ED25519) || defined(HAVE_ED448)
#error "This fixture requires a library without classical certificate authentication"
#endif
#if !defined(WOLFSSL_HAVE_MLDSA) || !defined(WOLFSSL_NO_ML_DSA_44) || !defined(WOLFSSL_NO_ML_DSA_87)
#error "This fixture requires ML-DSA-65 only"
#endif

#define HOST "mqtt.dynamicdevices.co.uk"

static int send_all(WOLFSSL *ssl, const uint8_t *buf, size_t length)
{
    while (length) {
        int n = wolfSSL_write(ssl, buf, (int)length);
        if (n <= 0) return 0;
        buf += n;
        length -= (size_t)n;
    }
    return 1;
}

/* Deliberately read one frame; never drop bytes belonging to the next packet. */
static int read_frame(WOLFSSL *ssl, uint8_t buf[CQ_PACKET_MAX])
{
    size_t size = 0, offset;
    int total;
    while (size < CQ_PACKET_MAX) {
        if (wolfSSL_read(ssl, buf + size, 1) != 1) return -1;
        size++;
        total = cq_frame(buf, size, &offset);
        if (total < 0) return -1;
        if (total > 0) return total;
    }
    return -1;
}

int main(int argc, char **argv)
{
    struct addrinfo hints = {0}, *addresses = NULL, *address;
    struct timeval deadline = {10, 0};
    WOLFSSL_CTX *ctx = NULL;
    WOLFSSL *ssl = NULL;
    uint8_t packet[CQ_PACKET_MAX];
    char client_id[33];
    const char *name = argc > 2 ? argv[2] : HOST, *curve;
    int group = WOLFSSL_X25519MLKEM768, fd = -1, result = 1, n;
    size_t length;
    if (argc < 2 || argc > 3) {
        fprintf(stderr, "usage: cheerlightsq-host CA.pem|- [expected-hostname]\n");
        return 2;
    }
    /* Covers DNS, TCP connect, TLS and MQTT together. */
    alarm(30);
    if (wolfSSL_Init() != WOLFSSL_SUCCESS) return 2;
    ctx = wolfSSL_CTX_new(wolfTLSv1_3_client_method());
    if (!ctx) goto done;
    wolfSSL_CTX_set_verify(ctx, WOLFSSL_VERIFY_PEER, NULL);
    if (wolfSSL_CTX_set_groups(ctx, &group, 1) != WOLFSSL_SUCCESS)
        goto done;
    /* '-' is a negative control with an EMPTY trust store, not verify-none. */
    if (strcmp(argv[1], "-") &&
        wolfSSL_CTX_load_verify_locations(ctx, argv[1], NULL) != WOLFSSL_SUCCESS) {
        fputs("CA loading failed before handshake\n", stderr);
        goto done;
    }
    hints.ai_family = AF_INET;
    hints.ai_socktype = SOCK_STREAM;
    if (getaddrinfo(HOST, "8890", &hints, &addresses)) goto done;
    for (address = addresses; address; address = address->ai_next) {
        fd = socket(address->ai_family, address->ai_socktype, address->ai_protocol);
        if (fd < 0) continue;
        if (setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &deadline, sizeof(deadline)) ||
            setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &deadline, sizeof(deadline))) {
            close(fd); fd = -1; continue;
        }
        if (!connect(fd, address->ai_addr, address->ai_addrlen)) break;
        close(fd); fd = -1;
    }
    if (fd < 0) goto done;
    ssl = wolfSSL_new(ctx);
    if (!ssl || wolfSSL_set_fd(ssl, fd) != WOLFSSL_SUCCESS ||
        wolfSSL_check_domain_name(ssl, name) != WOLFSSL_SUCCESS ||
        wolfSSL_UseSNI(ssl, WOLFSSL_SNI_HOST_NAME, HOST, sizeof(HOST) - 1) != WOLFSSL_SUCCESS ||
        wolfSSL_UseKeyShare(ssl, (word16)group) != WOLFSSL_SUCCESS) goto done;
    n = wolfSSL_connect(ssl);
    if (n != WOLFSSL_SUCCESS) {
        fprintf(stderr, "TLS failed error=%d\n", wolfSSL_get_error(ssl, n));
        goto done;
    }
    curve = wolfSSL_get_curve_name(ssl);
    if (!curve || strcmp(curve, "X25519MLKEM768") ||
        strcmp(wolfSSL_get_version(ssl), "TLSv1.3"))
        goto done;
    printf("HOST TLS version=%s group=%s auth=ML-DSA-65-only verify=OK\n",
           wolfSSL_get_version(ssl), curve);
    snprintf(client_id, sizeof(client_id), "cq-host-%ld", (long)getpid());
    length = cq_connect(packet, sizeof(packet), client_id);
    if (!length || !send_all(ssl, packet, length)) goto done;
    n = read_frame(ssl, packet);
    if (n < 0 || !cq_connack(packet, (size_t)n)) goto done;
    length = cq_subscribe(packet, sizeof(packet), 1);
    if (!length || !send_all(ssl, packet, length)) goto done;
    n = read_frame(ssl, packet);
    if (n < 0 || !cq_suback(packet, (size_t)n, 1)) goto done;
    puts("HOST MQTT CONNACK=accepted SUBACK=QoS0 topic=cheerlights");
    puts("No MCU or received-colour acceptance is claimed by this fixture.");
    packet[0] = 0xe0; packet[1] = 0;
    if (!send_all(ssl, packet, 2)) goto done;
    result = 0;
done:
    if (result) fputs("HOST interop NOT accepted\n", stderr);
    if (ssl) wolfSSL_free(ssl);
    if (ctx) wolfSSL_CTX_free(ctx);
    if (addresses) freeaddrinfo(addresses);
    if (fd >= 0) close(fd);
    wolfSSL_Cleanup();
    return result;
}
