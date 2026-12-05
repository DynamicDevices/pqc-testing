/* SPDX-License-Identifier: MIT */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <string.h>
#ifdef CONFIG_CDC_ACM_SERIAL_INITIALIZE_AT_BOOT
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
static int wait_for_console(void)
{
    const struct device *console = DEVICE_DT_GET(DT_CHOSEN(zephyr_console));
    if (!device_is_ready(console)) {
        return -1;
    }
    /* A finite attach window, not a forever wait or periodic background test. */
    for (int i = 0; i < 300; ++i) {
        uint32_t dtr = 0;
        if (uart_line_ctrl_get(console, UART_LINE_CTRL_DTR, &dtr) == 0 && dtr) {
            return 0;
        }
        k_msleep(100);
    }
    return 0; /* Tests still run without an attached terminal; no result is inferred. */
}
#endif
#if PQC_ENABLED
#include "sign.h"
#include "fixture.h"
static uint8_t changed_sig[CRYPTO_BYTES + 1];
static uint8_t changed_pk[CRYPTO_PUBLICKEYBYTES];
#ifndef PQC_FIRMWARE_FIXTURE
static uint8_t changed_message[sizeof(test_message)];
#endif
static int verify(const uint8_t *sig, size_t n, const uint8_t *msg,
                  const uint8_t *ctx, size_t ctxlen, const uint8_t *pk)
{
    return crypto_sign_verify(sig, n, msg, sizeof(test_message), ctx, ctxlen, pk);
}
#endif

int main(void)
{
#ifdef CONFIG_CDC_ACM_SERIAL_INITIALIZE_AT_BOOT
    if (wait_for_console() != 0) {
        return 1;
    }
#endif
    int failures = 0;
    printk("PQC feasibility: %s\n", PQC_ENABLED ? "ML-DSA-44 reference" : "baseline");
#if PQC_ENABLED
    int64_t start = k_uptime_get();
    int good = 1;
    for (int i = 0; i < 5; ++i)
        good &= verify(test_sig, sizeof(test_sig), test_message,
                       test_context, sizeof(test_context), test_pk) == 0;
    printk("valid signature x5: %s; elapsed_ms=%lld (simulator timings are not MCU measurements)\n",
           good ? "PASS" : "FAIL", (long long)(k_uptime_get()-start));
    failures += !good;
#define REJECT(label, expr) do { \
    int rejected = (expr) != 0; \
    printk("%s: %s\n", label, rejected ? "PASS" : "FAIL"); \
    failures += !rejected; \
} while (0)
    memcpy(changed_sig, test_sig, sizeof(test_sig));
    changed_sig[0] ^= 1;
    REJECT("reject tampered signature", verify(changed_sig, sizeof(test_sig), test_message,
           test_context, sizeof(test_context), test_pk));
#ifdef PQC_FIRMWARE_FIXTURE
    REJECT("reject tampered firmware", verify(test_sig, sizeof(test_sig), test_tampered_message,
           test_context, sizeof(test_context), test_pk));
    REJECT("reject truncated firmware", crypto_sign_verify(test_sig, sizeof(test_sig),
           test_message, sizeof(test_message)-1, test_context, sizeof(test_context), test_pk));
#else
    memcpy(changed_message, test_message, sizeof(test_message));
    changed_message[0] ^= 1;
    REJECT("reject tampered message", verify(test_sig, sizeof(test_sig), changed_message,
           test_context, sizeof(test_context), test_pk));
#endif
    memcpy(changed_pk, test_pk, sizeof(test_pk));
    changed_pk[0] ^= 1;
    REJECT("reject wrong public key", verify(test_sig, sizeof(test_sig), test_message,
           test_context, sizeof(test_context), changed_pk));
    REJECT("reject wrong context", verify(test_sig, sizeof(test_sig), test_message,
           (const uint8_t *)"wrong", 5, test_pk));
    REJECT("reject truncated signature", verify(test_sig, sizeof(test_sig)-1, test_message,
           test_context, sizeof(test_context), test_pk));
    memcpy(changed_sig, test_sig, sizeof(test_sig));
    changed_sig[sizeof(test_sig)] = 0;
    REJECT("reject oversized signature", verify(changed_sig, sizeof(changed_sig), test_message,
           test_context, sizeof(test_context), test_pk));
    REJECT("reject empty signature", verify(test_sig, 0, test_message,
           test_context, sizeof(test_context), test_pk));
    printk("public_key_bytes=%u signature_bytes=%u\n",
           (unsigned)sizeof(test_pk), (unsigned)sizeof(test_sig));
#ifdef PQC_FIRMWARE_FIXTURE
    printk("firmware_payload_bytes=%u (entire signed raw image)\n", (unsigned)sizeof(test_message));
#endif
#endif
    size_t unused = 0;
    int rc = k_thread_stack_space_get(k_current_get(), &unused);
    if (rc == 0)
        printk("main_stack_unused_bytes=%u (watermark, includes test harness)\n", (unsigned)unused);
    else
        printk("stack watermark unavailable: %d\n", rc);
    printk("RESULT: %s\n", failures ? "FAIL" : "PASS");
    return failures ? 1 : 0;
}
