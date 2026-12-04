/* SPDX-License-Identifier: MIT
 * D1 mini feasibility probe: no firmware success claim without device evidence.
 * Assisted-by: Briar
 */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/event_groups.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_system.h"
#include "esp_wifi.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "lwip/netdb.h"
#include "lwip/sockets.h"
#include <wolfssl/wolfcrypt/settings.h>
#include <wolfssl/ssl.h>
#include "response.h"

#define HOST "mqtt.dynamicdevices.co.uk"
#define PORT "8091"
#define UP BIT0
#define DOWN BIT1
static EventGroupHandle_t wifi_events;
static volatile int wifi_ready;
extern const unsigned char root_start[] asm("_binary_trust_anchor_pem_start");
extern const unsigned char root_end[] asm("_binary_trust_anchor_pem_end");
static char headers[4096]; /* Static data is included in the linker RAM report. */

int pqc_random_seed(unsigned char *out, unsigned int size)
{
    if (!wifi_ready) return -1;
    esp_fill_random(out, size);
    return 0;
}

static void memory(const char *phase)
{
    printf("MEM phase=%s free_heap=%u minimum_free_heap=%u stack_free_bytes=%u\n",
           phase, (unsigned)esp_get_free_heap_size(),
           (unsigned)esp_get_minimum_free_heap_size(),
           (unsigned)(uxTaskGetStackHighWaterMark(NULL) * sizeof(StackType_t)));
}

static void event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    (void)arg; (void)data;
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) esp_wifi_connect();
    if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        wifi_ready = 1;
        xEventGroupSetBits(wifi_events, UP);
    }
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        wifi_ready = 0;
        xEventGroupSetBits(wifi_events, DOWN);
    }
}

static int send_cb(WOLFSSL *ssl, char *buf, int size, void *ctx)
{
    int n = send(*(int *)ctx, buf, size, 0);
    (void)ssl;
    return n > 0 ? n : WOLFSSL_CBIO_ERR_GENERAL;
}

static int recv_cb(WOLFSSL *ssl, char *buf, int size, void *ctx)
{
    int n = recv(*(int *)ctx, buf, size, 0);
    (void)ssl;
    return n > 0 ? n : (n == 0 ? WOLFSSL_CBIO_ERR_CONN_CLOSE : WOLFSSL_CBIO_ERR_GENERAL);
}

static int tcp_connect(void)
{
    struct addrinfo hint = {0}, *addr = NULL;
    struct timeval deadline = {15, 0};
    int fd = -1, flags, error = 0;
    socklen_t error_size = sizeof(error);
    fd_set writable;
    hint.ai_family = AF_INET;
    hint.ai_socktype = SOCK_STREAM;
    if (getaddrinfo(HOST, PORT, &hint, &addr) != 0) return -1;
    fd = socket(addr->ai_family, addr->ai_socktype, addr->ai_protocol);
    if (fd < 0) goto done;
    flags = fcntl(fd, F_GETFL, 0);
    if (flags < 0 || fcntl(fd, F_SETFL, flags | O_NONBLOCK) < 0) goto fail;
    if (connect(fd, addr->ai_addr, addr->ai_addrlen) != 0) {
        if (errno != EINPROGRESS) goto fail;
        FD_ZERO(&writable); FD_SET(fd, &writable);
        if (select(fd + 1, NULL, &writable, NULL, &deadline) <= 0 ||
            getsockopt(fd, SOL_SOCKET, SO_ERROR, &error, &error_size) != 0 || error) goto fail;
    }
    deadline.tv_sec = 15; deadline.tv_usec = 0;
    if (fcntl(fd, F_SETFL, flags) < 0 ||
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &deadline, sizeof(deadline)) != 0 ||
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &deadline, sizeof(deadline)) != 0) goto fail;
    goto done;
fail:
    close(fd); fd = -1;
done:
    if (addr) freeaddrinfo(addr);
    return fd;
}

