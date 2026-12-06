/* SPDX-License-Identifier: MIT
 * CheerLightsQ: strict-PQC MQTT subscriber; optional S2 Mini RGB shield.
 * Experimental. No credentials in the image, NVS or serial diagnostics.
 * Assisted-by: Briar
 */
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>
#include "cJSON.h"
#include "driver/uart.h"
#include "esp_event.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/task.h"
#include "lwip/netdb.h"
#include "lwip/sockets.h"
#include "mbedtls/net_sockets.h"
#include "mbedtls/ssl.h"
#include "mbedtls/x509_crt.h"
#include "nvs_flash.h"
#include "psa/crypto.h"
#include "protocol.h"
#include "rgb.h"
#if CONFIG_IDF_TARGET_ESP32S2
#include "driver/rmt_tx.h"
#include "driver/rmt_encoder.h"
static rmt_channel_handle_t led_channel;
static rmt_encoder_handle_t led_encoder;

static void led_colour(const char *name)
{
    uint8_t grb[3];
    if (!cq_rgb(name, grb, CONFIG_CHEERLIGHTSQ_LED_BRIGHTNESS)) abort();
    rmt_symbol_word_t symbols[25] = {0};
    for (unsigned bit = 0; bit < 24; ++bit) {
        int one = grb[bit / 8] & (0x80 >> (bit % 8));
        symbols[bit].level0 = 1;
        symbols[bit].duration0 = one ? 16 : 8;
        symbols[bit].level1 = 0;
        symbols[bit].duration1 = one ? 9 : 17;
    }
    /* 800 kbit/s, 80 us low latch at 20 MHz; send the GRB frame once. */
    symbols[24].duration0 = 800;
    symbols[24].duration1 = 800;
    rmt_transmit_config_t tx = {.loop_count = 0};
    ESP_ERROR_CHECK(rmt_transmit(led_channel, led_encoder, symbols, sizeof(symbols), &tx));
    ESP_ERROR_CHECK(rmt_tx_wait_all_done(led_channel, 100));
}

static void led_init(void)
{
    rmt_tx_channel_config_t channel = {
        .gpio_num = CONFIG_CHEERLIGHTSQ_LED_GPIO, .clk_src = RMT_CLK_SRC_DEFAULT,
        .resolution_hz = 20000000, .mem_block_symbols = 64, .trans_queue_depth = 1
    };
    /* IDF 6 defines this configuration as an empty struct. */
    rmt_copy_encoder_config_t encoder = {};
    ESP_ERROR_CHECK(rmt_new_tx_channel(&channel, &led_channel));
    ESP_ERROR_CHECK(rmt_new_copy_encoder(&encoder, &led_encoder));
    ESP_ERROR_CHECK(rmt_enable(led_channel));
    led_colour("off");
    puts("CQ_LED_READY gpio=33 count=1 order=GRB brightness=16");
}
#endif

#if !defined(MBEDTLS_SSL_TLS1_3_SIG_MLDSA65) || !defined(MBEDTLS_SSL_TLS1_3_KEY_EXCHANGE_GROUP_X25519MLKEM768)
#error "The verified Espressif PQC component is required; no classical fallback"
#endif

#define HOST "mqtt.dynamicdevices.co.uk"
#define WIFI_UP BIT0
static EventGroupHandle_t events;
extern const unsigned char ca_start[] asm("_binary_lab_ca_pem_start");
extern const unsigned char ca_end[] asm("_binary_lab_ca_pem_end");

static void wipe(void *data, size_t size)
{
    volatile unsigned char *p = data;
    while (size--) *p++ = 0;
}

static int64_t now_ms(void) { return esp_timer_get_time() / 1000; }

static void memory(const char *phase)
{
    printf("CQ_MEMORY phase=%s free=%u minimum=%u largest=%u stack_free=%u\n",
           phase, (unsigned)esp_get_free_heap_size(),
           (unsigned)esp_get_minimum_free_heap_size(),
           (unsigned)heap_caps_get_largest_free_block(MALLOC_CAP_8BIT),
           (unsigned)(uxTaskGetStackHighWaterMark(NULL) * sizeof(StackType_t)));
}

static void wifi_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    (void)arg; (void)data;
    if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP)
        xEventGroupSetBits(events, WIFI_UP);
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED)
        xEventGroupClearBits(events, WIFI_UP);
}

/* No echo. Browser supplies local Wi-Fi inputs and initial UTC time by USB.
 * Complete JSON lines only; overflow is drained before accepting another line.
 * This protocol never persists credentials and never accepts broker overrides. */
