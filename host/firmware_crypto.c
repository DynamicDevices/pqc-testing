/* SPDX-License-Identifier: MIT
 * Test-only raw-image signer/verifier. Not an OTA envelope or boot policy.
 * Assisted-by: Briar
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include "sign.h"

static uint8_t *read_file(const char *path, size_t *length)
{
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    if (fseek(f, 0, SEEK_END) != 0) { fclose(f); return NULL; }
    long end = ftell(f);
    if (end < 0 || fseek(f, 0, SEEK_SET) != 0) { fclose(f); return NULL; }
    *length = (size_t)end;
    uint8_t *p = malloc(*length ? *length : 1);
    if (!p) { fclose(f); return NULL; }
    size_t read = fread(p, 1, *length, f);
    int closed = fclose(f);
    if (read != *length || closed != 0) { free(p); return NULL; }
    return p;
}

static int write_file(const char *path, const uint8_t *p, size_t n)
{
    FILE *f = fopen(path, "wb");
    if (!f) return -1;
    size_t written = fwrite(p, 1, n, f);
    int closed = fclose(f);
    return written == n && closed == 0 ? 0 : -1;
}

int main(int argc, char **argv)
{
    static const uint8_t ctx[] = "zephyr-pqc-test";
    if (argc != 5 || (strcmp(argv[1], "sign") && strcmp(argv[1], "verify"))) {
        fprintf(stderr, "Usage: firmware_crypto sign|verify firmware.bin public.raw signature.bin\n");
        return 2;
    }
    size_t mlen;
    uint8_t *message = read_file(argv[2], &mlen);
    if (!message) return 2;
    int rc = 2;
    if (strcmp(argv[1], "sign") == 0) {
        uint8_t pk[CRYPTO_PUBLICKEYBYTES], sk[CRYPTO_SECRETKEYBYTES], sig[CRYPTO_BYTES];
        size_t siglen;
        if (crypto_sign_keypair(pk, sk) == 0 &&
            crypto_sign_signature(sig, &siglen, message, mlen, ctx, sizeof(ctx)-1, sk) == 0 &&
            siglen == CRYPTO_BYTES &&
            crypto_sign_verify(sig, siglen, message, mlen, ctx, sizeof(ctx)-1, pk) == 0 &&
            write_file(argv[3], pk, sizeof(pk)) == 0 &&
            write_file(argv[4], sig, siglen) == 0)
            rc = 0;
        /* Test private keys are never written to disk by this reference signer. */
    } else {
        size_t pklen = 0, siglen = 0;
        uint8_t *pk = read_file(argv[3], &pklen);
        uint8_t *sig = read_file(argv[4], &siglen);
        if (pk && sig && pklen == CRYPTO_PUBLICKEYBYTES && siglen == CRYPTO_BYTES)
            rc = crypto_sign_verify(sig, siglen, message, mlen, ctx, sizeof(ctx)-1, pk) == 0 ? 0 : 1;
        free(pk);
        free(sig);
    }
    free(message);
    puts(rc == 0 ? "Firmware operation PASS" : "Firmware operation FAIL");
    return rc;
}