static int get_page(WOLFSSL *ssl)
{
    const char request[] = "GET / HTTP/1.0\r\nHost: " HOST ":8091\r\nConnection: close\r\n\r\n";
    char buf[256], tail[4] = {0};
    size_t used = 0, expected = 0, body = 0, written = 0;
    int head = 0, marker = 0, n;
    while (written < sizeof(request) - 1) {
        n = wolfSSL_write(ssl, request + written, (int)(sizeof(request) - 1 - written));
        if (n <= 0) return 0;
        written += (size_t)n;
    }
    while ((n = wolfSSL_read(ssl, buf, sizeof(buf))) > 0) {
        int i;
        for (i = 0; i < n; ++i) {
            if (!head) {
                if (used == sizeof(headers)) return 0;
                headers[used++] = buf[i];
                head = pqc_http_headers(headers, used, &expected);
                if (head < 0) return 0;
            } else {
                if (++body > expected) return 0;
                memmove(tail, tail + 1, 2); tail[2] = buf[i];
                if (memcmp(tail, "PQC", 3) == 0) marker = 1;
            }
        }
        if (head && body == expected) {
            printf("HTTP status=200 body_bytes=%u marker=%d\n", (unsigned)body, marker);
            return marker;
        }
    }
    return 0;
}

enum mode { POSITIVE, CLASSICAL, TLS12, WRONG_NAME, NO_TRUST };

static int probe(enum mode mode)
{
    WOLFSSL_CTX *ctx = NULL;
    WOLFSSL *ssl = NULL;
    int fd = -1, ok = 0, result, group = mode == CLASSICAL ? WOLFSSL_ECC_X25519 : WOLFSSL_X25519MLKEM768;
    const char *names[] = {"positive", "classical-only", "tls12", "wrong-name", "no-trust"};
    memory(names[mode]);
    ctx = wolfSSL_CTX_new(mode == TLS12 ? wolfTLSv1_2_client_method() : wolfTLSv1_3_client_method());
    if (!ctx) goto done;
    wolfSSL_CTX_set_verify(ctx, WOLFSSL_VERIFY_PEER, NULL);
    wolfSSL_SetIORecv(ctx, recv_cb);
    wolfSSL_SetIOSend(ctx, send_cb);
    if (mode != NO_TRUST && wolfSSL_CTX_load_verify_buffer(ctx, root_start,
            (long)(root_end - root_start), WOLFSSL_FILETYPE_PEM) != WOLFSSL_SUCCESS) goto done;
    ssl = wolfSSL_new(ctx);
    if (!ssl || wolfSSL_check_domain_name(ssl, mode == WRONG_NAME ? "wrong.invalid" : HOST) != WOLFSSL_SUCCESS ||
        wolfSSL_UseSNI(ssl, WOLFSSL_SNI_HOST_NAME, HOST, sizeof(HOST) - 1) != WOLFSSL_SUCCESS) goto done;
    if (mode != TLS12 && (wolfSSL_set_groups(ssl, &group, 1) != WOLFSSL_SUCCESS ||
        wolfSSL_UseKeyShare(ssl, (word16)group) != WOLFSSL_SUCCESS)) goto done;
    fd = tcp_connect();
    if (fd < 0) goto done;
    wolfSSL_SetIOReadCtx(ssl, &fd); wolfSSL_SetIOWriteCtx(ssl, &fd);
    result = wolfSSL_connect(ssl);
    memory("after-handshake");
    if (mode != POSITIVE) {
        /* Print the exact failure for later classification. A failed handshake
         * alone is NOT an accepted negative: OOM/network errors are inconclusive. */
        printf("NEGATIVE mode=%s handshake=%d error=%d classification=REQUIRES_REVIEW\n",
               names[mode], result, result == WOLFSSL_SUCCESS ? 0 : wolfSSL_get_error(ssl, result));
        ok = result != WOLFSSL_SUCCESS;
    } else if (result == WOLFSSL_SUCCESS) {
        const char *curve = wolfSSL_get_curve_name(ssl);
        /* Success with VERIFY_PEER and no permissive callback is the certificate
         * check; don't enable bulky OpenSSL compatibility just for its getter. */
        printf("TLS version=%s group=%s cipher=%s verify=peer\n", wolfSSL_get_version(ssl),
               curve ? curve : "unknown", wolfSSL_get_cipher(ssl));
        ok = curve && strcmp(curve, "X25519MLKEM768") == 0 &&
             strcmp(wolfSSL_get_version(ssl), "TLSv1.3") == 0 &&
             get_page(ssl);
        printf("APPLICATION positive=%s\n", ok ? "PASS" : "FAIL");
    } else {
        printf("TLS positive=FAIL error=%d\n", wolfSSL_get_error(ssl, result));
    }
done:
    if (ssl) wolfSSL_free(ssl);
    if (ctx) wolfSSL_CTX_free(ctx);
    if (fd >= 0) close(fd);
    memory("after-cleanup");
    return ok;
}

