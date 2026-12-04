/* SPDX-License-Identifier: MIT
 * Native interop with the same maintained Espressif crypto source as firmware.
 * Not MCU memory, physical colour-receipt or firmware-distribution acceptance.
 * Assisted-by: Briar
 */
#define _POSIX_C_SOURCE 200809L
#define MBEDTLS_DECLARE_PRIVATE_IDENTIFIERS
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>
#include "mbedtls/net_sockets.h"
#include "mbedtls/debug.h"
#include "mbedtls/ssl.h"
#include "mbedtls/x509_crt.h"
#include "mbedtls/private/pk_private.h"
#include "psa/crypto.h"
#include "../../firmware/cheerlightsq/protocol.h"

#define HOST "mqtt.dynamicdevices.co.uk"

_Static_assert((int)MBEDTLS_PK_MLDSA65 == (int)MBEDTLS_PK_SIGALG_MLDSA65,
               "vendor ML-DSA key and signature algorithm values must agree");

static void tls_error(void *context, int level, const char *file, int line,
                      const char *message)
{
    (void)context;
    if (level <= 1) fprintf(stderr, "HOST_TLS_DIAGNOSTIC %s:%d %s", file, line, message);
}

static int send_all(mbedtls_ssl_context *ssl, const uint8_t *data, size_t size)
{
    while (size) {
        int n = mbedtls_ssl_write(ssl, data, size);
        if (n == MBEDTLS_ERR_SSL_WANT_READ || n == MBEDTLS_ERR_SSL_WANT_WRITE) continue;
        if (n <= 0) return 0;
        data += n; size -= (size_t)n;
    }
    return 1;
}

static int frame(mbedtls_ssl_context *ssl, uint8_t data[CQ_PACKET_MAX])
{
    size_t used = 0, offset;
    while (used < CQ_PACKET_MAX) {
        int n = mbedtls_ssl_read(ssl, data + used, 1);
        if (n == MBEDTLS_ERR_SSL_RECEIVED_NEW_SESSION_TICKET ||
            n == MBEDTLS_ERR_SSL_WANT_READ || n == MBEDTLS_ERR_SSL_WANT_WRITE) continue;
        if (n != 1) {
            fprintf(stderr, "HOST_MQTT_READ_FAILED tls_result=%d\n", n);
            return -1;
        }
        used++;
        int total = cq_frame(data, used, &offset);
        if (total) return total;
    }
    return -1;
}

