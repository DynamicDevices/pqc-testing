/* SPDX-License-Identifier: MIT
 * The vendor's portable bignum.c retains a redundant pre-4.x public include.
 * Forward it to the maintained private header already included by that file.
 * Host fixture only: no extra definitions, altered crypto or firmware patch.
 */
#include "mbedtls/private/bignum.h"
