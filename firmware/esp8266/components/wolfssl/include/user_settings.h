/* SPDX-License-Identifier: MIT
 * Experimental software-only FreeRTOS port; NOT the ESP32 default profile.
 * Assisted-by: Briar
 */
#ifndef D1MINI_USER_SETTINGS_H
#define D1MINI_USER_SETTINGS_H

#define SINGLE_THREADED /* Only the HTTPS task may call wolfSSL. */
#define WOLFSSL_USER_IO
#define NO_FILESYSTEM
#define NO_WRITEV
#define NO_DEV_RANDOM
#define WOLFSSL_SMALL_STACK
#define NO_SESSION_CACHE
#define NO_WOLFSSL_SERVER
#define NO_OLD_TLS
#define NO_RSA
#define NO_DH
#define NO_DSA
#define NO_RC4
#define NO_DES3
#define NO_MD4
#define WOLFSSL_SP_MATH_ALL
#define WOLFSSL_SP_SMALL
#define WOLFSSL_SP_NO_ASM
#define WOLFSSL_TLS13
#define HAVE_TLS_EXTENSIONS
#define HAVE_SUPPORTED_CURVES
#define HAVE_SNI
#define HAVE_HKDF
#define HAVE_AESGCM
#define HAVE_ECC
#define ECC_USER_CURVES
#define HAVE_ECC256
#define HAVE_ECC384 /* Public ISRG Root X2 trust anchor. */
#define ECC_TIMING_RESISTANT
#define HAVE_CURVE25519
#define CURVE25519_SMALL
#define WOLFSSL_SHA384
#define WOLFSSL_SHA512
#define WOLFSSL_SHA3
/* ML-KEM uses SHAKE-128 for matrix expansion and SHAKE-256 for its KDF/PRF.
 * WOLFSSL_SHA3 alone does not declare wc_Shake or enable those functions. */
#define WOLFSSL_SHAKE128
#define WOLFSSL_SHAKE256
#define WOLFSSL_HAVE_MLKEM
#define WOLFSSL_PQC_HYBRIDS
#define WOLFSSL_NO_ML_KEM_512
#define WOLFSSL_NO_ML_KEM_1024
#define WOLFSSL_MLKEM_MAKEKEY_SMALL_MEM
#define WOLFSSL_MLKEM_DYNAMIC_KEYS
#define WOLFSSL_MLKEM_NO_ENCAPSULATE /* TLS client makes keys and decapsulates. */
#define WOLFSSL_TLS_NO_MLKEM_STANDALONE

/* Seed the library DRBG from the SDK hardware RNG only with Wi-Fi active. */
int pqc_random_seed(unsigned char *out, unsigned int size);
#define CUSTOM_RAND_GENERATE_SEED pqc_random_seed
#endif