static void https_task(void *arg)
{
    nvs_handle storage;
    wifi_config_t wifi = {0};
    size_t ssid_size = sizeof(wifi.sta.ssid), password_size = sizeof(wifi.sta.password);
    uint64_t epoch = 0;
    struct timeval now;
    (void)arg;
    memory("boot");
    /* No Wi-Fi credentials in source, CI configuration, binaries or logs.
     * Secure provisioning and hardware execution are separate work. */
    if (nvs_open("pqc_test", NVS_READONLY, &storage) != ESP_OK) goto unconfigured;
    if (nvs_get_str(storage, "ssid", (char *)wifi.sta.ssid, &ssid_size) != ESP_OK ||
        nvs_get_str(storage, "password", (char *)wifi.sta.password, &password_size) != ESP_OK ||
        nvs_get_u64(storage, "utc_epoch", &epoch) != ESP_OK || epoch < 1796342400ULL || epoch > 2145916799ULL) {
        nvs_close(storage); goto unconfigured;
    }
    nvs_close(storage);
    now.tv_sec = (time_t)epoch; now.tv_usec = 0;
    if (settimeofday(&now, NULL) != 0) goto unconfigured;
    wifi_events = xEventGroupCreate();
    if (!wifi_events) goto unconfigured;
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    /* SDK3.4's esp_netif is a tcpip_adapter shim; it does not have the
     * ESP32-IDF esp_netif_create_default_wifi_sta() API. */
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, event, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, event, NULL));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(ESP_IF_WIFI_STA, &wifi));
    memset(&wifi, 0, sizeof(wifi));
    ESP_ERROR_CHECK(esp_wifi_start());
    if ((xEventGroupWaitBits(wifi_events, UP | DOWN, pdFALSE, pdFALSE,
                            pdMS_TO_TICKS(30000)) & (UP | DOWN)) != UP) goto finish;
    if (wolfSSL_Init() != WOLFSSL_SUCCESS) goto finish;
    if (probe(POSITIVE)) {
        enum mode m;
        for (m = CLASSICAL; m <= NO_TRUST; ++m) {
            if (!wifi_ready) break;
            probe(m);
            vTaskDelay(pdMS_TO_TICKS(100));
        }
    } else puts("NEGATIVES not_run: positive baseline failed");
    wolfSSL_Cleanup();
finish:
    esp_wifi_stop();
    wifi_ready = 0;
    puts("RUN_FINISHED: device results require log review; no automatic feasibility acceptance");
    vTaskDelete(NULL);
    return;
unconfigured:
    puts("NOT_CONFIGURED: needs separately authorised private device provisioning and fresh trusted UTC");
    vTaskDelete(NULL);
}

void app_main(void)
{
    /* Never erase NVS or reset an existing device to make a demonstration work. */
    if (nvs_flash_init() != ESP_OK) { puts("NVS unavailable; no erase attempted"); return; }
    if (xTaskCreate(https_task, "pqc_https", 8192, NULL, 4, NULL) != pdPASS)
        puts("FAIL: cannot allocate HTTPS task stack");
}