static void setup(wifi_config_t *wifi)
{
    char line[512];
    for (;;) {
        size_t used = 0;
        int overflow = 0, invalid = 0;
        puts("CQ_SETUP_READY protocol=1 persistence=ram baud=115200");
#if CONFIG_IDF_TARGET_ESP32S2
        int64_t next_ready = now_ms() + 2000;
#endif
        for (;;) {
            unsigned char ch;
#if CONFIG_IDF_TARGET_ESP32S2
            if (read(STDIN_FILENO, &ch, 1) != 1) {
                /* The browser may attach after USB enumerates. Repeat only
                 * the non-secret readiness banner while no input is pending. */
                if (!used && !overflow && !invalid && now_ms() >= next_ready) {
                    puts("CQ_SETUP_READY protocol=1 persistence=ram baud=115200");
                    next_ready = now_ms() + 2000;
                }
                vTaskDelay(pdMS_TO_TICKS(10));
                continue;
            }
#else
            if (uart_read_bytes(UART_NUM_0, &ch, 1, pdMS_TO_TICKS(1000)) != 1) continue;
#endif
            if (ch == '\n') break;
            if (ch == '\r') continue;
            if (!ch) invalid = 1;
            if (used < sizeof(line) - 1) line[used++] = (char)ch;
            else overflow = 1;
        }
        line[used] = '\0';
        /* cJSON exposes C strings: reject escaped Unicode NUL rather than
         * silently accepting truncated SSIDs/passwords/commands. */
        if (strstr(line, "\\u0000")) invalid = 1;
        cJSON *root = (!overflow && !invalid) ? cJSON_ParseWithOpts(line, NULL, 1) : NULL;
        const cJSON *cmd = cJSON_GetObjectItemCaseSensitive(root, "cmd");
        cJSON *ssid = cJSON_GetObjectItemCaseSensitive(root, "ssid");
        cJSON *password = cJSON_GetObjectItemCaseSensitive(root, "password");
        const cJSON *utc = cJSON_GetObjectItemCaseSensitive(root, "unix_time");
        int count = 0;
        const cJSON *item;
        cJSON_ArrayForEach(item, root) count++;
        int valid = cJSON_IsObject(root) && count == 4 &&
            cJSON_IsString(cmd) && !strcmp(cmd->valuestring, "configure") &&
            cJSON_IsString(ssid) && strlen(ssid->valuestring) >= 1 && strlen(ssid->valuestring) <= 32 &&
            cJSON_IsString(password) && strlen(password->valuestring) >= 8 && strlen(password->valuestring) <= 63 &&
            cJSON_IsNumber(utc) && isfinite(utc->valuedouble) &&
            utc->valuedouble >= 1767225600.0 && utc->valuedouble < 4102444800.0 &&
            floor(utc->valuedouble) == utc->valuedouble;
        if (valid) {
            memset(wifi, 0, sizeof(*wifi));
            memcpy(wifi->sta.ssid, ssid->valuestring, strlen(ssid->valuestring));
            memcpy(wifi->sta.password, password->valuestring, strlen(password->valuestring));
            wifi->sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;
            struct timeval clock = {.tv_sec = (time_t)utc->valuedouble, .tv_usec = 0};
            if (settimeofday(&clock, NULL)) valid = 0;
        }
        if (cJSON_IsString(ssid)) wipe(ssid->valuestring, strlen(ssid->valuestring));
        if (cJSON_IsString(password)) wipe(password->valuestring, strlen(password->valuestring));
        cJSON_Delete(root);
        wipe(line, sizeof(line));
        if (valid) { puts("CQ_CONFIG_ACCEPTED persistence=ram"); return; }
        wipe(wifi, sizeof(*wifi));
        puts("CQ_CONFIG_REJECTED");
    }
}

static int tcp_connect(void)
{
    struct addrinfo hints = {0}, *address = NULL;
    struct timeval deadline = {10, 0};
    int fd = -1, flags, error = 0;
    socklen_t error_size = sizeof(error);
    fd_set writable;
    hints.ai_family = AF_INET;
    hints.ai_socktype = SOCK_STREAM;
    if (getaddrinfo(HOST, "8890", &hints, &address) || !address) return -1;
    fd = socket(address->ai_family, address->ai_socktype, address->ai_protocol);
    if (fd < 0) goto fail;
    flags = fcntl(fd, F_GETFL, 0);
    if (flags < 0 || fcntl(fd, F_SETFL, flags | O_NONBLOCK)) goto fail;
    int rc = connect(fd, address->ai_addr, address->ai_addrlen);
    if (rc && errno != EINPROGRESS) goto fail;
    if (rc) {
        FD_ZERO(&writable); FD_SET(fd, &writable);
        if (select(fd + 1, NULL, &writable, NULL, &deadline) != 1 ||
            getsockopt(fd, SOL_SOCKET, SO_ERROR, &error, &error_size) || error) goto fail;
    }
    deadline.tv_sec = 10; deadline.tv_usec = 0;
    if (fcntl(fd, F_SETFL, flags) ||
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &deadline, sizeof(deadline))) goto fail;
    freeaddrinfo(address);
    return fd;