int main(int argc, char **argv)
{
    mbedtls_ssl_context ssl;
    mbedtls_ssl_config conf;
    mbedtls_x509_crt ca;
    mbedtls_net_context net;
    mbedtls_x509_crt_profile profile = mbedtls_x509_crt_profile_default;
    static const uint16_t groups[] = {MBEDTLS_SSL_IANA_TLS_GROUP_X25519MLKEM768, 0};
    static const uint16_t signatures[] = {MBEDTLS_TLS1_3_SIG_MLDSA65, 0};
    struct timeval deadline = {10, 0};
    uint8_t packet[CQ_PACKET_MAX];
    char client_id[32];
    int rc, result = 65;
    size_t length;
    if (argc < 2 || argc > 3) {
        fputs("usage: cheerlightsq-native CA.pem|- [expected-hostname]\n", stderr);
        return 64;
    }
    alarm(30);
    mbedtls_ssl_init(&ssl); mbedtls_ssl_config_init(&conf);
    mbedtls_x509_crt_init(&ca); mbedtls_net_init(&net);
    if (psa_crypto_init() != PSA_SUCCESS) goto done;
    rc = mbedtls_ssl_config_defaults(&conf, MBEDTLS_SSL_IS_CLIENT,
                                    MBEDTLS_SSL_TRANSPORT_STREAM, MBEDTLS_SSL_PRESET_DEFAULT);
    if (rc) goto done;
    mbedtls_ssl_conf_dbg(&conf, tls_error, NULL);
    mbedtls_debug_set_threshold(1); /* Errors only; never key/packet dumps. */
    if (strcmp(argv[1], "-")) {
        rc = mbedtls_x509_crt_parse_file(&ca, argv[1]);
        if (rc) {
            fprintf(stderr, "HOST_CA_PARSE_FAILED error=%d\n", rc);
            goto done;
        }
    }
    profile.allowed_pks = MBEDTLS_X509_ID_FLAG(MBEDTLS_PK_SIGALG_MLDSA65);
    mbedtls_ssl_conf_cert_profile(&conf, &profile);
    mbedtls_ssl_conf_authmode(&conf, MBEDTLS_SSL_VERIFY_REQUIRED);
    mbedtls_ssl_conf_ca_chain(&conf, &ca, NULL);
    mbedtls_ssl_conf_min_tls_version(&conf, MBEDTLS_SSL_VERSION_TLS1_3);
    mbedtls_ssl_conf_max_tls_version(&conf, MBEDTLS_SSL_VERSION_TLS1_3);
    mbedtls_ssl_conf_tls13_key_exchange_modes(&conf, MBEDTLS_SSL_TLS1_3_KEY_EXCHANGE_MODE_EPHEMERAL);
    mbedtls_ssl_conf_groups(&conf, groups);
    mbedtls_ssl_conf_sig_algs(&conf, signatures);
    mbedtls_ssl_conf_read_timeout(&conf, 10000);
    if (mbedtls_ssl_setup(&ssl, &conf) ||
        mbedtls_ssl_set_hostname(&ssl, argc == 3 ? argv[2] : HOST)) goto done;
    if (mbedtls_net_connect(&net, HOST, "8890", MBEDTLS_NET_PROTO_TCP)) goto done;
    if (setsockopt(net.fd, SOL_SOCKET, SO_SNDTIMEO, &deadline, sizeof(deadline))) goto done;
    mbedtls_ssl_set_bio(&ssl, &net, mbedtls_net_send, mbedtls_net_recv, mbedtls_net_recv_timeout);
    do { rc = mbedtls_ssl_handshake(&ssl); }
    while (rc == MBEDTLS_ERR_SSL_WANT_READ || rc == MBEDTLS_ERR_SSL_WANT_WRITE);
    if (rc) {
        unsigned long flags = mbedtls_ssl_get_verify_result(&ssl);
        fprintf(stderr, "HOST_TLS_REJECT error=%d verify_flags=%lu\n", rc, flags);
        /* Network/protocol failure does NOT pass a certificate-negative test. */
        result = rc == MBEDTLS_ERR_X509_CERT_VERIFY_FAILED && flags ? 66 : 67;
        goto done;
    }
    if (mbedtls_ssl_get_verify_result(&ssl) ||
        mbedtls_ssl_get_version_number(&ssl) != MBEDTLS_SSL_VERSION_TLS1_3) goto done;
    puts("HOST_TLS_VERIFIED version=TLS1.3 required_group=X25519MLKEM768 required_auth=MLDSA65");
    snprintf(client_id, sizeof(client_id), "cq-native-%ld", (long)getpid());
    length = cq_connect(packet, sizeof(packet), client_id);
    if (!length || !send_all(&ssl, packet, length)) goto done;
    rc = frame(&ssl, packet);
    if (rc < 0 || !cq_connack(packet, (size_t)rc)) {
        fprintf(stderr, "HOST_MQTT_CONNACK_FAILED frame_bytes=%d return_code=%d\n",
                rc, rc == 4 && packet[0] == 0x20 ? packet[3] : -1);
        goto done;
    }
    length = cq_subscribe(packet, sizeof(packet), 1);
    if (!length || !send_all(&ssl, packet, length)) goto done;
    rc = frame(&ssl, packet);
    if (rc < 0 || !cq_suback(packet, (size_t)rc, 1)) {
        fprintf(stderr, "HOST_MQTT_SUBACK_FAILED frame_bytes=%d\n", rc);
        goto done;
    }
    puts("HOST_MQTT_SUBSCRIBED topic=cheerlights qos=0");
    puts("No physical colour receipt or MCU acceptance is claimed.");
    packet[0] = 0xe0; packet[1] = 0;
    if (!send_all(&ssl, packet, 2)) goto done;
    result = 0;
done:
    mbedtls_ssl_free(&ssl); mbedtls_ssl_config_free(&conf);
    mbedtls_x509_crt_free(&ca); mbedtls_net_free(&net);
    if (result == 65) fputs("HOST_SETUP_NETWORK_OR_MQTT_FAILURE\n", stderr);
    return result;
}
