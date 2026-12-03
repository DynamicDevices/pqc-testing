/* SPDX-License-Identifier: MIT */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include "sign.h"

static void emit(FILE *out, const char *name, const uint8_t *p, size_t n)
{
    fprintf(out, "static const unsigned char %s[%zu] = {\n", name, n);
    for (size_t i = 0; i < n; ++i)
        fprintf(out, "0x%02x,%s", p[i], (i % 16 == 15) ? "\n" : "");
    fprintf(out, "\n};\n");
}

int main(int argc, char **argv)
{
    uint8_t pk[CRYPTO_PUBLICKEYBYTES], sk[CRYPTO_SECRETKEYBYTES];
    uint8_t sig[CRYPTO_BYTES];
    const uint8_t message[] = "Briar Zephyr ML-DSA feasibility: test data, not firmware";
    const uint8_t context[] = "zephyr-pqc-test";
    size_t siglen;
    if (argc != 2 || crypto_sign_keypair(pk, sk) != 0 ||
        crypto_sign_signature(sig, &siglen, message, sizeof(message)-1,
                              context, sizeof(context)-1, sk) != 0 ||
        siglen != CRYPTO_BYTES ||
        crypto_sign_verify(sig, siglen, message, sizeof(message)-1,
                           context, sizeof(context)-1, pk) != 0)
        return 1;
    FILE *out = fopen(argv[1], "w");
    if (!out) return 2;
    fprintf(out, "/* Generated TEST fixture; public data only. */\n");
    emit(out, "test_pk", pk, sizeof(pk));
    emit(out, "test_sig", sig, siglen);
    emit(out, "test_message", message, sizeof(message)-1);
    emit(out, "test_context", context, sizeof(context)-1);
    if (fclose(out) != 0) return 3;
    puts("Host sign/verify PASS; exported only public key, signature, message and context");
    return 0;
}