fail:
    if (fd >= 0) close(fd);
    freeaddrinfo(address);
    return -1;
}

static int send_all(mbedtls_ssl_context *ssl, const uint8_t *data, size_t size)
{
    int64_t deadline = now_ms() + 10000;
    while (size && now_ms() < deadline) {
        int n = mbedtls_ssl_write(ssl, data, size);
        if (n == MBEDTLS_ERR_SSL_WANT_READ || n == MBEDTLS_ERR_SSL_WANT_WRITE) continue;
        if (n <= 0) return 0;
        data += n; size -= (size_t)n;
    }
    return size == 0;
}

static void mqtt(mbedtls_ssl_context *ssl, const char *client_id)
{
    uint8_t rx[CQ_PACKET_MAX], tx[CQ_PACKET_MAX];
    size_t used = 0, length = cq_connect(tx, sizeof(tx), client_id);
    int state = 0, ping = 0;
    int64_t last_tx = now_ms(), acknowledgement_deadline = last_tx + 10000;
    if (!length || !send_all(ssl, tx, length)) return;
    for (;;) {
        if (!(xEventGroupGetBits(events) & WIFI_UP)) return;
        if ((state < 2 && now_ms() > acknowledgement_deadline) ||
            (ping && now_ms() - last_tx > 10000)) return;
        if (state == 2 && !ping && now_ms() - last_tx >= 20000) {
            const uint8_t request[] = {0xc0, 0};
            if (!send_all(ssl, request, sizeof(request))) return;
            last_tx = now_ms(); ping = 1;
        }
        int n = mbedtls_ssl_read(ssl, rx + used, sizeof(rx) - used);
        if (n == MBEDTLS_ERR_SSL_TIMEOUT || n == MBEDTLS_ERR_SSL_WANT_READ ||
            n == MBEDTLS_ERR_SSL_WANT_WRITE || n == MBEDTLS_ERR_SSL_RECEIVED_NEW_SESSION_TICKET) continue;
        if (n <= 0) return;
        used += (size_t)n;
        while (used) {
            size_t offset;
            int total = cq_frame(rx, used, &offset);
            if (total < 0 || (!total && used == sizeof(rx))) return;
            if (!total) break;
            if (state == 0) {
                if (!cq_connack(rx, (size_t)total)) return;
                length = cq_subscribe(tx, sizeof(tx), 1);
                if (!length || !send_all(ssl, tx, length)) return;
                last_tx = now_ms(); acknowledgement_deadline = last_tx + 10000;
                state = 1;
            } else if (state == 1) {
                if (!cq_suback(rx, (size_t)total, 1)) return;
                puts("CQ_SUBSCRIBED topic=cheerlights qos=0");
                state = 2;
            } else if (total == 2 && rx[0] == 0xd0 && rx[1] == 0 && ping) {
                ping = 0;
            } else {
                char colour[CQ_COLOUR_MAX + 1];
                if (!cq_colour(rx, (size_t)total, colour)) return;
#if CONFIG_IDF_TARGET_ESP32S2
                led_colour(colour);
#endif
                printf("COLOUR received=%s topic=cheerlights\n", colour);
            }
            used -= (size_t)total;
            memmove(rx, rx + total, used);
        }
    }
}

static void session(const char *client_id)
{
    mbedtls_ssl_context ssl;
    mbedtls_ssl_config conf;
    mbedtls_x509_crt ca;
    mbedtls_net_context net;
    mbedtls_x509_crt_profile profile = mbedtls_x509_crt_profile_default;
    static const uint16_t groups[] = {MBEDTLS_SSL_IANA_TLS_GROUP_X25519MLKEM768, 0};
    static const uint16_t signatures[] = {MBEDTLS_TLS1_3_SIG_MLDSA65, 0};
    int error = -1;
    mbedtls_ssl_init(&ssl); mbedtls_ssl_config_init(&conf);
    mbedtls_x509_crt_init(&ca); mbedtls_net_init(&net);
    profile.allowed_pks = MBEDTLS_X509_ID_FLAG(MBEDTLS_PK_SIGALG_MLDSA65);
    memory("before_tls");
    if ((error = mbedtls_ssl_config_defaults(&conf, MBEDTLS_SSL_IS_CLIENT,
             MBEDTLS_SSL_TRANSPORT_STREAM, MBEDTLS_SSL_PRESET_DEFAULT)) != 0) goto done;
    if ((error = mbedtls_x509_crt_parse(&ca, ca_start, ca_end - ca_start)) != 0) goto done;
    mbedtls_ssl_conf_authmode(&conf, MBEDTLS_SSL_VERIFY_REQUIRED);
    mbedtls_ssl_conf_ca_chain(&conf, &ca, NULL);
    mbedtls_ssl_conf_cert_profile(&conf, &profile);
    mbedtls_ssl_conf_min_tls_version(&conf, MBEDTLS_SSL_VERSION_TLS1_3);
    mbedtls_ssl_conf_max_tls_version(&conf, MBEDTLS_SSL_VERSION_TLS1_3);
    mbedtls_ssl_conf_tls13_key_exchange_modes(&conf, MBEDTLS_SSL_TLS1_3_KEY_EXCHANGE_MODE_EPHEMERAL);
    mbedtls_ssl_conf_groups(&conf, groups);
    mbedtls_ssl_conf_sig_algs(&conf, signatures);
    mbedtls_ssl_conf_read_timeout(&conf, 1000);
    if ((error = mbedtls_ssl_setup(&ssl, &conf)) != 0 ||
        (error = mbedtls_ssl_set_hostname(&ssl, HOST)) != 0) goto done;
    net.fd = tcp_connect();
    if (net.fd < 0) { error = -1; goto done; }
    mbedtls_ssl_set_bio(&ssl, &net, mbedtls_net_send, mbedtls_net_recv, mbedtls_net_recv_timeout);
    int64_t deadline = now_ms() + 30000;
    do {
        error = mbedtls_ssl_handshake(&ssl);
        if (!error) break;
        if (error != MBEDTLS_ERR_SSL_WANT_READ && error != MBEDTLS_ERR_SSL_WANT_WRITE &&
            error != MBEDTLS_ERR_SSL_TIMEOUT) goto done;
    } while (now_ms() < deadline);
    if (error || mbedtls_ssl_get_verify_result(&ssl) ||
        mbedtls_ssl_get_version_number(&ssl) != MBEDTLS_SSL_VERSION_TLS1_3) goto done;
    puts("CQ_TLS_VERIFIED version=TLS1.3 required_group=X25519MLKEM768 required_auth=MLDSA65");
    memory("after_tls");
    mqtt(&ssl, client_id);
done:
    printf("CQ_DISCONNECTED tls_error=%d verify_flags=%lu\n", error,
           (unsigned long)mbedtls_ssl_get_verify_result(&ssl));
    mbedtls_ssl_free(&ssl); mbedtls_ssl_config_free(&conf);
    mbedtls_x509_crt_free(&ca); mbedtls_net_free(&net);
    memory("after_disconnect");
}

void app_main(void)
{
    wifi_config_t wifi;
    uint8_t mac[6];
    char client_id[32];
    /* Avoid SDK diagnostics echoing SSIDs. Our own output has no user inputs. */
    esp_log_level_set("*", ESP_LOG_NONE);
    setvbuf(stdout, NULL, _IONBF, 0);
#if CONFIG_IDF_TARGET_ESP32S2
    int input_flags = fcntl(STDIN_FILENO, F_GETFL);
    if (input_flags < 0 || fcntl(STDIN_FILENO, F_SETFL, input_flags | O_NONBLOCK) < 0) abort();
    led_init();
    puts("CheerLightsQ ESP32-S2 experimental client; HW-705 RGB shield");
#else
    ESP_ERROR_CHECK(uart_driver_install(UART_NUM_0, 1024, 0, 0, NULL, 0));
    puts("CheerLightsQ ESP32 experimental client; serial colours only");
#endif
    setup(&wifi);
    /* Do not erase existing NVS to recover an init failure. */
    ESP_ERROR_CHECK(nvs_flash_init());
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    events = xEventGroupCreate();
    if (!events || !esp_netif_create_default_wifi_sta()) abort();
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, wifi_event, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, wifi_event, NULL));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi));
    wipe(&wifi, sizeof(wifi));
    ESP_ERROR_CHECK(esp_wifi_start());
    if (psa_crypto_init() != PSA_SUCCESS) abort();
    ESP_ERROR_CHECK(esp_read_mac(mac, ESP_MAC_WIFI_STA));
    snprintf(client_id, sizeof(client_id), "cq-%02x%02x%02x%02x%02x%02x",
             mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
    unsigned backoff = 5;
    for (;;) {
        if (!(xEventGroupGetBits(events) & WIFI_UP)) {
            (void)esp_wifi_connect();
            xEventGroupWaitBits(events, WIFI_UP, pdFALSE, pdTRUE, pdMS_TO_TICKS(30000));
        }
        if (xEventGroupGetBits(events) & WIFI_UP) {
            puts("CQ_WIFI_CONNECTED");
            session(client_id);
        } else puts("CQ_WIFI_UNAVAILABLE");
        printf("CQ_RETRY seconds=%u\n", backoff);
        vTaskDelay(pdMS_TO_TICKS(backoff * 1000));
        if (backoff < 60) backoff = backoff > 30 ? 60 : backoff * 2;
    }
}
